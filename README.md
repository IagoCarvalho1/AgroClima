# Exemplo de arquivo .env (NÃO ALTERAR O ORIGINAL)
# Este arquivo é apenas para referência, pois ele já vem configurado com as variáveis necessárias

# Coordenadas da Fazenda (Padrão: PAD-DF Brasília)
FARM_NAME="Fazenda Modelo - PAD-DF"
LATITUDE=-15.9862
LONGITUDE=-47.4326

# Limiares de Alerta Agronômico
RAIN_THRESHOLD_MM=30.0
WIND_THRESHOLD_KMH=20.0

# Notificações por E-mail (SMTP)
EMAIL_ENABLED=False
SMTP_SERVER=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=seu_email@empresa.com.br
SMTP_PASSWORD=sua_senha_de_app_gerada
EMAIL_RECIPIENTS=gerente.campo@fazenda.com.br

# Notificações via WhatsApp (Twilio)
WHATSAPP_ENABLED=False
TWILIO_ACCOUNT_SID=ACxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
TWILIO_AUTH_TOKEN=xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
TWILIO_WHATSAPP_FROM=+14155238886
WHATSAPP_RECIPIENT=+5561999999999

# Notificações via Telegram (Bot / Grupo)
TELEGRAM_ENABLED=True
TELEGRAM_BOT_TOKEN=8788655646:AAHiTqa1gE1gu9K04e6GDvcKhv6S_gOv5hg
TELEGRAM_CHAT_ID=-1004306082452
