"""Módulo de Conexão e Sessões com o Banco de Dados Relacional (SQLite / PostgreSQL).

COMO ESTE ARQUIVO FUNCIONA E POR QUE ELE EXISTE:
1. Em um SaaS (Software como Serviço), não podemos guardar dados de clientes em variáveis de memória
   ou em um único arquivo .env, pois cada fazendeiro tem suas próprias fazendas e senhas.
2. Usamos o SQLAlchemy ORM: ele permite manipular tabelas do banco de dados como classes Python.
3. Por padrão, cria um banco de dados local em arquivo: 'data/agroclima.db'.
   Isso significa que funciona na máquina do usuário sem precisar instalar nada extra.
   Quando o produto for para a nuvem (AWS, GCP, Railway), basta mudar a DATABASE_URL para PostgreSQL!
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker, Session

from agrimonitor.config import CONFIG

# Garante que o diretório 'data' exista para armazenar o banco SQLite
DATA_DIR = Path("data")
DATA_DIR.mkdir(exist_ok=True)

# URL do banco de dados: obtida a partir do ambiente ativo gerenciado pelo CONFIG
DATABASE_URL = CONFIG.database_url
if DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = DATABASE_URL.replace("postgresql://", "postgresql+psycopg2://", 1)

# Configuração do Engine do SQLAlchemy
# Para SQLite, 'check_same_thread=False' é obrigatório para permitir que o FastAPI
# atenda requisições simultâneas em threads diferentes sem travar o banco.
connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(
    DATABASE_URL,
    connect_args=connect_args,
    echo=False,  # Altere para True caso queira ver todos os comandos SQL impressos no terminal
)

# Fábrica de sessões: cria uma nova sessão transacional a cada requisição HTTP
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Classe Base declarativa para criação de todos os modelos de tabelas (User, Farm, Plan)
Base = declarative_base()


def get_db() -> Generator[Session, None, None]:
    """Injetor de dependência (Dependency Injection) do FastAPI.

    Abre uma conexão limpa com o banco de dados antes da rota executar
    e garante que ela seja devidamente fechada (close) ao término da requisição.
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
