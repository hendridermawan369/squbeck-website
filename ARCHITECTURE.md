# ARCHITECTURE

Modular monolith: one FastAPI application serves server-rendered pages, the JSON API and static assets. On Vercel it becomes a single Python function; static files are promoted to the CDN.

```
browser ──► FastAPI (backend/main.py)
             ├─ web/pages.py ........ Jinja2 pages (frontend/templates)        GET /, /solutions/..., /portfolio/..., /admin
             ├─ api/public.py ........ catalog JSON                              /api/v1/solutions, /modules, /services, /projects, /health
             ├─ api/inquiries.py ..... contact + builder + brief preview/PDF     /api/v1/inquiries/*, /api/v1/briefs/*
             ├─ api/auth.py .......... admin session                             /api/v1/auth/login|logout|me
             ├─ api/admin.py ......... inquiry pipeline (auth + CSRF)            /api/v1/admin/*
             ├─ api/demos.py ......... read-only demo APIs                       /api/v1/demos/work-to-cash/*, /workforce/*
             └─ /static (CDN on Vercel): css, js, fonts, img, vendor/chart.js
          ┌───────────────┴────────────────┐
   PostgreSQL (prod/preview)          demo_data/demo.sqlite
   SQLite storage/ (dev only)         immutable, read-only, synthetic
   inquiries, notes, audit, admins    work orders, bank lines, employees, leave
```

## Modules

| Path | Responsibility |
|---|---|
| `backend/config.py` | Settings from environment (`APP_ENV`/`VERCEL_ENV`, `DATABASE_URL`/`POSTGRES_URL`, `SECRET_KEY`, admin, contact, limits). Refuses to start outside development without a 32+ char secret. `storage_ready` is false unless a non-SQLite DB is configured outside dev. |
| `backend/database.py` | SQLAlchemy engine (NullPool for serverless Postgres), session dependency; 503 when no DB. |
| `backend/models.py` | `admin_users`, `project_inquiries` (JSON payload + MCP + brief markdown), `inquiry_notes`, `audit_logs`, `login_attempts`. |
| `backend/schemas.py` | Pydantic models; `extra="forbid"`; controlled vocabularies for every multiple choice; MCP write → approval rule. |
| `backend/security.py`, `passwords.py` | scrypt hashing, signed session cookie with embedded CSRF token, origin check, salted IP fingerprint (trusts proxy headers only on Vercel). |
| `backend/services/brief.py` | Markdown brief and ReportLab PDF. Stateless. |
| `backend/content/catalog.py` | Single source of truth for lines, suites, modules, capabilities, layers, services, projects and statuses. `suite_samples.json` holds sanitized entity previews. |
| `scripts/build_demo_data.py` | Offline: workbooks → `demo.sqlite` + `suite_samples.json` (not run on the server). |
| `scripts/gen_domain_matrix.py` | Catalog → `DOMAIN_MODULE_MATRIX.md`. |
| `scripts/vercel_build.py` | Vercel build step: checks secret, runs Alembic for the environment's DB. |
| `frontend/static/js/site.js` | `window.SQB` helpers, nav, catalog filter. `interactions.js`: toast/undo, liquid tabs, accordion, command palette, slide to confirm, bell. `charts.js`: D3 charts. `app.js`: demo app shell. Page scripts: `contact.js`, `builder.js`, `suite.js`, `admin/admin.js`, `demos/*.js`. No inline scripts (CSP). |
| `backend/modules/reportpilot/` + `api/reportpilot.py` | Phase 4 snapshots (`compute.py`), PDF/Excel rendering (`render.py`), session-scoped API (`report_runs`). |
| `backend/modules/databridge/` + `api/databridge.py` | Phase 3 import engine and session-scoped API (`import_jobs`, `mapping_templates`, `sandbox_records`). |

## Request handling rules

- Every admin data call is authorised server-side (`current_admin`), regardless of the page shell. Mutations also need `X-CSRF-Token` matching the signed session.
- Public POSTs: origin check, honeypot, schema validation, DB-backed rate limit (5/hour per network by default).
- Demo APIs are read-only and open a fresh `mode=ro&immutable=1` SQLite connection; reviewer actions are kept in the browser's `sessionStorage` and never reach the server.
- Errors: JSON `{detail, errors:[{field,message}]}` for API; HTML 404/500 pages for browsers. Unhandled exceptions are logged, never echoed.

## Data model (live tables)

See `migrations/versions/*_initial_schema.py`. Lead statuses: New → Contacted → Discovery → Proposal → Negotiation → Won/Lost. Every status change, note and export writes an `audit_logs` row.

## Why not microservices or a SPA

One team, one deployable, low traffic, SEO-relevant marketing pages. A second service is justified only for long-running work (scheduled reports, large imports), which Vercel functions do not suit; see DEPLOYMENT.md §7.

## Extension points for Phase 3+

- New suite module: add tables in a new Alembic revision under `backend/modules/<suite>/`, routes under `/api/v1/<suite>`, flip the module status in the catalog with an `evidence` link, regenerate the matrix.
- Tenant isolation: add `organization_id` to domain tables and enforce in a query helper before the first real client pilot.
- MCP server: separate package exposing only scoped tools over the same service layer, with per-tenant tokens and audit; never direct DB access.
