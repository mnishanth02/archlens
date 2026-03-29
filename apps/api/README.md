# ArchLens API

Backend scaffold for the ArchLens architecture-mapping platform.

## Development

```bash
# Install dependencies
pip install -e ".[dev]"

# Run API server
uvicorn archlens.main:app --host 0.0.0.0 --port 8000 --reload

# Run worker
python -m archlens.worker_main

# Run migrations
ARCHLENS_MIGRATION_DB_URL=postgresql+psycopg2://... alembic upgrade head

# Run tests
pytest
```
