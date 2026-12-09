# Runbook

Day-to-day operation of the production stack. First-time setup is in `DEPLOYMENT.md`.

All commands run in the repository folder on the server. To keep them short:
```bash
alias dms='docker compose --env-file .env.prod -f docker-compose.prod.yml'
```

## Check health
```bash
dms ps                                  # every service "running"; backend "healthy"
curl -fsS https://<domain>/api/health   # {"status":"healthy","checks":{"database":"ok","redis":"ok"}}
dms logs --tail=100 backend             # API errors carry an error id; the user sees the same id
dms logs --tail=100 web                 # requests and nginx errors
df -h                                   # disk: database, uploads and backups
```
Every service restarts by itself after a crash or a server reboot (`restart: unless-stopped`). Docker must start on boot: `systemctl enable docker`.

| Symptom | Look at |
|---|---|
| Site down, `/api/health` fails | `dms ps`; `dms logs backend`. If the API is restarting, the last lines say why (e.g. a refused production setting, failed migration) |
| `/api/health` returns 503 | database down: `dms logs postgres`, disk space |
| Users get 502 | API not healthy yet or crashed: `dms logs backend` |
| Certificate expired | `dms logs certbot`; renew by hand: `dms run --rm certbot renew --webroot -w /var/www/certbot`, then `dms exec web nginx -s reload` |
| "Something went wrong on the server" | `dms logs backend \| grep <error id>` |

## Deploy an update
```bash
git fetch && git checkout arif-v2 && git pull --ff-only
dms exec backup sh /scripts/pg-backup.sh     # backup first
dms up -d --build                            # rebuilds web + API; the API runs new migrations on start
dms ps && curl -fsS https://<domain>/api/health
```
Users stay signed in. The API is down for the few seconds its container restarts.

## Roll back
1. `git log --oneline` and pick the previous good commit; `git checkout <commit>`.
2. If the bad release ran a **new migration**, restore the backup taken just before it (below). Otherwise go straight to step 3.
3. `dms up -d --build`.

## Consistency checks (daily in the first weeks, then weekly)
Signed in as an administrator, open these API addresses in the browser (or call them with the admin's token):
- `/api/stock/maintenance/consistency-check`: batch balances, depot totals, the stock ledger and open reservations agree.
- `/api/billing/consistency-check`: each memo's collected amount equals its collection records, nothing is collected above the delivered value, and every deposit adds up (deposit + cash handed in = total) and covers exactly its collections.

Both return `"ok": true`. If not, the `issues` list names the memo, batch or deposit; do not correct the database by hand: fix it with a stock adjustment or by contacting the developer.

## Backups
The `backup` service writes, once a day at `BACKUP_HOUR_UTC` (default 20:00 UTC = 02:00 Dhaka):
- `backups/db/<db>-YYYYMMDD-HHMM.dump`: the whole database (pg_dump custom format, checked readable after writing)
- `backups/uploads/uploads-YYYYMMDD-HHMM.tar.gz`: deposit slips and photos

Files older than `BACKUP_KEEP_DAYS` (default 14) are deleted. `dms logs backup` shows each run. Take one now: `dms exec backup sh /scripts/pg-backup.sh`.

**Copy the `backups` folder off the server** (another machine, cloud storage) at least weekly.

## Restore drill (do it monthly)
Restores the newest dump into a scratch database next to the live one, prints row counts, then drops it. The live database is not touched.
```bash
dms exec backup sh /scripts/restore-drill.sh                  # newest dump
dms exec backup sh /scripts/restore-drill.sh /backups/db/<file>.dump
```
It must end with "Restore drill OK". Compare the counts with what you expect.

## Restore from a backup
This replaces the live data with the backup. Everything after the backup time is lost.
```bash
dms stop web backend
dms exec backup sh /scripts/pg-backup.sh                       # keep the current state, just in case
dms exec backup sh /scripts/restore.sh /backups/db/<file>.dump YES
# uploaded files, if they were lost too:
docker run --rm -v "$PWD/backups:/b:ro" -v renata_dms_uploads:/data/uploads alpine:3 \
  tar -C /data -xzf /b/uploads/<uploads file>.tar.gz
dms start backend web
```
The `backup` service mounts uploads read-only, so the uploads restore uses a one-off container. `renata_dms_uploads` is the volume name (`docker volume ls`). If `BACKUP_DIR` is not `./backups`, use that folder instead of `$PWD/backups`.

## Users
- **New user, role, depot, phone, block or unblock:** an administrator on the web, Master Data → Employees. Delivery persons get role `delivery` and a phone number (their app login).
- **Forgotten password:** an administrator sets a new one on the same screen. The user changes it after signing in.
- **First administrator, or all administrators locked out:** `dms exec backend python -m db.create_admin --email <email> --first-name <name>` (asks for the password).
- **Lost or stolen phone:** block the delivery person on the web. Every request checks it, so the app stops working at once; unblock and set a new password on the new phone.

## Rotate secrets
- **`SECRET_KEY`:** put a new `openssl rand -hex 32` in `.env.prod`, then `dms up -d backend`. Everyone, app users included, must sign in again.
- **Database password:**
  ```bash
  dms exec postgres psql -U <POSTGRES_USER> -d <POSTGRES_DB> -c "ALTER USER <POSTGRES_USER> PASSWORD '<new hex password>'"
  ```
  Then put the same value in `POSTGRES_PASSWORD` in `.env.prod` and run `dms up -d backend backup`. The `postgres` service keeps its data; the variable only matters when the volume is first created.
- Keep the updated `.env.prod` in the password manager.

## Logs
Docker keeps 5 × 10 MB of logs per service (`dms logs <service>`). The audit log of business actions (who approved, collected or changed what) is in the web app: Platform → Audit Logs.

## Android app updates
Build a new APK as in `DEPLOYMENT.md` §6 with a higher `version:` and the **same signing key**, and share it with the delivery staff. Installing it over the old one keeps their sign-in.
