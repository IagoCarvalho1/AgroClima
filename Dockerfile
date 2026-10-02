# ==============================================================================
# 🐳 DOCKERFILE - A RECEITA DE BOLO PARA MONTAR O CONTAINER DO AGROCLIMA
# ==============================================================================
# 💡 O QUE É O DOCKERFILE? (EXPLICAÇÃO PARA INICIANTES)
# Imagine que você comprou um computador novo zerado na loja. 
# O Dockerfile é a lista de passos automáticos que ensina o Docker a:
# 1. Escolher qual sistema operacional usar (Linux Debian com Python 3.11).
# 2. Instalar ferramentas de compilação e drivers de banco de dados.
# 3. Baixar as bibliotecas do projeto (FastAPI, SQLAlchemy, etc.).
# 4. Copiar o seu código-fonte para dentro do computador virtual.
# 5. Criar um usuário seguro e dar o comando de partida do servidor.
# ==============================================================================

# PASSO 1: A IMAGEM BASE DO SISTEMA OPERACIONAL
# 'python:3.11-slim' é uma versão enxuta do Linux Debian que já vem com o Python 3.11.
# Ela é leve (poucos megabytes), diminuindo o tempo de download e aumentando a segurança.
FROM python:3.11-slim as base


# PASSO 2: VARIÁVEIS DE AMBIENTE OPERACIONAIS DO SISTEMA
# Configuramos o comportamento interno do Python e do instalador Linux:
#
# 1. PYTHONDONTWRITEBYTECODE=1:
#    Por padrão, o Python cria pastas '__pycache__' e arquivos '.pyc' compilados.
#    Em containers Docker, isso é desnecessário e só gasta espaço em disco e memória.
#    Essa linha diz: "Python, rode direto na memória e não suje o disco com arquivos .pyc!".
#
# 2. PYTHONUNBUFFERED=1:
#    Por padrão, o Python costuma guardar mensagens de print() e logs em uma 'fila de espera' (buffer)
#    antes de cuspir na tela. Isso pode fazer você achar que o sistema travou quando na verdade
#    ele só estava guardando o log. 
#    Essa linha força o Python a cuspir os logs NO MESMO MILISSEGUNDO em que acontecem,
#    permitindo que você veja em tempo real com 'docker logs'.
#
# 3. DEBIAN_FRONTEND=noninteractive:
#    Avisa ao instalador do Linux (apt-get) que não há nenhum humano na frente da tela para responder
#    perguntas como "Você deseja continuar? (S/N)". O Linux instala tudo no modo automático silencioso.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DEBIAN_FRONTEND=noninteractive


# PASSO 3: A PASTA DE TRABALHO DENTRO DO CONTAINER
# Cria a pasta '/app' dentro do Linux e entra nela (equivalente a um 'cd /app').
# A partir de agora, qualquer comando ou cópia acontecerá dentro dessa pasta.
WORKDIR /app


# PASSO 4: INSTALAÇÃO DE PACOTES NATIVOS DO SISTEMA OPERACIONAL
# Antes de instalar o Python, precisamos de ferramentas essenciais do próprio Linux:
# - 'curl': Utilitário de rede para testar se a aplicação está viva (healthcheck).
# - 'gcc': Compilador C necessário para compilar bibliotecas com partes em C nativo.
# - 'libpq-dev': Drivers oficiais da biblioteca C do PostgreSQL, necessários para o psycopg2.
# - 'rm -rf /var/lib/apt/lists/*': Deleta os arquivos temporários de instalação para deixar a imagem limpa e leve.
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    gcc \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*


# PASSO 5: INSTALADOR DE DEPENDÊNCIAS ULTRA-RÁPIDO ('uv')
# O 'pip' tradicional pode demorar minutos para instalar bibliotecas grandes.
# O 'uv' é uma ferramenta moderna escrita em Rust que instala as mesmas dependências em segundos!
RUN pip install --no-cache-dir uv


# PASSO 6: ESTRATÉGIA DE CACHE DO DOCKER (O TRUQUE DE VELOCIDADE)
# Por que copiamos APENAS o 'pyproject.toml' agora e não o código todo de uma vez?
# O Docker memoriza cada linha em 'camadas de cache'. Se você só mexer numa linha de código no Python,
# o Docker percebe que o 'pyproject.toml' não mudou e PULA toda a instalação pesada das bibliotecas,
# fazendo o seu 'docker compose up' reconstruir em 1 ou 2 segundos!
COPY pyproject.toml .

# Instala todas as bibliotecas listadas no pyproject.toml (FastAPI, SQLAlchemy, Uvicorn, etc.)
RUN uv pip install --system --no-cache -r pyproject.toml


# PASSO 7: COPIAR O CÓDIGO-FONTE DA APLICAÇÃO
# Agora sim: copia todos os seus arquivos locais (web_api.py, agrimonitor/, frontend/)
# para dentro da pasta '/app' do container.
COPY . .


# PASSO 8: SEGURANÇA CORPORATIVA (USUÁRIO NÃO-ROOT / LEAST PRIVILEGE)
# Por padrão, o Docker roda como 'root' (o administrador supremo). Se um hacker invadisse
# a aplicação web, ele teria controle total do servidor.
# Para evitar isso (boa prática rigorosa de SOC2 e ISO 27001):
# 1. Criamos um usuário comum chamado 'agroclima' (ID 1001) sem privilégios de superusuário.
# 2. Criamos as pastas de 'data' e 'logs' e damos a posse delas ao usuário 'agroclima'.
# 3. Ativamos esse usuário com o comando 'USER agroclima'.
RUN useradd -m -u 1001 agroclima && \
    mkdir -p /app/data /app/logs && \
    chown -R agroclima:agroclima /app

USER agroclima


# PASSO 9: DECLARAÇÃO DA PORTA DE REDE
# Informa ao Docker que este container aceita conexões pela porta 8000.
EXPOSE 8000


# PASSO 10: O EXAME DE SAÚDE DO CONTAINER (HEALTHCHECK)
# A cada 30 segundos, o Docker faz uma chamada HTTP para 'http://localhost:8000/'.
# Se o servidor responder com sucesso, o container ganha a etiqueta '(healthy)'.
# Se o servidor travar ou morrer, o Docker avisa e pode reiniciar o container automaticamente.
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD curl -f http://localhost:8000/ || exit 1


# PASSO 11: O COMANDO FINAL QUE INICIA A APLICAÇÃO
# Quando o container termina de subir, ele executa o servidor ASGI Uvicorn:
# - 'web_api:app': Procura o arquivo 'web_api.py' e executa a aplicação FastAPI chamada 'app'.
# - '--host 0.0.0.0': Aceita conexões vindas de qualquer lugar (da sua máquina ou da rede).
# - '--port 8000': Roda na porta 8000.
# - '--workers 2': Cria 2 operários em paralelo para atender múltiplos fazendeiros ao mesmo tempo!
CMD ["python", "-m", "uvicorn", "web_api:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "2"]
