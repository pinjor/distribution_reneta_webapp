# Deployment

How to put the Renata DMS on the production server and build the release Android app. For day-to-day operations (updates, backups, restores, users, secrets) see `RUNBOOK.md`.

The code to deploy is branch **`arif-v2`** (the manager's design with the v1 logic). There are two ways to run it:

| Way | Stack | Use it for |
|---|---|---|
| **A. Production stack** (this document, recommended for real data) | `docker-compose.prod.yml`: nginx with HTTPS, API with several workers in production mode, nightly backups, certificate renewal | Go-live on the manager's server or any Linux server |
| **B. The manager's staging server** | `docker-compose.yml` on `/var/www/renetapp`, updated by the GitHub workflow **Deploy arif-v2 (manual)** (`.github/workflows/deploy-arif-v2.yml`) | Testing on reneta.apptriangle.com. See "Deploying to the staging server" at the end |

`docker-compose.yml` has no backup service and runs the API in development mode unless the server's `.env` sets `ENVIRONMENT=production`; use way A for real data.

## What runs
| Service | Image | Role |
|---|---|---|
| `web` | built from `nginx/Dockerfile.prod` | nginx: serves the built React app, proxies `/api` to the API, HTTPS, security headers. The only service with host ports (80, 443) |
| `backend` | built from `backend/Dockerfile` | FastAPI, several uvicorn workers, `ENVIRONMENT=production`. Runs `alembic upgrade head` on every start |
| `postgres` | postgres:16-alpine | database (volume `pg_data`) |
| `redis` | redis:7-alpine | cache (volume `redis_data`) |
| `certbot` | certbot/certbot | renews the HTTPS certificate |
| `backup` | postgres:16-alpine | nightly database + uploads backup into `BACKUP_DIR` |

Uploaded files (deposit slips, chemist and profile photos) live in the `uploads` volume. Container logs are rotated (5 × 10 MB per service).

## Before you start
- A Linux server with Docker Engine 24+ and the Compose plugin. The current server is 118.179.223.42.
- **A domain name** whose DNS A record points to the server, e.g. `dms.renata.example`. Needed for HTTPS; the release Android app talks to HTTPS only.
- Ports 80 and 443 open to the internet. Nothing else needs to be open: Postgres and Redis are not published.
- At least 2 CPU cores, 4 GB RAM and 20 GB free disk, plus room for backups.

The old trial stack on the server (`swift_distro_*` containers, port 8081) is separate. Stop it before go-live so it does not hold port 80: `docker compose --env-file deploy.server.env -f docker-compose.yml -f docker-compose.server.yml down` (its volumes stay).

## 1. Get the code and settings
```bash
git clone -b arif-v2 <repo-url> renata-dms && cd renata-dms
cp .env.prod.example .env.prod
chmod 600 .env.prod
openssl rand -hex 24    # POSTGRES_PASSWORD
openssl rand -hex 32    # SECRET_KEY
nano .env.prod          # DOMAIN, CORS_ORIGINS=https://<domain>, the two secrets
```
`.env.prod` is git-ignored. Keep a copy of it in a password manager: without `POSTGRES_PASSWORD` the backups cannot be restored into this stack, and changing `SECRET_KEY` signs everyone out.

The API refuses to start in production with the default secret, a secret shorter than 32 characters, the default database password or `REQUIRE_AUTH=false`.

## 2. First HTTPS certificate
nginx needs the certificate before it can start with `NGINX_SITE=https`, so the first one is requested with certbot's own web server on port 80:
```bash
docker compose --env-file .env.prod -f docker-compose.prod.yml run --rm -p 80:80 \
  --entrypoint certbot certbot certonly --standalone \
  -d <domain> --email <it-contact-email> --agree-tos --no-eff-email
```
After that the `certbot` service renews it automatically (checks twice a day), and nginx reloads every 6 hours to pick up a renewed certificate.

## 3. Start
```bash
docker compose --env-file .env.prod -f docker-compose.prod.yml up -d --build
docker compose --env-file .env.prod -f docker-compose.prod.yml ps      # all "running"; backend "healthy"
curl -fsS https://<domain>/api/health                                  # {"status":"healthy",...}
```
Start-up order is handled by healthchecks: Postgres and Redis, then the API (after migrations), then nginx.

## 4. First administrator
The production database starts empty: migrations only, no demo data. Never run the `db/seed_*` scripts on production. Create the first administrator (the password is typed at the prompt):
```bash
docker compose --env-file .env.prod -f docker-compose.prod.yml exec backend \
  python -m db.create_admin --email <admin-email> --first-name IT --last-name Admin
```
Then sign in on `https://<domain>` and continue with Phase 8: depots, then Master Data → Data Import (products and prices, customers, routes, route stops, users, opening stock), then user accounts for depot staff and delivery persons.

## 5. Trial without a domain (optional)
Until the domain exists the same stack can run over plain HTTP on the server's IP: set `NGINX_SITE=http` (and e.g. `HTTP_PORT=8081`, `CORS_ORIGINS=http://118.179.223.42:8081`) and skip step 2. Use it only for a trial with test data: passwords travel unencrypted, and only a debug build of the app can talk to it. Switch to `NGINX_SITE=https` before real data goes in.

## 6. Android release app
The app's server address is fixed at build time. Build on a PC with Flutter and JDK 17 (see the app's `CLAUDE.md`).

