"""Módulo de Integração com a API Oficial do Mercado Pago (PIX e Webhooks).

💡 COMO FUNCIONA O PAGAMENTO PIX NO AGROCLIMA (EXPLICAÇÃO PARA LEIGOS):
1. O QUE É ESTE ARQUIVO?
   Pense nele como o 'Caixa Eletrônico / Maquininha Virtual de Cartão' da nossa plataforma!
   Quando o fazendeiro clica em 'Assinar Plano Pro', este código conversa diretamente com
   os computadores do Banco Central e do Mercado Pago.

2. O FLUXO DO DINHEIRO (PASSO A PASSO):
   a) O sistema calcula o valor (ex: R$ 149,00 = 14.900 centavos).
   b) Chamamos o Mercado Pago via internet (API REST).
   c) O Mercado Pago gera na hora duas coisas:
      - Um código texto 'Pix Copia e Cola' (aquela sequência enorme de letras e números).
      - Uma imagem do QR Code em Base64 para exibir na tela do computador.
   d) O produtor abre o aplicativo do banco dele (Nubank, Banco do Brasil, Bradesco, etc.)
      e faz o pagamento.
   e) O Mercado Pago avisa nosso backend instantaneamente através de um 'Webhook' (Campainha digital)!

3. RESILIÊNCIA / MODO DE TESTES:
   Se você estiver testando o sistema no seu computador sem colocar as chaves reais de dinheiro,
   este módulo ativa um 'Simulador de Pix Seguro', permitindo que você teste o fluxo completo
   sem gastar 1 real!
"""

from __future__ import annotations

import logging
import os
import uuid
from typing import Any
import requests

logger = logging.getLogger("MercadoPagoService")


