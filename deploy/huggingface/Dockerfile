# syntax=docker/dockerfile:1
# Knowrix on Hugging Face Spaces (free CPU hardware): one container with the web app (nginx), the
# API, the background worker and a private Redis; the database is a hosted PostgreSQL (Neon).
# Built by Hugging Face from the Space repository that deploy/huggingface/publish.py assembles:
# this file at the root, beside backend/ and frontend/.

# 1. The web app's static files.
FROM node:24-alpine AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-fund --no-audit
COPY frontend/ ./
RUN npm run build

# 2. The backend's Python environment and its local models, as in backend/Dockerfile.
FROM ghcr.io/astral-sh/uv:0.13.5 AS uv

FROM python:3.12-slim-trixie AS backend
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/app/.venv
WORKDIR /app
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
COPY backend/app ./app
COPY backend/alembic ./alembic
COPY backend/alembic.ini ./
ENV KNOWRIX_EMBEDDING_CACHE_DIR=/app/.models
RUN /app/.venv/bin/python -m app.prefetch --verify

# 3. The running container. Hugging Face runs it as user 1000; only /tmp is writable.
FROM python:3.12-slim-trixie
RUN apt-get update \
 && apt-get install -y --no-install-recommends nginx redis-server ca-certificates \
 && rm -rf /var/lib/apt/lists/* \
 && useradd --create-home --uid 1000 user
WORKDIR /app
COPY --from=backend /app /app
COPY --from=web /web/dist /app/web
COPY frontend/deploy/security-headers.conf /etc/nginx/knowrix/security-headers.conf
COPY nginx.conf entrypoint.sh /app/space/
RUN chmod 755 /app/space/entrypoint.sh
ENV PATH=/app/.venv/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HF_HUB_OFFLINE=1 \
    KNOWRIX_ENVIRONMENT=production \
    KNOWRIX_LOG_FORMAT=json \
    KNOWRIX_UPLOAD_DIR=/tmp/uploads \
    KNOWRIX_EMBEDDING_CACHE_DIR=/app/.models \
    KNOWRIX_METRICS_ENDPOINT_ENABLED=false \
    KNOWRIX_DATABASE_SSL_MODE=verify-full \
    KNOWRIX_DATABASE_SSL_ROOT_CERT=/etc/ssl/certs/ca-certificates.crt \
    KNOWRIX_CHAT_DAILY_SPEND_LIMIT_USD=0.25 \
    KNOWRIX_STORAGE_QUOTA_BYTES=20971520
USER user
EXPOSE 7860
CMD ["/app/space/entrypoint.sh"]
