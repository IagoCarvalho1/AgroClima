"""Testes automatizados para o sistema de Monetização, Cobrança Pix e Webhook de Assinaturas."""

import pytest
from fastapi.testclient import TestClient
from web_api import app

client = TestClient(app)


def test_list_billing_plans():
    """Garante que a rota pública de vitrine de planos retorna os planos cadastrados."""
    response = client.get("/api/billing/plans")
    assert response.status_code == 200
    plans = response.json()
    assert len(plans) >= 3
    plan_ids = [p["id"] for p in plans]
    assert "free" in plan_ids
    assert "pro" in plan_ids
    assert "enterprise" in plan_ids


def test_checkout_pix_and_webhook_activation():
    """Garante o ciclo completo de compra: login -> checkout Pix -> webhook de confirmação -> upgrade de plano."""
    # 1. Login com o usuário de demonstração
    login_res = client.post("/api/auth/login", json={"email": "demo@agroclima.com", "password": "senha123"})
    assert login_res.status_code == 200
    token = login_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # 2. Inicia checkout para o plano Enterprise
    checkout_res = client.post(
        "/api/billing/checkout",
        headers=headers,
        json={"plan_id": "enterprise", "payment_method": "pix", "phone_number": "+5561988887777"},
    )
    assert checkout_res.status_code == 200
    checkout_data = checkout_res.json()
    assert "pix_code" in checkout_data
    payment_id = checkout_data["payment_id"]

    # 3. Simula o Webhook enviado pelo Gateway de pagamento confirmando a liquidação
    webhook_res = client.post(
        "/api/billing/webhook",
        json={"event": "payment.succeeded", "payment_id": payment_id, "status": "paid"},
    )
    assert webhook_res.status_code == 200
    assert webhook_res.json()["status"] == "success"

    # 4. Verifica se o usuário foi promovido para o plano Enterprise
    me_res = client.get("/api/auth/me", headers=headers)
    assert me_res.status_code == 200
    profile = me_res.json()
    assert profile["plan_id"] == "enterprise"
    assert profile["max_farms"] >= 999
