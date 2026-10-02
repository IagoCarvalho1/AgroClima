"""Módulo de Autenticação, Criptografia de Senhas e Emissão de Tokens JWT.

💡 O QUE É ESTE ARQUIVO? (EXPLICAÇÃO PARA LEIGOS)
Pense neste arquivo como a 'Portaria e Segurança' do AgroClima.
Ele resolve dois grandes problemas de qualquer aplicativo na internet:

1. ONDE E COMO GUARDAR AS SENHAS COM SEGURANÇA?
   - Nunca guardamos a senha real digitada pelo produtor (ex: 'senha123').
   - Em vez disso, passamos a senha por um 'triturador matemático' (função hash PBKDF2 com Salt).
   - O resultado vira uma sequência de letrinhas e números aleatórios. Mesmo se um invasor
     roubar o banco de dados, ele nunca conseguirá reverter o texto para descobrir a senha original!

2. COMO LEMBRAR QUEM É O CLIENTE A CADA CLIQUE?
   - Quando o fazendeiro faz o login correto, a portaria entrega para o navegador dele
     um 'Crachá Digital Criptografado' chamado JWT (JSON Web Token).
   - Esse crachá tem validade (7 dias) e é assinado matematicamente pela nossa chave secreta.
   - A cada clique na tela (ver previsão, cadastrar fazenda), o navegador mostra esse crachá.
     O servidor confere a assinatura em 0.001s e libera o acesso sem precisar pedir a senha de novo!
"""

from __future__ import annotations

import hashlib
import os
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from agrimonitor.config import CONFIG
# pyrefly: ignore [missing-import]
from agrimonitor.database import get_db
# pyrefly: ignore [missing-import]
from agrimonitor.db_models import User


# ==============================================================================
# 1. PARÂMETROS CRIPTOGRÁFICOS DO TOKEN JWT (O CRACHÁ DIGITAL)
# ==============================================================================
# Chave mestra secreta: usada para assinar matematicamente os crachás.
# NUNCA deve ser compartilhada publicamente (é lida do arquivo de ambiente .env)
SECRET_KEY = CONFIG.secret_key

# Algoritmo matemático de assinatura digital (HMAC com SHA-256)
ALGORITHM = "HS256"

# Tempo de vida do login: 7 dias corridos. Após isso, o crachá vence e o usuário faz login de novo
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24 * 7

# Padrão OAuth2: ensina ao Swagger (/docs) e ao FastAPI como ler o cabeçalho 'Authorization: Bearer <token>'
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")


# ==============================================================================
# 2. CRIPTOGRAFIA DE SENHAS (PBKDF2-HMAC-SHA256 COM SALT)
# ==============================================================================
def get_password_hash(password: str) -> str:
    """Gera um hash ultra-seguro da senha usando PBKDF2-HMAC-SHA256.

    Como funciona:
    1. 'salt': É um 'tempero' aleatório de 16 bytes gerado na hora (ex: 'a7b3...').
       Mesmo que dois produtores escolham a mesma senha '123456', os hashes serão COMPLETAMENTE diferentes!
    2. '100.000 iterações': O computador passa a senha pelo triturador matemático cem mil vezes.
       Para nós demora apenas 0.02s, mas para um computador de hacker testar bilhões de combinações
       (ataque de força bruta) demoraria séculos!
    """
    salt = os.urandom(16)
    key = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 100000)
    return f"{salt.hex()}${key.hex()}"


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Compara a senha que o usuário digitou no login com o hash que está guardado no banco.

    Como funciona:
    - O banco recupera o tempero (salt) usado no cadastro.
    - Aplica as mesmas 100.000 iterações na senha digitada hoje.
    - Se o resultado final for matematicamente idêntico, a senha está certa (retorna True).
    """
    try:
        salt_hex, key_hex = hashed_password.split("$")
        salt = bytes.fromhex(salt_hex)
        key = hashlib.pbkdf2_hmac("sha256", plain_password.encode("utf-8"), salt, 100000)
        return key.hex() == key_hex
    except Exception:
        return False


# ==============================================================================
# 3. GERAÇÃO DO TOKEN DIGITAL (CRACHÁ VIP JWT)
# ==============================================================================
def create_access_token(data: dict[str, Any], expires_delta: timedelta | None = None) -> str:
    """Carimba e assina um novo token digital JWT para o cliente autenticado.

    O token guarda:
    - 'sub': O ID único do usuário no banco (ex: 'uuid-1234').
    - 'iat': A data e o segundo exato em que o token nasceu (Issued At).
    - 'exp': A data e o segundo exato em que o token vai expirar e morrer.
    """
    to_encode = data.copy()
    now = datetime.now(timezone.utc)
    if expires_delta:
        expire = now + expires_delta
    else:
        expire = now + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)

    to_encode.update({"exp": expire, "iat": now})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt


# ==============================================================================
# 4. GUARDA DE TRÂNSITO DAS ROTAS (get_current_user)
# ==============================================================================
def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Guarda de trânsito: intercepta qualquer requisição a rotas protegidas da API.

    Passo a passo da verificação:
    1. Lê a pulseira/token que o navegador enviou.
    2. Valida a assinatura com a nossa SECRET_KEY. Se alguém no navegador tentou mudar
       o ID do usuário na mão, a assinatura quebra na hora!
    3. Confere se o prazo de 7 dias não venceu.
    4. Procura o usuário no banco de dados para garantir que a conta não foi cancelada.
    5. Se tudo estiver 100% aprovado, entrega o objeto 'user' para a função continuar.
       Se algo der errado, barra imediatamente com o erro 'HTTP 401 Unauthorized'.
    """
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Sessão inválida ou expirada. Por favor, faça login novamente.",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id: str | None = payload.get("sub")
        if user_id is None:
            raise credentials_exception
    except JWTError:
        raise credentials_exception

    user = db.query(User).filter(User.id == user_id).first()
    if user is None or not user.is_active:
        raise credentials_exception

    return user
