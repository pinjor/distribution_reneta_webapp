#!/bin/sh
# Restore the LIVE database from a dump. Destroys the current data. Stop the API first
# (docs/RUNBOOK.md, "Restore from a backup"):
#   docker compose --env-file .env.prod -f docker-compose.prod.yml stop backend web
#   docker compose --env-file .env.prod -f docker-compose.prod.yml exec backup sh /scripts/restore.sh /backups/db/<file>.dump YES
set -eu
dump="${1:-}"
[ -n "$dump" ] && [ -f "$dump" ] || { echo "Usage: restore.sh <dump file> YES" >&2; exit 1; }
[ "${2:-}" = "YES" ] || { echo "This replaces database $PGDATABASE. Add YES as the second argument to go ahead." >&2; exit 1; }

echo "Restoring $dump into $PGDATABASE ..."
pg_restore --clean --if-exists --no-owner --exit-on-error --single-transaction --dbname="$PGDATABASE" "$dump"
echo "Done. Schema version: $(psql -tAc 'SELECT version_num FROM alembic_version')"
echo "Restore uploads separately if needed (see RUNBOOK). Then start backend and web."
