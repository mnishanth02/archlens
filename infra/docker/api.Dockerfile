# ============================================================
# API / Worker image — shared by both 'api' and 'worker' services
# ============================================================
FROM python:3.11-slim AS base

# Install system dependencies:
# - git: needed for cloning repositories (worker)
# - curl: needed for healthcheck HTTP calls (api)
# - libpq-dev + gcc: needed to build psycopg2 from source if binary wheel is unavailable
RUN apt-get update && \
    apt-get install -y --no-install-recommends \
        git \
        curl \
        libpq-dev \
        gcc \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# E10: Ensure archlens package is importable even if editable install has no mappings
ENV PYTHONPATH=/app/src

# Copy dependency specification first (Docker layer caching)
COPY apps/api/pyproject.toml ./pyproject.toml

# E15: Create minimal source stub so setuptools can discover the package
RUN mkdir -p src/archlens && touch src/archlens/__init__.py

# Install Python dependencies
RUN pip install --no-cache-dir -e ".[dev]"

# Copy Alembic configuration
COPY apps/api/alembic.ini ./alembic.ini

# Copy application source code (overwrites the stub)
COPY apps/api/src/ ./src/

# Copy test files (needed for golden repo tests in CI, optional for prod)
COPY apps/api/tests/ ./tests/

# Expose API port
EXPOSE 8000

# Default CMD runs the API server
# Overridden in docker-compose.yml for:
#   - api: sh -c "alembic upgrade head && uvicorn archlens.main:app --host 0.0.0.0 --port 8000"
#   - worker: python -m archlens.worker_main
CMD ["python", "-m", "uvicorn", "archlens.main:app", "--host", "0.0.0.0", "--port", "8000"]
