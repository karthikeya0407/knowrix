#!/bin/sh
# Restore the production database (and optionally uploaded files) from deploy/backup.sh files.
#
#   sh deploy/restore.sh --yes backups/knowrix-<time>.dump [backups/uploads-<time>.tar.gz]
#
# Replaces the current database contents. The API and the worker are stopped during the restore
# and started again afterwards. --yes is required so it is never run by accident.
set -eu
export MSYS_NO_PATHCONV=1

if [ "${1:-}" != "--yes" ] || [ -z "${2:-}" ]; then
  echo "usage: sh deploy/restore.sh --yes <database.dump> [uploads.tar.gz]" >&2
  exit 2
fi
dump=$2
uploads=${3:-}
compose="docker compose -f docker-compose.prod.yml --env-file .env.production"

$compose exec -T postgres pg_restore --list < "$dump" > /dev/null
[ -z "$uploads" ] || gzip -t "$uploads"

$compose stop api worker
$compose exec -T postgres sh -c \
  'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists --no-owner --single-transaction' \
  < "$dump"
echo "database restored from $dump"
if [ -n "$uploads" ]; then
  # Files in the backup are put back; newer files stay and are removed by the cleanup job once
  # no document refers to them (KNOWRIX_CLEANUP_FILE_AGE_SECONDS).
  $compose run --rm --no-deps -T --entrypoint tar api -xzf - -C /data < "$uploads"
  echo "uploads restored from $uploads"
fi
$compose up -d --wait api worker
echo "API and worker running again"
