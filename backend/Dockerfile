# syntax=docker/dockerfile:1
# The production image (Phase 20, TD-092): one image for the API, the worker and migrations.
#   docker build -t knowrix-backend:<tag> --build-arg GIT_COMMIT=$(git rev-parse HEAD) backend
# Python packages come from uv.lock exactly; the embedding and reranking models are downloaded
# while building, so containers never download anything at runtime.

ARG PYTHON_IMAGE=python:3.12-slim-trixie

FROM ghcr.io/astral-sh/uv:0.13.5 AS uv

FROM ${PYTHON_IMAGE} AS build
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/app/.venv
WORKDIR /app
# Dependencies first: this layer is reused until uv.lock changes.
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv uv sync --locked --no-dev --no-install-project
COPY app ./app
COPY alembic ./alembic
COPY alembic.ini ./

FROM build AS models
# The models named in the default settings (an override at runtime needs a new image),
# checked against the SHA-256 of every file pinned in app/prefetch.py.
ENV KNOWRIX_EMBEDDING_CACHE_DIR=/app/.models
RUN /app/.venv/bin/python -m app.prefetch --verify

FROM ${PYTHON_IMAGE} AS runtime
ARG GIT_COMMIT=""
LABEL org.opencontainers.image.title="knowrix-backend" \
      org.opencontainers.image.source="https://github.com/karthikeya0407/knowrix" \
      org.opencontainers.image.revision="${GIT_COMMIT}"
# A user without a login shell or home; the code and models belong to root, so they cannot be
# changed by the running process. Only /data/uploads is writable.
RUN groupadd --system --gid 10001 knowrix \
 && useradd --system --uid 10001 --gid knowrix --no-create-home --shell /usr/sbin/nologin knowrix \
 && mkdir -p /data/uploads && chown knowrix:knowrix /data/uploads
WORKDIR /app
COPY --from=build /app /app
COPY --from=models /app/.models /app/.models
ENV PATH=/app/.venv/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HF_HUB_OFFLINE=1 \
    KNOWRIX_ENVIRONMENT=production \
    KNOWRIX_UPLOAD_DIR=/data/uploads \
    KNOWRIX_EMBEDDING_CACHE_DIR=/app/.models \
    KNOWRIX_METRICS_ENDPOINT_ENABLED=false \
    KNOWRIX_GIT_COMMIT=${GIT_COMMIT}
USER knowrix
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=5s --start-period=30s --retries=3 \
  CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health', timeout=4)"]
# The API. The worker and migrations use the same image with another command
# (docker-compose.prod.yml). WEB_CONCURRENCY sets the number of API processes.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-server-header"]
