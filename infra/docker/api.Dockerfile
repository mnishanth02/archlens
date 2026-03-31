# ============================================================
# API / Worker image — shared by both 'api' and 'worker' services
# ============================================================
FROM python:3.11-slim AS builder

RUN apt-get update && \
    apt-get install -y --no-install-recommends \
        gcc \
        libpq-dev \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY apps/api/pyproject.toml ./pyproject.toml
COPY apps/api/README.md ./README.md
COPY apps/api/src/ ./src/

RUN pip install --no-cache-dir ".[dev]"

FROM python:3.11-slim AS runtime

RUN apt-get update && \
    apt-get install -y --no-install-recommends \
        curl \
        git \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
ENV PYTHONPATH=/app/src

COPY --from=builder /app/pyproject.toml ./pyproject.toml
COPY --from=builder /app/README.md ./README.md
COPY apps/api/alembic.ini ./alembic.ini
COPY --from=builder /app/src/ ./src/

RUN pip install --no-cache-dir . && \
    useradd --create-home --shell /bin/bash appuser && \
    mkdir -p /app/repo_work && \
    chown -R appuser:appuser /app

USER appuser

EXPOSE 8000

CMD ["python", "-m", "uvicorn", "archlens.main:app", "--host", "0.0.0.0", "--port", "8000"]
