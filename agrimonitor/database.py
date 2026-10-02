"""Módulo de Conexão e Sessões com o Banco de Dados Relacional (SQLite / PostgreSQL).

💡 O QUE É ESTE ARQUIVO? (EXPLICAÇÃO PARA LEIGOS)
Pense no banco de dados como a 'Despensa Central' da fazenda.
- As tabelas são as 'prateleiras' onde guardamos dados de usuários, fazendas e faturas.
- Este arquivo 'database.py' é o encanamento e a chave de acesso: ele ensina o Python
  a conectar nessa despensa, abrir a porta quando um cliente precisa ler ou salvar algo,
  e trancar a porta com segurança no final para não vazar memória!

🛠️ TECNOLOGIAS UTILIZADAS:
- SQLAlchemy ORM: Uma biblioteca que nos permite conversar com o banco usando código Python comum
  (classes e objetos), sem precisar escrever comandos SQL crus misturados no meio do programa.
- Conexão Híbrida: Funciona automaticamente tanto com SQLite local (em arquivo simples) quanto com
  PostgreSQL corporativo de alta disponibilidade (em Docker ou na nuvem).
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker, Session

from agrimonitor.config import CONFIG

# ------------------------------------------------------------------------------
# 1. DIRETÓRIO LOCAL PARA BANCOS DE ARQUIVO (SQLite)
# ------------------------------------------------------------------------------
# Caso o desenvolvedor rode o sistema localmente sem Docker, criamos a pasta 'data/'
# para que o arquivo 'agroclima.db' tenha onde morar no disco.
DATA_DIR = Path("data")
DATA_DIR.mkdir(exist_ok=True)


# ------------------------------------------------------------------------------
# 2. RESOLUÇÃO DA URL DO BANCO E NORMALIZAÇÃO DE DRIVER
# ------------------------------------------------------------------------------
# A DATABASE_URL vem do arquivo de configuração (.env ou variáveis de ambiente do Docker).
# Exemplo PostgreSQL: "postgresql://agro_admin:senha@db:5432/agroclima_prod"
# Exemplo SQLite:     "sqlite:///data/agroclima.db"
DATABASE_URL = CONFIG.database_url

# Compatibilidade SQLAlchemy 2.0 com driver psycopg2:
# O SQLAlchemy 2.0 procura por padrão a biblioteca 'psycopg' (v3). 
# Como usamos 'psycopg2-binary', normalizamos o prefixo para 'postgresql+psycopg2://'
# para garantir que a conexão funcione sem conflitos de versão.
if DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = DATABASE_URL.replace("postgresql://", "postgresql+psycopg2://", 1)


# ------------------------------------------------------------------------------
# 3. MOTOR DE CONEXÃO (ENGINE)
# ------------------------------------------------------------------------------
# O 'Engine' é o coração do banco. Ele gerencia o pool de conexões (tubos abertos com o servidor).
#
# Detalhe técnico para leigos sobre SQLite:
# O SQLite por padrão proíbe que duas requisições usem a mesma conexão em threads diferentes.
# O parâmetro 'check_same_thread=False' avisa: "Pode deixar o FastAPI atender vários fazendeiros ao mesmo tempo!".
connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(
    DATABASE_URL,
    connect_args=connect_args,
    echo=False,  # Se mudar para True, o terminal imprime todas as frases SQL ("SELECT * FROM...") na tela
)


# ------------------------------------------------------------------------------
# 4. FÁBRICA DE SESSÕES TRANSACIONAIS (SessionLocal)
# ------------------------------------------------------------------------------
# A fábrica é como um 'talonário de notas fiscais': toda vez que um usuário faz uma requisição HTTP,
# criamos uma 'Sessão' nova. Se tudo der certo, damos commit (salvamos). Se der erro, damos rollback (desfazemos tudo).
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


# ------------------------------------------------------------------------------
# 5. CLASSE BASE DECLARATIVA (Base)
# ------------------------------------------------------------------------------
# É a 'mãe' de todas as tabelas. Todas as classes em db_models.py (User, FarmEntity, Plan)
# herdam de 'Base' para que o SQLAlchemy saiba que elas devem virar tabelas físicas no banco de dados.
Base = declarative_base()


# ------------------------------------------------------------------------------
# 6. INJETOR DE DEPENDÊNCIA DO FASTAPI (get_db)
# ------------------------------------------------------------------------------
def get_db() -> Generator[Session, None, None]:
    """Injetor de dependência (Dependency Injection) do FastAPI.

    Como funciona o ciclo de vida:
    1. O cliente clica em 'Ver Clima' no navegador.
    2. O FastAPI chama esta função: ela abre uma conexão novinha (`db = SessionLocal()`).
    3. O comando 'yield db' entrega a conexão para a rota processar a consulta.
    4. O bloco 'finally:' GARANTE que, mesmo se a internet cair ou o código der erro,
       a porta do banco é fechada (`db.close()`). Isso impede vazamentos de memória e travamentos!
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
