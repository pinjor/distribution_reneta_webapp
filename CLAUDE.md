# Renata DMS — web app + backend

Distribution Management System for **Renata** (pharmaceuticals, Bangladesh). Depot staff use this web app. Delivery staff use the separate Flutter app in `../logicollect-pro-reneta-mobileapp`, which talks to the same backend.

Business overview, scope and rules: `docs/PRD.md`, `docs/SRS.md`. Release phases and progress: `docs/RELEASE_PLAN.md`. Known issues: `docs/AUDIT_REPORT.md`.

## Standing rules (owner-approved; do not break)
1. **Never change the UI colour theme** (`src/styles/navy-teal-theme.css`, `src/lib/brandTheme.ts`, `src/lib/navyTealTheme.ts`, tailwind colours).
2. **Strictly follow the existing design and code patterns.** New screens copy the closest existing screen. The work is making things functional, not redesigning them.
3. **Final end-to-end testing runs only after the user approves it.** The user does the manual testing personally.
4. Money and quantities use `Decimal` in the backend. Never use float maths on money.
5. Every stock change goes through `app/services/stock_movement_service.py`. Never write `available_quantity`/`reserved_quantity` directly.
6. The acting user (approver, receiver, collector) always comes from the JWT (`Depends(require_auth)`), never from the request body or query.
7. Order status changes go through `app/services/status_service.py` (see `docs/STATUS_MODEL.md`). The DB stores codes; API responses keep the display label and add `*_code`.
8. Prices and totals come from `app/services/pricing_service.py`; money received comes through `app/services/collection_service.py`; document numbers come from `app/services/numbering_service.py`.
9. Schema changes are Alembic migrations in `backend/alembic/versions` (repeatable: check before acting, helpers in `alembic/alembic_helpers.py`). The container runs `alembic upgrade head` on start. Never add `create_all` or startup `ALTER`s.

## Architecture
| Layer | Tech | Where |
|---|---|---|
| Frontend | React 18 + TS + Vite + shadcn/ui + Tailwind + react-query v5 | `src/` |
| Backend | FastAPI + SQLAlchemy 2 + Pydantic 2 | `backend/` (`main.py`, `app/`) |
| DB / cache | PostgreSQL 16 / Redis 7 | docker-compose |
| Proxy | nginx: `/` → frontend, `/api` → backend | `nginx/conf.d/default.conf` |

Backend layering is `app/routers/*` (HTTP) → `app/services/*` (business logic) → `app/models.py` + `app/models_platform.py` (ORM). Pydantic schemas live in `app/schemas.py`. Auth and RBAC live in `app/core/deps.py` (`require_auth`, `require_permission`) and `app/core/permissions.py` (role → permission codes). Depot filtering lives in `app/core/depot_scope.py`.

The frontend API client is `src/lib/api.ts` (`apiEndpoints.*`, same-origin `/api`). Auth state is in `src/contexts/AuthContext.tsx`. The menu is defined in `src/lib/menuNavigation.ts`, and routes in `src/App.tsx`.

