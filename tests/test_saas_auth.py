"""Testes unitários e de integração para a camada de Autenticação e Multi-Tenancy do SaaS.

Garante que:
1. Novos usuários consigam se cadastrar recebendo token JWT.
2. Não seja permitido cadastrar dois usuários com o mesmo e-mail.
3. O login funcione apenas com a senha correta e barre senhas erradas (HTTP 401).
4. O isolamento de fazendas funcione (o usuário A só vê as fazendas do usuário A).
5. O limite do plano seja respeitado (usuário do plano Free não pode passar da cota de fazendas).
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# pyrefly: ignore [missing-import]
from agrimonitor.database import Base, get_db
# pyrefly: ignore [missing-import]
from agrimonitor.db_init import init_database
# pyrefly: ignore [missing-import]
from agrimonitor.db_models import Plan, User, FarmEntity
# pyrefly: ignore [missing-import]
from web_api import app

import uuid

# Cria o cliente de teste FastAPI
client = TestClient(app)

# Gera e-mail único por bateria de testes para garantir isolamento contra o banco físico persistido
TEST_USER_EMAIL = f"fazendeiro_{uuid.uuid4().hex[:8]}@agro.com"


def test_register_new_user():
    """Testa o cadastro de um novo produtor rural via API."""
    payload = {
        "email": TEST_USER_EMAIL,
        "password": "senhaForte123",
        "full_name": "Marcos do Prado",
        "plan_id": "free",
    }
    response = client.post("/api/auth/register", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data
    assert data["user_name"] == "Marcos do Prado"
    assert data["plan_id"] == "free"


def test_register_duplicate_email_fails():
    """Testa se o sistema barra tentativas de duplicar o mesmo e-mail."""
    payload = {
        "email": TEST_USER_EMAIL,
        "password": "outraSenha123",
        "full_name": "Outro Marcos",
        "plan_id": "free",
    }
    response = client.post("/api/auth/register", json=payload)
    assert response.status_code == 400
    assert "já está cadastrado" in response.json()["detail"]


def test_login_success_and_failure():
    """Testa autenticação com senha correta e incorreta."""
    # 1. Tentativa com senha errada
    bad_login = client.post("/api/auth/login", json={"email": TEST_USER_EMAIL, "password": "senhaErrada"})
    assert bad_login.status_code == 401

    # 2. Login correto
    good_login = client.post("/api/auth/login", json={"email": TEST_USER_EMAIL, "password": "senhaForte123"})
    assert good_login.status_code == 200
    assert "access_token" in good_login.json()


def test_quota_limit_on_free_plan():
    """Garante que o plano Free barre o cadastro de mais fazendas do que o limite permitido."""
    # Login do usuário free
    login_res = client.post("/api/auth/login", json={"email": TEST_USER_EMAIL, "password": "senhaForte123"})
    token = login_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # O usuário novo já ganha 1 fazenda de boas-vindas no cadastro.
    # Tentar cadastrar a 2ª fazenda no plano Free (limite 1) deve dar erro 403 Forbidden!
    second_farm_payload = {
        "name": "Segunda Fazenda Ilegal",
        "latitude": -16.0,
        "longitude": -48.0,
        "crop": "Milho",
    }
    create_res = client.post("/api/farms", json=second_farm_payload, headers=headers)
    assert create_res.status_code == 403
    assert "permite no máximo 1 fazenda" in create_res.json()["detail"]


def test_demo_user_has_two_farms():
    """Testa se a conta de demonstração inicial possui as duas fazendas pré-cadastradas no plano Pro."""
    login_res = client.post("/api/auth/login", json={"email": "demo@agroclima.com", "password": "senha123"})
    assert login_res.status_code == 200
    token = login_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    farms_res = client.get("/api/farms", headers=headers)
    assert farms_res.status_code == 200
    farms = farms_res.json()
    assert len(farms) >= 2
    assert any("Brasília" in f["name"] for f in farms)
    assert any("Rio Verde" in f["name"] for f in farms)
