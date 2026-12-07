#!/bin/sh
# Restore drill: restores a dump into a scratch database next to the live one, prints row counts,
# then drops the scratch database. The live database is not touched.
#   docker compose --env-file .env.prod -f docker-compose.prod.yml exec backup sh /scripts/restore-drill.sh [dump]
# Without an argument it uses the newest dump in /backups/db.
set -eu
dump="${1:-$(ls -1t /backups/db/*.dump 2>/dev/null | head -n 1)}"
[ -n "$dump" ] && [ -f "$dump" ] || { echo "No dump found" >&2; exit 1; }
scratch="restore_drill_$(date -u +%Y%m%d%H%M%S)"

echo "Restoring $dump into $scratch ..."
createdb "$scratch"
trap 'dropdb --if-exists "$scratch"' EXIT
pg_restore --no-owner --exit-on-error --dbname="$scratch" "$dump"

echo "Row counts in the restored copy:"
for t in alembic_version employees customers products orders collection_transactions stock_ledger; do
  n=$(psql -d "$scratch" -tAc "SELECT count(*) FROM $t" 2>/dev/null || echo "missing")
  printf '  %-26s %s\n' "$t" "$n"
done
echo "Schema version: $(psql -d "$scratch" -tAc 'SELECT version_num FROM alembic_version')"
echo "Restore drill OK ($scratch dropped)."
