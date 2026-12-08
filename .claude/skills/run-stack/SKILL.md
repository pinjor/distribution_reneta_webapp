---
name: run-stack
description: Start, seed, smoke-test or reset the Renata DMS local Docker stack (postgres, redis, FastAPI, Vite frontend, nginx on http://localhost:9081). Use when asked to run or start the web app, bring the stack up, reseed demo data, or check the stack is healthy.
---

# Run the Renata DMS stack locally

All commands run from `distribution_reneta_webapp/`. Docker Desktop must be running. If `docker info` fails, start it with `"$LOCALAPPDATA/Programs/DockerDesktop/Docker Desktop.exe"` and wait until `docker info` succeeds.

## Start
```bash
docker compose up -d --build
```
Container names: `swift_distro_postgres`, `swift_distro_redis`, `swift_distro_api`, `swift_distro_frontend`, `swift_distro_nginx`.

**Known startup race (OPS-04):** nginx exits with `host not found in upstream "frontend:8080"` if the frontend wasn't up yet. Fix with `docker start swift_distro_nginx`.

If the frontend exits with `set: illegal option -`, the entrypoint has CRLF line endings. `.gitattributes` should prevent this; repair with `sed -i 's/\r$//' docker-entrypoint.frontend.sh` and run `docker compose up -d frontend`.

## Seed demo data (first run or after reset)
```bash
docker exec swift_distro_api python -m db.seed_all_data   # expect "Successfully completed: 17/17"
```
Demo users, all with password `admin123`: `admin@swiftdistro.com`, `john.smith@swiftdistro.com`, `sarah.johnson@swiftdistro.com`.

## Smoke test
Wait for each check before moving on. Use `127.0.0.1`, not `localhost`, with curl in Git Bash.
```bash
curl -s -o /dev/null -w "web %{http_code}\n" http://127.0.0.1:9081/
curl -s -o /dev/null -w "login %{http_code}\n" -X POST http://127.0.0.1:9081/api/auth/login \
  -H "Content-Type: application/json" -d '{"email":"admin@swiftdistro.com","password":"admin123"}'
docker ps --filter name=swift_distro --format "{{.Names}} {{.Status}}"
```
Both must return 200 and all five containers must be Up. For a full business-flow check, use the `lifecycle-check` skill.

## Logs, DB shell, stop, reset
```bash
docker logs --tail 50 swift_distro_api
docker exec -it swift_distro_postgres psql -U swift_user -d swift_distro_hub
docker compose stop            # keeps data
docker compose start
docker compose down -v         # DESTROYS all local data; confirm with the user first
```

The backend runs with `--reload`, so edits under `backend/` apply without a restart. Frontend edits hot-reload too.