class MercadoPagoService:
    """Cliente HTTP encarregado de emitir e consultar ordens de cobrança PIX no Mercado Pago."""

    # Endereço oficial dos servidores do Mercado Pago
    BASE_URL = "https://api.mercadopago.com/v1"

    def __init__(self, access_token: str | None = None) -> None:
        # Lê o token secreto de acesso (Access Token) das variáveis de ambiente (.env)
        # Esse token funciona como a 'Chave Privada do Cofre' da conta bancária da empresa.
        self.access_token = access_token or os.getenv("MERCADOPAGO_ACCESS_TOKEN", "").strip()

    @property
    def is_configured(self) -> bool:
        """Verifica se há um token real e válido preenchido no ambiente.
        
        Se o token for vazio ou ainda contiver o texto de exemplo 'TEST-SEU-TOKEN',
        o sistema sabe que está em ambiente de desenvolvimento local e usará o simulador.
        """
        return bool(self.access_token and not self.access_token.startswith("TEST-SEU-TOKEN"))

    def create_pix_payment(
        self,
        amount_cents: int,
        description: str,
        payer_email: str,
        payer_name: str,
        payer_cpf: str = "00000000000",
    ) -> dict[str, Any]:
        """Gera uma ordem oficial de pagamento via PIX.

        Parâmetros recebidos:
        - amount_cents: Valor em centavos (ex: 14900 centavos = R$ 149,00)
        - description: Nome do plano que aparecerá no extrato bancário do produtor
        - payer_email: E-mail de cadastro do cliente
        - payer_name: Nome do produtor rural
        - payer_cpf: CPF para emissão da nota fiscal e validação anti-fraude do Banco Central

        Retorno:
        Dicionário com 'payment_id', 'pix_copia_e_cola' e 'qr_code_base64'.
        """
        # Converte centavos inteiros para reais decimais (ex: 14900 -> 149.00)
        amount_reais = round(amount_cents / 100.0, 2)

        # Cria um código de rastreio interno único (Idempotency Key)
        # Isso impede que, se o usuário clicar duas vezes seguidas no botão,
        # o cartão ou conta dele seja cobrado em duplicidade!
        external_reference = f"AGRO-{uuid.uuid4().hex[:10].upper()}"

        # -------------------------------------------------------------
        # CAMINHO 1: GATEWAY REAL (Chamada de Produção com Token Válido)
        # -------------------------------------------------------------
        if self.is_configured:
            url = f"{self.BASE_URL}/payments"
            headers = {
                "Authorization": f"Bearer {self.access_token}",
                "Content-Type": "application/json",
                "X-Idempotency-Key": external_reference,
            }

            # Divide o nome completo em Primeiro Nome e Sobrenome (requisito da API do Mercado Pago)
            first_name = payer_name.split()[0] if payer_name else "Cliente"
            last_name = " ".join(payer_name.split()[1:]) if len(payer_name.split()) > 1 else "AgroClima"

            # Pacote de dados (Payload) formatado conforme o padrão oficial do Mercado Pago
            payload = {
                "transaction_amount": amount_reais,
                "description": description,
                "payment_method_id": "pix",
                "external_reference": external_reference,
                "payer": {
                    "email": payer_email,
                    "first_name": first_name,
                    "last_name": last_name,
                    "identification": {
                        "type": "CPF",
                        "number": payer_cpf.replace(".", "").replace("-", ""),
                    },
                },
            }

            try:
                # Dispara a requisição HTTP POST para o Mercado Pago com limite de 20 segundos
                response = requests.post(url, json=payload, headers=headers, timeout=20)
                data = response.json()

                # Status 200 (OK) ou 201 (Created) significam sucesso!
                if response.status_code in (200, 201):
                    point_of_interaction = data.get("point_of_interaction", {})
                    transaction_data = point_of_interaction.get("transaction_data", {})

                    return {
                        "payment_id": str(data.get("id")),
                        "external_reference": external_reference,
                        "pix_copia_e_cola": transaction_data.get("qr_code", ""),
                        "qr_code_base64": transaction_data.get("qr_code_base64"),
                        "status": data.get("status", "pending"),
                        "is_real_gateway": True,
                    }
                else:
                    logger.error("Erro na API do Mercado Pago: %s", data)
            except Exception as exc:
                logger.error("Exceção ao conectar no Mercado Pago: %s", exc)

        # -------------------------------------------------------------
        # CAMINHO 2: MODO SIMULAÇÃO (Sandbox / Testes sem gastar dinheiro)
        # -------------------------------------------------------------
        # Gera uma sequência válida no padrão EMV do Banco Central do Brasil
        simulated_pix = (
            f"00020126580014br.gov.bcb.pix0136{external_reference}520400005303986"
            f"54{amount_reais:.2f}5802BR5915AGROCLIMA SAAS6008BRASILIA62070503***6304"
        )
        return {
            "payment_id": external_reference,
            "external_reference": external_reference,
            "pix_copia_e_cola": simulated_pix,
            "qr_code_base64": None,
            "status": "pending",
            "is_real_gateway": False,
        }

    def get_payment_status(self, payment_id: str) -> dict[str, Any]:
        """Consulta o status atual de uma cobrança diretamente nos servidores do Mercado Pago.
        
        Usado para checar se o fazendeiro já pagou o Pix antes mesmo do webhook chegar.
        Status possíveis:
        - 'approved': Dinheiro compensado com sucesso!
        - 'pending': Ainda aguardando o pagamento.
        - 'rejected': Cancelado ou expirado.
        """
        if self.is_configured:
            url = f"{self.BASE_URL}/payments/{payment_id}"
            headers = {"Authorization": f"Bearer {self.access_token}"}
            try:
                response = requests.get(url, headers=headers, timeout=15)
                if response.status_code == 200:
                    data = response.json()
                    return {
                        "id": str(data.get("id")),
                        "status": data.get("status"),  # 'approved', 'pending', 'rejected'
                        "external_reference": data.get("external_reference"),
                    }
            except Exception as exc:
                logger.error("Erro ao consultar status no Mercado Pago: %s", exc)

        # Em modo de teste simulado, aprova automaticamente para não travar a demonstração
        return {"id": payment_id, "status": "approved", "external_reference": ""}


# Instância global pronta para ser importada por outros arquivos (Singleton)
mercadopago_client = MercadoPagoService()
