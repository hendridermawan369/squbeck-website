# TASKS

Updated 9 Dec 2026, second pass: theme v2 from owner references + Phase 3 DataBridge v1.

## Done
- [x] Phase 0 docs: PRODUCT_REQUIREMENTS, DESIGN, DOMAIN_MODULE_MATRIX (generated), ARCHITECTURE, BUSINESS_RULES, DEPLOYMENT, QUALITY_GATES, roadmap, notices
- [x] Curated synthetic demo store from the 17 workbooks with documented realism rules
- [x] Public pages (13 page types, 50+ URLs), mega menus, mobile menu, 404/500
- [x] Solutions catalog: 4 lines, 17 suites (147 modules, 12 in a functional demo), 10 capabilities, 7 layers, per-module status, filters
- [x] Portfolio with category filter, honest empty states, real screenshots, demo click-through
- [x] Demo 1: work order to cash (5 views, server-side matching, session decisions, CSV export, reset)
- [x] Demo 2: workforce on a reporting date (history-correct headcount, movement, directory, leave risk)
- [x] Contact form and 8-step Solution Builder with cross-suite modules, MCP scope, .md/.pdf download, draft, submit
- [x] Admin: login, search, filter, detail, notes, status history, CSV export
- [x] Security controls (CSP, CSRF, rate limits, scrypt, signed sessions, origin check, audit log)
- [x] Alembic migrations; SQLite dev; PostgreSQL production path tested locally
- [x] Vercel config and build script; START_SERVER.bat / start_server.sh
- [x] 29 pytest tests, 7 browser flows, screenshots at 390/768/1024/1440

## Done in pass 2
- [x] Theme v2: logo palette, Openbrief-style photo hero, serif accent, pill CTAs, floating nav, showcase, CTA photo panel
- [x] App shell for all demos (sidebar groups, top bar, bell, lime KPI tiles, receipt cards)
- [x] D3.js chart library replacing Chart.js (value labels, hover band, combo bar+line, horizontal bars, area)
- [x] Micro-interactions: command palette, liquid tabs, accordion, toast stack with undo countdown, slide to confirm, bell ring, tilt cards
- [x] Phase 3: DataBridge v1 (upload, header detection, mapping + templates, validation, commit, history, rollback) as a third portfolio demo; capability status → Functional Demo
- [x] Alembic revision `databridge imports`; tested incrementally on PostgreSQL 16
- [x] 34 pytest tests, 9 browser flows (dev + production mode on PostgreSQL)

## Done in pass 3
- [x] Typography without monospace, rounded controls, removed Ctrl K label
- [x] Motion: hero/page entrance, scroll reveal, header, menus, accordion, app views, tiles, tables
- [x] Assets: 4 landscape renders, page-head visuals, 37 icons, flow chips, 13 gallery screenshots with lightbox
- [x] Phase 3: invoice-draft export (accounting-import CSV)
- [x] Phase 4: ReportPilot v1 in both demos (snapshot, versions, approval, PDF/Excel)
- [x] 38 pytest tests; 10 browser flows on dev and PostgreSQL; capture clean on 21 pages × 4 widths

## Done in pass 4
- [x] "Workforce" renamed to Human Resources Information System (slug `human-resources-information-system`)
- [x] HRIS modules grouped like established HRIS products; 11 module views + employee profile; data for every module
- [x] Leave audit report (landscape, finding codes) as a second report format
- [x] New portfolio projects: distributor ordering (E-Commerce), training & events (Events), company website
- [x] 58 pytest tests; 13 browser flows on dev and PostgreSQL; capture clean on 26 pages × 4 widths

## Done in pass 5 (Phase 2 and Phase 4 remainder)
- [x] Organizations, branches, `organization_id` on client-data tables, tenant guard (`backend/tenancy.py`) with tests
- [x] Email outbox with console/SMTP/Resend, retries, admin view, test email; internal notification on new inquiries
- [x] ReportPilot schedules per organization, protected cron tick (Vercel Cron), drafts emailed with attachments, approval in admin
- [x] PowerPoint output with native charts for monthly and audit reports
- [x] DataBridge bank-statement target feeding work-to-cash receipt matching
- [x] 73 pytest tests; 15 browser flows on dev and PostgreSQL

## Done in pass 8 (Phase 7, owner request 12 Dec 2026)
- [x] ERP demo: procure-to-pay with three-way match, receivables, automatic journals, statements, reconciliations and signed close (`scripts/build_demo_data_phase7.py`)
- [x] Studio demo: dashboard, report and workflow builders; same engine in the Client Portal
- [x] Platform: provisioning, subscriptions and lifecycle cron, Client Portal with roles, support desk, tenant export/restore, health page and `/healthz`
- [x] Narratives (rules; optional checked AI rewrite, off) and the MCP endpoint with owner-issued keys
- [x] Migration `d9a3f1c2b7e4` (subscriptions, client users, tickets, saved views, API keys, backups, app events)

## Still open after pass 8 (needs the owner or a buyer)
- [ ] Deploy (GitHub + Vercel + managed Postgres), set `CRON_SECRET` and an email provider, enable the provider's backups and alerts
- [ ] Test the MCP endpoint with a real AI host and the AI narrative rewrite with a real API key
- [ ] Written support process (hours, escalation contacts) before the first paid workspace
- [ ] Validate any Phase 5–7 module with a paying buyer before calling it more than a demo

