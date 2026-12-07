#!/bin/sh
# One backup: database (pg_dump custom format, checked readable) and uploaded files (deposit slips, photos).
# Connection from PGHOST/PGDATABASE/PGUSER/PGPASSWORD. Run it by hand any time:
#   docker compose --env-file .env.prod -f docker-compose.prod.yml exec backup sh /scripts/pg-backup.sh
set -eu
stamp=$(date -u +%Y%m%d-%H%M)
keep="${BACKUP_KEEP_DAYS:-14}"
mkdir -p /backups/db /backups/uploads

db="/backups/db/${PGDATABASE}-${stamp}.dump"
pg_dump --format=custom --no-owner --file="$db.part"
pg_restore --list "$db.part" >/dev/null   # fails if the dump is unreadable
mv "$db.part" "$db"

if [ -d /data/uploads ]; then
  tar -C /data -czf "/backups/uploads/uploads-${stamp}.tar.gz.part" uploads
  mv "/backups/uploads/uploads-${stamp}.tar.gz.part" "/backups/uploads/uploads-${stamp}.tar.gz"
fi

find /backups/db -name '*.dump' -mtime +"$keep" -delete
find /backups/uploads -name '*.tar.gz' -mtime +"$keep" -delete
find /backups -name '*.part' -mmin +120 -delete

echo "backup: $(date -u '+%Y-%m-%d %H:%M') UTC  $(du -h "$db" | cut -f1)  $db"
