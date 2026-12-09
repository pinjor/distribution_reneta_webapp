#!/bin/sh
# Backup service loop (docker-compose.prod.yml "backup"). Once a day, in hour BACKUP_HOUR_UTC
# (default 20 = 02:00 Asia/Dhaka), runs pg-backup.sh. Checks every 5 minutes.
set -u
HOUR=$(echo "${BACKUP_HOUR_UTC:-20}" | sed "s/^0*//")
HOUR=$(printf "%02d" "${HOUR:-0}")
echo "backup: daily at ${HOUR}:00 UTC, keeping ${BACKUP_KEEP_DAYS:-14} days in /backups"
while :; do
  today=$(date -u +%Y%m%d)
  if [ "$(date -u +%H)" = "$HOUR" ] && [ ! -f "/backups/.done-$today" ]; then
    if sh /scripts/pg-backup.sh; then
      rm -f /backups/.done-*
      touch "/backups/.done-$today"
    else
      echo "backup: FAILED at $(date -u), will retry in 5 minutes" >&2
    fi
  fi
  sleep 300
done