## Frontend patterns to copy
The approved design is the manager's **card style** (branch `new-version`). Every screen uses it; the older `ThemeScope`/`OrderPageShell` style is being converted (see `docs/RELEASE_PLAN.md`, Phase D) and must not be used for new work.
- **Page shell:** `<div className="space-y-6 p-6">` with `PageHeader` (`components/layout/PageHeader.tsx`: icon, title, subtitle, actions) or the card header block (navy icon tile + `text-[#0C4CA1]` title + `text-[#2C4A73]` subtitle).
- **Panels:** `Card` with `className="card-elevated overflow-hidden border border-[#D5E1F2] bg-white shadow-[0_16px_40px_-28px_rgba(12,76,161,0.45)]"`, `CardHeader`/`CardContent`.
- **Tables:** shadcn `Table` (striped rows `bg-white` / `bg-gray-50`); master-data lists use `MasterDataTable` (`components/master-data/MasterDataTable.tsx`).
- **Buttons:** primary `className="bg-[#0C4CA1] text-white hover:bg-[#08357A]"`; secondary `variant="outline"` with `border-[#0C4CA1] bg-white text-[#0C4CA1] hover:bg-[#E7EEF8]`. Field class: `border-[#D5E1F2] bg-white text-[#0B1B33] placeholder:text-[#8AA0BE] focus-visible:ring-[#0C4CA1]/30`.
- **Form helpers:** `SearchableCombobox` for long pick lists; local-date helpers in `lib/dates.ts`.
- **Toasts:** `useToast` from `@/hooks/use-toast`, with `variant: "destructive"` for errors. Do not use sonner.
- **Data:** `useQuery({ queryKey, queryFn: async () => asList(await apiEndpoints.x.getAll()) })`. Mutations use `useMutation` with `onSuccess` (toast, then `invalidateQueries`) and `onError`, and drive busy state from `isPending` (not `isLoading`, which does not exist in v5).
- **Reference pages (card style):** list = `pages/settings/Customers.tsx`; work list with row actions = `pages/AdjustmentRequest.tsx`; form = `pages/NewAdjustment.tsx` and `pages/receive/ReceiveFormPage.tsx`; detail = `pages/delivery/SampleGiftDeliveryDetail.tsx`.
- **Dates:** business dates are local Asia/Dhaka. Never use `toISOString().split("T")[0]` for a date-only value; use the local-date helper.

## Run locally
Docker Desktop is required. Run from this folder:
```bash
# docker-compose.yml is the staging stack (containers reneta-*). It needs a .env (POSTGRES_*, DATABASE_URL, SECRET_KEY, CORS_ORIGINS, VITE_API_*).
docker compose --env-file .env up -d --build          # web: 127.0.0.1:8011, API: 127.0.0.1:8012 (the API runs alembic upgrade head first)
docker exec reneta-backend python -m db.seed_all_data  # demo data + users (local only, first time)
```
Demo logins (seeded, local only) use password `admin123`: `admin@swiftdistro.com`, `john.smith@swiftdistro.com` (manager), `sarah.johnson@swiftdistro.com` (user). Ports are set in `.env` (defaults: Postgres 3319, API 8012, web 8011).

Python is not installed on the Windows host. Run backend tooling in containers:
```bash
# Backend tests (in-memory SQLite). Reuses the built backend image, which already has the dependencies.
MSYS_NO_PATHCONV=1 docker run --rm -v "C:/project/distribution_reneta/distribution_reneta_webapp/backend:/src:ro" \
  distribution_reneta_webapp-backend sh -c "cp -r /src /t && cd /t && python -m pytest -q -p no:cacheprovider"
# After a requirements.txt change, rebuild the image first: docker compose build backend
```
Frontend checks:
```bash
npx tsc -p tsconfig.app.json --noEmit   # must be 0 errors
npx vitest run
npm run build
```
The lifecycle smoke check is the `.claude/skills/lifecycle-check` skill, which drives one order through the full flow against the local stack. `GET /api/stock/maintenance/consistency-check` compares batch balances, depot totals, the stock ledger and open reservations.

## Production
`docker-compose.yml` is the staging stack. Production is `docker-compose.prod.yml` with secrets in an untracked `.env.prod` (template `.env.prod.example`): nginx serves the static build with TLS (`nginx/Dockerfile.prod`, `nginx/prod/`), the API runs uvicorn workers with `ENVIRONMENT=production`, and the `backup` service runs `scripts/backup/`. Setup: `docs/DEPLOYMENT.md`; operations (update, rollback, backups, restore, users, secrets): `docs/RUNBOOK.md`. Never run `db/seed_*` on production; the first admin comes from `python -m db.create_admin`.

## Git
`new-version` is the manager's branch and deploys staging (`.github/workflows/deploy.yml`). Work on branch `develop` (built on `new-version`, see `docs/V2_PORT_PLAN.md`; it was called `arif-v2` until 2026-12-10). `archive/v1` (formerly `arif`) is the older reference copy. **Never push to `main` or `new-version`.** Deploy from `develop` by hand: Actions → **Deploy develop (manual)**. Line endings: `.gitattributes` forces LF for `*.sh`, Dockerfiles and nginx conf (CRLF breaks the containers).
