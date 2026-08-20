# Backend image: FastAPI served by uvicorn over a mounted SQLite volume.
FROM python:3.12-slim AS base

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Install dependencies first for better layer caching.
COPY backend/pyproject.toml ./pyproject.toml
# A minimal package tree so `pip install -e` can resolve the project.
RUN mkdir -p app && touch app/__init__.py
RUN pip install --no-cache-dir -e ".[dev]"

# Now copy the real source (overwrites the placeholder package).
COPY backend/ ./

# The SQLite database lives on a mounted volume so it survives recreation.
ENV GRE_DATABASE_URL=sqlite:////data/gre_prep.db \
    GRE_HOST=0.0.0.0 \
    GRE_PORT=8000 \
    GRE_ENV=production
RUN mkdir -p /data
VOLUME ["/data"]

EXPOSE 8000

# Entry: run migrations to head, then serve.
COPY infra/backend-entrypoint.sh /usr/local/bin/backend-entrypoint.sh
RUN chmod +x /usr/local/bin/backend-entrypoint.sh
ENTRYPOINT ["/usr/local/bin/backend-entrypoint.sh"]
