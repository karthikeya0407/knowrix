#!/usr/bin/env bash
# Starts Knowrix inside the Hugging Face Space: a private Redis, the database migrations, then the
# API, the worker and nginx (port 7860). If any of them stops, the container stops and Hugging
# Face restarts it.
#
# Space secrets (Settings > Variables and secrets):
#   DATABASE_URL       the Neon connection string (postgresql://owner:password@host/db?...)
#   INVITE_CODE        sign-up needs this code: invite-only (required)
#   ANTHROPIC_API_KEY  for written answers (optional: without it, Ask says answers are off)
#   JWT_SECRET         optional; without it sessions end when the Space restarts
set -euo pipefail

: "${DATABASE_URL:?Add the DATABASE_URL secret: your Neon connection string}"
: "${INVITE_CODE:?Add the INVITE_CODE secret: sign-up is invite-only}"

random() { python -c 'import secrets; print(secrets.token_urlsafe(32))'; }

# The connection string's parts. Its owner account runs the migrations only; the app connects
# as a role that can read and write rows but not change the schema.
eval "$(python - <<'PY'
import os, shlex
from urllib.parse import unquote, urlsplit
url = urlsplit(os.environ["DATABASE_URL"])
for name, value in {
    "DB_OWNER_USER": unquote(url.username or ""),
    "DB_OWNER_PASSWORD": unquote(url.password or ""),
    "KNOWRIX_DATABASE_HOST": url.hostname or "",
    "KNOWRIX_DATABASE_PORT": str(url.port or 5432),
    "KNOWRIX_DATABASE_NAME": url.path.lstrip("/") or "neondb",
}.items():
    print(f"export {name}={shlex.quote(value)}")
PY
)"
unset DATABASE_URL

# Per-start secrets that nothing outside this container needs.
export KNOWRIX_REDIS_PASSWORD="$(random)"
APP_DATABASE_PASSWORD="$(random)"
export KNOWRIX_JWT_SECRET_KEY="${JWT_SECRET:-$(random)}"
export KNOWRIX_ANTHROPIC_API_KEY="${ANTHROPIC_API_KEY:-}"
export KNOWRIX_REGISTRATION_INVITE_CODE="$INVITE_CODE"
export KNOWRIX_CORS_ORIGINS="[\"https://${SPACE_HOST:-localhost}\"]"
unset ANTHROPIC_API_KEY INVITE_CODE JWT_SECRET
mkdir -p /tmp/uploads /tmp/redis

# Redis: local only, nothing on disk (the queue, the cache and rate limits; job state lives in
# PostgreSQL, so a restart loses no work).
umask 077
cat > /tmp/redis/redis.conf <<EOF
bind 127.0.0.1
port 6379
requirepass ${KNOWRIX_REDIS_PASSWORD}
save ""
appendonly no
dir /tmp/redis
EOF
umask 022
redis-server /tmp/redis/redis.conf &

# The schema, then the app's own database role with a fresh password.
KNOWRIX_DATABASE_USER="$DB_OWNER_USER" KNOWRIX_DATABASE_PASSWORD="$DB_OWNER_PASSWORD" \
  alembic upgrade head
KNOWRIX_DATABASE_USER="$DB_OWNER_USER" KNOWRIX_DATABASE_PASSWORD="$DB_OWNER_PASSWORD" \
  KNOWRIX_APP_DATABASE_USER=knowrix_app KNOWRIX_APP_DATABASE_PASSWORD="$APP_DATABASE_PASSWORD" \
  python -m app.db.app_role
unset DB_OWNER_USER DB_OWNER_PASSWORD
export KNOWRIX_DATABASE_USER=knowrix_app KNOWRIX_DATABASE_PASSWORD="$APP_DATABASE_PASSWORD"

uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-server-header \
  --proxy-headers --forwarded-allow-ips 127.0.0.1 &
celery -A app.worker worker --pool threads --concurrency 2 \
  --queues ingestion,embedding,evaluation --loglevel INFO --without-mingle --without-gossip &
nginx -c /app/space/nginx.conf -g 'daemon off;' &

wait -n
exit $?
