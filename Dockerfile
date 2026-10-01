# ==============================================================================
# Dockerfile Multi-Stage de Alta Performance para o AgroClima SaaS
# ==============================================================================
# 1. Base leve com Python 3.11 Slim (Debian)
# 2. Usuário não-root (non-root) para rigoroso Compliance de Segurança (SOC2 / ISO)
# 3. Buffer desligado para streaming em tempo real de logs
# ==============================================================================

FROM python:3.11-slim as base

# Evita geração de arquivos .pyc e força flush imediato de stdout/stderr nos logs
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DEBIAN_FRONTEND=noninteractive

WORKDIR /app

# Instala pacotes do sistema necessários para compilação leve (libpq para postgres)
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    gcc \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

# Instala o gerenciador de pacotes ultra-rápido 'uv'
RUN pip install --no-cache-dir uv

# Copia os arquivos de manifesto de dependências primeiro (aproveitamento de cache Docker)
COPY pyproject.toml .

# Instala as dependências de produção do projeto
RUN uv pip install --system --no-cache -r pyproject.toml

# Copia todo o código-fonte da aplicação para o contêiner
COPY . .

# Cria um usuário não-privilegiado 'agroclima' para execução segura
RUN useradd -m -u 1001 agroclima && \
    mkdir -p /app/data /app/logs && \
    chown -R agroclima:agroclima /app

USER agroclima

# Porta padrão de escuta da aplicação
EXPOSE 8000

# Healthcheck do contêiner para balanceadores de carga e orquestradores (Kubernetes / ECS)
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD curl -f http://localhost:8000/ || exit 1

# Comando de inicialização com Uvicorn otimizado para produção
CMD ["python", "-m", "uvicorn", "web_api:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "2"]
