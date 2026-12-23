#!/bin/sh
# Back up the production database and uploaded files (Phase 20, docs/DEPLOYMENT.md).
#
#   sh deploy/backup.sh [folder]          # from the repository root; default folder: backups
#
# Writes knowrix-<UTC time>.dump (pg_dump custom format, checked with pg_restore --list) and
# uploads-<UTC time>.tar.gz (checked with gzip -t). Redis is not backed up: jobs live in
# PostgreSQL, and the worker re-sends unfinished ones (app/jobs/sweep.py).
# BACKUP_KEEP_DAYS=N also removes this script's own backups older than N days (default: keep all).
set -eu
export MSYS_NO_PATHCONV=1 # Git Bash on Windows: pass container paths unchanged

folder=${1:-backups}
compose="docker compose -f docker-compose.prod.yml --env-file .env.production"
stamp=$(date -u +%Y%m%dT%H%M%SZ)
dump="$folder/knowrix-$stamp.dump"
uploads="$folder/uploads-$stamp.tar.gz"
mkdir -p "$folder"

$compose exec -T postgres sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --format=custom' > "$dump.partial"
$compose exec -T postgres pg_restore --list < "$dump.partial" > /dev/null
mv "$dump.partial" "$dump"
echo "database: $dump ($(wc -c < "$dump") bytes)"

$compose exec -T api tar -czf - -C /data uploads > "$uploads.partial"
gzip -t "$uploads.partial"
mv "$uploads.partial" "$uploads"
echo "uploads:  $uploads ($(wc -c < "$uploads") bytes)"

if [ -n "${BACKUP_KEEP_DAYS:-}" ]; then
  find "$folder" -maxdepth 1 -type f \( -name 'knowrix-*.dump' -o -name 'uploads-*.tar.gz' \) \
    -mtime +"$BACKUP_KEEP_DAYS" -print -exec rm -f {} \;
fi
