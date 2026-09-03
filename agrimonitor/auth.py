"""Módulo de Autenticação, Hashing de Senhas e Emissão de Tokens JWT para o SaaS.

COMO FUNCIONA A SEGURANÇA NESTE MÓDULO:
1. Senhas Criptografadas:
   - Nunca salvamos senhas reais no banco.
   - Usamos bcrypt através da biblioteca passlib, gerando um hash irreversível com salt.
   - Mesmo que alguém acesse o arquivo do banco, não conseguirá descobrir a senha dos clientes.

2. Tokens JWT (JSON Web Tokens):
   - Quando o fazendeiro faz login com sucesso, ele recebe um Token digital assinado.
   - Esse token tem validade (ex: 7 dias) e contém o ID e o e-mail do usuário.
   - Nas requisições seguintes, o frontend envia esse token no cabeçalho 'Authorization: Bearer <token>',
     permitindo que o FastAPI saiba exatamente quem é o cliente sem pedir a senha novamente.
"""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from passlib.context import CryptContext
from sqlalchemy.orm import Session

# pyrefly: ignore [missing-import]
from agrimonitor.database import get_db
# pyrefly: ignore [missing-import]
from agrimonitor.db_models import User

# Chave secreta usada para assinar digitalmente os tokens JWT
# Em produção, pode ser definida no .env através da variável SECRET_KEY
SECRET_KEY = os.getenv("SECRET_KEY", "agroclima-secret-saas-token-key-2026-very-secure")
ALGORITHM = "HS256"
# Tempo que o login fica memorizado no dispositivo do cliente antes de expirar
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24 * 7  # 7 dias de validade

# Esquema OAuth2 para extração de token Bearer nas rotas da API
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")

import hashlib
import os

# Usamos PBKDF2 com SHA-256 e Salt aleatório (padrão de segurança recomendado pela NIST e nativo do Python)
def get_password_hash(password: str) -> str:
    """Gera hash seguro com salt usando PBKDF2-HMAC-SHA256 (nativo, sem dependência de C)."""
    salt = os.urandom(16)
    key = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 100000)
    return f"{salt.hex()}${key.hex()}"


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verifica se a senha coincide com o hash salvo."""
    try:
        salt_hex, key_hex = hashed_password.split("$")
        salt = bytes.fromhex(salt_hex)
        key = hashlib.pbkdf2_hmac("sha256", plain_password.encode("utf-8"), salt, 100000)
        return key.hex() == key_hex
    except Exception:
        return False


def create_access_token(data: dict[str, Any], expires_delta: timedelta | None = None) -> str:
    """Gera um token JWT assinado digitalmente com tempo de expiração."""
    to_encode = data.copy()
    now = datetime.now(timezone.utc)
    if expires_delta:
        expire = now + expires_delta
    else:
        expire = now + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)

    to_encode.update({"exp": expire, "iat": now})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt


def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Dependência do FastAPI para proteger rotas.

    Decodifica o token JWT recebido, valida a assinatura e localiza o usuário no banco.
    Se o token for inválido, vencido ou o usuário não existir, interrompe com HTTP 401 Unauthorized.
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