**Signing key, made once by the owner's IT and kept safe.** Losing it means the app can never be updated in place.
```bash
keytool -genkey -v -keystore upload-keystore.jks -keyalg RSA -keysize 2048 -validity 10000 -alias upload
```
Put the keystore at `flutter_app/android/app/upload-keystore.jks` and create `flutter_app/android/key.properties` with:
```
storePassword=<keystore password>
keyPassword=<key password>
keyAlias=upload
storeFile=upload-keystore.jks
```
Both files are git-ignored. Without them the release build is signed with debug keys, which is fine for testing but not for staff phones.

**Build:**
```bash
cd flutter_app
flutter build apk --release --dart-define=API_BASE_URL=https://<domain>/api
# or, when Flutter picks the wrong Java:  cd android && ./gradlew assembleRelease -Pdart-defines=$(echo -n "API_BASE_URL=https://<domain>/api" | base64)
```
The APK is in `build/app/outputs/flutter-apk/app-release.apk`. Raise `version:` in `pubspec.yaml` (e.g. `1.0.1+2`) for every release you hand out; Android refuses to install a lower build number over a higher one. For the Play Store, build an app bundle with `flutter build appbundle` instead.

## 7. After going live
- Run both consistency checks once a day for the first weeks (as an administrator): `GET /api/stock/maintenance/consistency-check` and `GET /api/billing/consistency-check`. Both must return `"ok": true` (see `RUNBOOK.md`).
- Check that tomorrow morning's backup exists: `ls -lh backups/db` (see `RUNBOOK.md`).
- Run a restore drill once: `RUNBOOK.md`, "Restore drill".
- Add an uptime check (for example UptimeRobot, free) on `https://<domain>/api/health`. It returns 503 when the database is down.
- Copy `backups/` off the server regularly (another machine or cloud storage). A backup on the same disk does not survive a disk failure.

## Deploying to the staging server (way B)
The manager's server (`/var/www/renetapp`, reneta.apptriangle.com) runs `docker-compose.yml` with its own `.env`. Branch `new-version` deploys there automatically; **arif-v2 deploys only by hand**:
1. GitHub → Actions → **Deploy arif-v2 (manual)** → Run workflow → type `DEPLOY`.
2. The workflow pulls arif-v2, writes a database backup to `~/renetapp-backups/before-arif-v2-*.dump` on the server, rebuilds, and restarts. The API applies the migrations on start: the manager's database (at `f3_export_draft`) is upgraded in place to the latest revision (rehearsed on a copy: data kept, lifecycle check 55/55).
3. It waits until the API is healthy.

The next push to `new-version` would deploy the manager's code over it again (its database is then newer than his code expects). Agree with the manager which branch the server follows before running it.
