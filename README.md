# SQUBECK website

Corporate website, solution catalog, Solution Builder, inquiry admin and two working portfolio demos ("website in a website") for SQUBECK, an independent B2B software studio.

- Stack: Python 3.12+, FastAPI, SQLAlchemy, Alembic, Jinja2, vanilla JS, D3.js. SQLite locally, PostgreSQL in Preview/Production.
- Status: runs locally and in production mode on PostgreSQL; **not deployed yet** (see DEPLOYMENT.md).

## Run locally

Windows: double-click `START_SERVER.bat`. macOS/Linux: `./start_server.sh`. Then open http://localhost:8000.

Manual:
```bash
python -m venv .venv && . .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                # optional for local; add ADMIN_EMAIL and ADMIN_PASSWORD_HASH to use /admin
python scripts/create_admin.py you@example.com          # or create an admin from the terminal (password prompted)
# Windows: RUN_TESTS.bat runs the same tests as GitHub Actions (.github/workflows/tests.yml)
python -m alembic upgrade head
python -m uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload
```
Admin password hash: `python scripts/hash_password.py`.

## What is where

| URL | What |
|---|---|
| `/` `/about` `/services` `/how-we-work` | Marketing pages |
| `/solutions` | 4 business lines, 18 suites, 10 capabilities, AI/channel layers, statuses (Building AC Monitoring is a Concept suite of its own) |
| `/portfolio` | Completed work (16 independent demos, the Client Portal case study and this website), category filter |
| `/portfolio/work-order-to-cash-reconciliation/demo` | Working demo: work order → invoice → payment matching |
| `/portfolio/human-resources-information-system/demo` | Working demo: HRIS modules, employee profile, monthly HR report and leave audit |
| `/portfolio/databridge-excel-import/demo` | Working demo: Excel/CSV import (work orders, employees, bank statements) with mapping, validation, commit, rollback |
| `/portfolio/distributor-ordering-portal/demo`, `/portfolio/training-and-events-hub/demo` | Working demos: B2B ordering with server-checked rules; sessions, tickets and check-in |
| `/portfolio/attendance-and-overtime-engine/demo` | TimeOps: punches → timecards, exceptions and payroll input under editable shift rules |
| `/portfolio/school-fee-collection/demo` | School fees: virtual-account allocation, unidentified payments, arrears and reminders |
| `/portfolio/clinic-and-pharmacy-operations/demo` | Clinic & pharmacy: claims, expiry, FEFO picking, reorder proposal |
| `/portfolio/finance-cash-and-budget-insight/demo` | FinSight: cash position, 13-week forecast scenarios, aging, budget vs actual, close |
| `/portfolio/payroll-calculation-and-approval/demo` | PayFlow: register, checks and holds, maker-checker approval, bank file and payslips |
| `/portfolio/field-service-sla-tracking/demo` | ServiceTrack: SLA clocks, dispatch, escalation, performance, business calendar |
| `/portfolio/multi-warehouse-inventory-planning/demo` | StockIQ: ABC/XYZ, safety stock, transfers before purchases, ageing, cycle counts |
| `/portfolio/sales-performance-and-pipeline/demo` | SalesPulse: revenue vs target, weighted pipeline and forecast, customers at risk |
| `/portfolio/vendor-document-intake-and-approval/demo` | DocuFlow: classify incoming files, verify, completeness, approvals, expiry |
| `/portfolio/procure-to-pay-and-general-ledger/demo` | ERP core: requisitions → PO → receipt → invoice match, journals, statements, signed close |
| `/portfolio/dashboard-report-and-workflow-builder/demo` | Studio: dashboard, report and workflow builders on the demo data |
| `/portfolio/client-portal-and-saas-operations` | Case study of the Client Portal and SaaS operations (no public demo; invited workspaces only) |
| `/portal` | Client Portal for invited workspaces (`/portal/login`) |
| `/mcp` | MCP endpoint for workspace API keys (POST, JSON-RPC) |
| `/contact`, `/solution-builder` | Inquiry forms (stored with reference numbers) |
| `/admin` | Private inquiry pipeline |
| `/admin/organizations`, `/admin/reports`, `/admin/outbox` | Organizations and branches, scheduled reports with approval, email outbox |
| `/admin/subscriptions`, `/admin/support`, `/admin/health` | Provisioning and subscriptions, support desk, health checks and tenant backups |
| `/healthz` | Liveness probe for an uptime monitor |
| `/api/v1/cron/tick` | Daily jobs (needs `CRON_SECRET`; Vercel Cron calls it) |
| `/api/docs` | OpenAPI (disabled in production unless `SHOW_API_DOCS=true`) |

## Tests

```bash
pip install -r requirements-dev.txt && python -m playwright install chromium
python -m pytest -q
python tests/browser/capture.py http://127.0.0.1:8000 --admin <admin-email> <password-file>
python tests/browser/portal_setup.py http://127.0.0.1:8000 <admin-email> <password-file>   # test workspace "northwind"
python tests/browser/flows.py http://127.0.0.1:8000 <admin-email> <password-file>
```

## Demo data

`demo_data/demo.sqlite` and `backend/content/suite_samples.json` are generated from the owner's synthetic workbooks:
`python scripts/build_demo_data.py <folder-with-*_DEMO_SQUBECK.xlsx>`, then `python scripts/build_demo_data_ext.py <same folder>`, then `python scripts/build_demo_data_phase5.py`, then `python scripts/build_demo_data_phase6.py`, then `python scripts/build_demo_data_phase7.py` (needs `requirements-dev.txt`). Rules: BUSINESS_RULES.md §3.

## Documentation

PRODUCT_REQUIREMENTS · DESIGN · DOMAIN_MODULE_MATRIX · ARCHITECTURE · BUSINESS_RULES · DEPLOYMENT · QUALITY_GATES · TASKS · DEVELOPMENT_ROADMAP · THIRD_PARTY_NOTICES · AGENTS