## Done in pass 11 (issue #19, owner review 21 Dec 2026)
- [x] Building AC Monitoring as its own Concept suite; Engineering Support & Services links only to it; Field Service & Billing keeps the working modules and demos with a note that they do not monitor AC units
- [x] AC-specific call to action with the line kept as contact topic; AC page title and description name the Concept
- [x] Portfolio first screen: compact heading, three cards per row, count explanation unchanged
- [x] HRIS case study and demo state what can be tried and what is kept
- [x] One floor of example cassette AC readings in a working prototype with an engineer review queue, unit charts and inspection notes.
- [x] Keep the selected unit's readings and inspection form in view when another unit responds late.
- [ ] Survey the site for accessible controller and meter points before connecting the prototype to a building.

## Done in pass 10 (distinct flagship demos, owner request 13 Dec 2026)
- [x] Shared app shell with three navigation shapes (sidebar, tabs, storefront); per-demo layouts in `apps.css`
- [x] HRIS HR desk, Clinic front desk + pharmacy shelf, Distributor storefront, Work order to cash review queue
- [x] Four flagships on Home, Portfolio and in the menu; honest card fields (problem, role, try, status)
- [x] Conversation CTAs to /contact with project context; Solution Builder as "Build a detailed brief"
- [x] Paid pilot scope, deliverables and cost factors (no prices); CHANGELOG.md and tagged releases
- [ ] Owner: add a Preview `SECRET_KEY` and a separate Preview database in Vercel (preview currently shares production's DATABASE_URL)

## Done in pass 9 (mobile layout and link previews, owner request 13 Dec 2026)
- [x] One mobile spacing scale (48 px between sections), section numbers hidden on phones
- [x] Chip groups (home demo picker, portfolio categories) scroll in one line on phones instead of wrapping
- [x] Home: 6 featured projects plus "See all", swipe rows for business lines, automation and process; suites list replaced by one link on phones
- [x] Portfolio on phones: compact list with the screenshot on the left; no underlined titles
- [x] Demo tables become labelled cards at 640 px and below (labels from the table header, set in `interactions.js`)
- [x] Link previews: 1200×630 images per page and per project (`scripts/make_og_images.py`), `og:url`, `og:site_name`, `twitter:card`
- [x] Optional WhatsApp button and contact link from `WHATSAPP_NUMBER` (hidden until the owner sets a number)
- [ ] Owner: set `WHATSAPP_NUMBER` in Vercel if a WhatsApp button is wanted

## Done in pass 7 (Phase 6 as demos, owner request 12 Dec 2026)
- [x] Synthetic data for payroll, sales, inventory, vendor documents and field service (`scripts/build_demo_data_phase6.py`)
- [x] PayFlow engine with maker-checker release, ServiceTrack SLA calendar, StockIQ planning, SalesPulse pipeline, DocuFlow intake
- [x] Catalog: 5 new projects; 11 more modules at Functional Demo with evidence links; all 10 capabilities at Functional Demo
- [x] 120 pytest tests; 23 browser flows on dev SQLite and production mode on PostgreSQL; capture clean (0 errors, 0 px overflow)

## Done in pass 6 (Phase 5 as demos, owner request 12 Dec 2026)
- [x] Synthetic data for school fees, clinic & pharmacy, finance, raw time punches and the manpower plan (`scripts/build_demo_data_phase5.py`)
- [x] Shared module view (`backend/modules/datasets.py` + `frontend/static/js/demos/datasets.js`)
- [x] TimeOps engine demo, school fee collection, clinic & pharmacy operations, FinSight, HRIS manpower plan
- [x] Catalog: 4 new projects, 2 new portfolio categories (Education, Healthcare), 13 more modules and 2 business lines at Functional Demo with evidence links; TimeOps and FinSight capabilities at Functional Demo
- [x] 98 pytest tests; 19 browser flows on dev SQLite and production mode on PostgreSQL; capture clean

## Blocked (needs the owner)
- [ ] Show the Phase 5 demos to one school, one clinic and one finance manager before calling any of them a product (spec §28 gate)
- [ ] Connect GitHub to Claude or push the repo yourself (DEPLOYMENT §1)
- [ ] Create Vercel Pro project and Neon databases, set env vars (DEPLOYMENT §2–4)
- [ ] Run release checklist on Preview and Production URLs (DEPLOYMENT §5)
- [ ] Confirm founder text, privacy retention period (24 months) and whether to publish a contact email

## Next (Phase 2 completion → Phase 3)
- [ ] Choose the email provider (Resend or SMTP), verify the sending domain, set the env vars (DEPLOYMENT §4)
- [ ] Manual screen-reader pass (NVDA + VoiceOver) and Lighthouse run on the Preview URL
- [ ] Review the eight blocked design references; update DESIGN.md
- [ ] Client-user logins and roles bound to their organization (before a client uses the system directly)
- [ ] Replace the rendered landscapes with licensed photographs if wanted (same file names)
- [ ] DataBridge v2: transformation rules, scheduled sync, SQL/API sources, per-organization targets
- [ ] Engineering pilot slice on real (anonymised) samples: work order → evidence → billable queue → invoice export file
- [ ] Buyer interviews (up to five) per spec §28 Phase 0; record findings in PRODUCT.md
