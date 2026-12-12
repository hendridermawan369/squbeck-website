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

## Tenancy, email and scheduled jobs (Phase 2 and 4)

- `organizations` and `branches`. Every table that holds customer data (`import_jobs`, `mapping_templates`, `sandbox_records`, `report_runs`, `report_schedules`, `branches`) carries `organization_id` via `TenantMixin`.
- `backend/tenancy.py`: a session bound with `bind_tenant(db, org_id)` gets every ORM SELECT/UPDATE/DELETE on tenant tables filtered by `with_loader_criteria`, and every insert/update stamped and checked before flush (`TenantViolation` on a mismatch). Unbound sessions must name the organization explicitly. The public demo APIs use the `public-demo` organization through the `demo_db` dependency. Tests: `tests/test_tenancy.py`.
- `backend/mailer.py`: `email_outbox` written in the same transaction as the event; delivered after the response and by the cron tick; providers console/SMTP/Resend; at most 5 attempts with backoff. Visitors are never emailed by the site.
- `backend/jobs.py` + `/api/v1/cron/tick` (Bearer `CRON_SECRET`): scheduled ReportPilot drafts, email delivery, demo-data expiry. See DEPLOYMENT.md §7.
- ReportPilot renders PDF (ReportLab), Excel (openpyxl) and PowerPoint (python-pptx, native charts) from the same frozen snapshot.

## Phase 5 demo modules

- `backend/modules/datasets.py`: one response shape for read-only module views (tiles, two charts, columns with kinds, filters, paging); rendered by `frontend/static/js/demos/datasets.js` and the `ds_view` macro.
- `backend/modules/timeops/engine.py`: pure-function attendance engine (mapping, de-duplication, roster placement, rules, corrections); `backend/api/timeops.py` runs it per request with rules and corrections from the browser.
- `backend/api/school.py` (oldest-first allocation, candidate scoring, reminders), `backend/api/clinic.py` (FEFO, reorder), `backend/api/finsight.py` (forecast, aging, budget), `ds_manpower` in `backend/api/hris.py`.
- All read the immutable demo store; reviewer decisions live in `sessionStorage`. Moving any of them to a client means new tenant tables (`TenantMixin`) and write endpoints, not changes to the rules.

## Phase 6 demo modules

- `backend/modules/payflow/engine.py`: pure-function payroll (policy dataclass, proration, overtime, tax, checks, fingerprint). `backend/api/payflow.py` adds maker-checker approval signed with HMAC (`SECRET_KEY`) and releases the bank CSV / payslip PDF only against that signature.
- `backend/modules/servicetrack/sla.py`: business-hours clock with pauses, tier factors and escalation; `backend/api/servicetrack.py` (queue, dispatch, performance, calendar).
- `backend/api/stockiq.py` (ABC/XYZ, safety stock, transfers before purchases), `backend/api/salespulse.py` (weighted pipeline, forecast, customer status), `backend/api/docuflow.py` (name-based classification, completeness, approvals with SLA).
- Same pattern as Phase 5: immutable demo store, decisions in `sessionStorage`, no client data.

## Phase 7: builders, ERP core, SaaS platform

- `backend/modules/builder/query.py` (whitelisted sources, aggregation and report rows in Python; never SQL from users) and `workflow.py` (validate, route, simulate). `backend/api/studio.py` serves the public demo; `backend/api/portal.py` serves the same engine to signed-in workspaces and stores definitions in `saved_views`.
- `backend/modules/erp/ledger.py`: pure posting engine (three-way match, journals, trial balance, statements, subledgers, reconciliations, close checks); `backend/api/erp.py` signs the close like PayFlow's approval.
- `backend/modules/saas/core.py` (plans, lifecycle, provisioning, support targets on a business calendar, API keys) and `backup.py` (signed tenant export, restore into a new organization with key remapping). `backend/api/saas_admin.py` (admin) and `backend/api/portal.py` (clients).
- `backend/portal_auth.py`: separate signed cookie and CSRF for client users; binds the DB session to the user's organization, so the tenant guard filters every query; roles viewer < manager < owner.
- `backend/api/mcp.py`: `/mcp` JSON-RPC (Streamable HTTP, JSON responses); key lookup → organization → tenant-bound session; tools reuse the Studio engine and saved views.
- `backend/modules/narrative.py`: rules-based narratives; optional model rewrite behind `NARRATIVE_AI` with a number check.
- Monitoring: unhandled errors are written to `app_events`; `/api/v1/admin/health` checks database, outbox, cron, errors, subscriptions, support targets, tenant exports and the demo store; `/healthz` is a public liveness probe without details. The cron tick also runs the subscription lifecycle and drops events older than 30 days.

## Data model (live tables)

See `migrations/versions/` (latest: `d9a3f1c2b7e4_saas_operations_portal_mcp`). Lead statuses: New → Contacted → Discovery → Proposal → Negotiation → Won/Lost. Every status change, note and export writes an `audit_logs` row.

## Why not microservices or a SPA

One team, one deployable, low traffic, SEO-relevant marketing pages. A second service is justified only for long-running work (scheduled reports, large imports), which Vercel functions do not suit; see DEPLOYMENT.md §7.

## Extension points for Phase 3+

- New suite module: add tables in a new Alembic revision under `backend/modules/<suite>/`, routes under `/api/v1/<suite>`, flip the module status in the catalog with an `evidence` link, regenerate the matrix.
- Tenant isolation is in place (see above). New domain tables inherit `TenantMixin`; client-facing logins (not built yet) must bind their session to their organization.
- MCP server: separate package exposing only scoped tools over the same service layer, with per-tenant tokens and audit; never direct DB access.
