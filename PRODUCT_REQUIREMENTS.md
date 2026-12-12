# PRODUCT_REQUIREMENTS

Scope of this document: Phase 0, Phase 1 and the minimum Phase 2 foundation of the SQUBECK website ("website in a website").
Source: master specification V2.0 (`SQUBECK Website - Text.txt`) and the implementation prompt (`SQUBECK_Website.md`), both supplied 9 Dec 2026.
Status column values: **Done** (implemented and tested), **Partial**, **Not started**, **Blocked** (needs access or a decision from the owner).

## 1. Users and buyers

| User | What they need from the site | Primary path |
|---|---|---|
| Operations or finance owner at an SME (buyer) | See whether SQUBECK understands their handoff problem and what a first step costs in effort | Home → Business line → Demo → Contact / Builder |
| HR / human capital lead | Evidence that headcount history and leave are handled correctly | Solutions → HRIS → Workforce demo |
| Technical evaluator (IT, CTO) | Status honesty, stack, security, MCP/AI boundaries | Solutions statuses → Case study → Privacy/Terms |
| Procurement / proposal requester | A structured brief with modules, data sources, MCP scope | Solution Builder (Request a proposal) |
| SQUBECK administrator | Triage inquiries, add notes, move leads through the pipeline | /admin |

## 2. Problems the site must address (from the spec)

Fragmented spreadsheets; repetitive monthly reporting; inconsistent data; manual validation; disconnected workflows; completed work not ready to invoice; payments that cannot be reconciled quickly. The first commercial hypothesis is an engineering service company that already has accounting software (spec §06).

## 3. Main flows

1. **Evaluate** — Home → Solutions (4 lines, 17 suites, 10 capabilities, filter/search) → suite detail (modules with individual status, flows, controls, AI/channels, synthetic data preview).
2. **See proof** — Portfolio (category filter, honest empty state) → click screenshot → `/portfolio/{slug}/demo` inside the SQUBECK shell (back, case study, reset, consult CTA) → case study.
3. **Contact** — `/contact`, validated, stored, reference number, downloadable copy.
4. **Build a brief / request a proposal** — 8-step builder, cross-suite module picker, MCP options, review, download (.md/.pdf), save draft, submit → stored with reference.
5. **Administer** — sign in → search/filter → detail with brief and MCP scope → note → status → CSV export.

## 4. Functional requirements

| ID | Requirement | Priority | Status | Acceptance test (how it is verified) |
|---|---|---|---|---|
| F1 | Public pages: Home, About, Services, Solutions, line/suite/capability details, Portfolio, project detail, How We Work, Contact, Solution Builder, Privacy, Terms, 404/500 | P0 | Done | `tests/test_pages.py::test_every_internal_link_resolves` crawls >45 pages with zero broken links |
| F2 | Navigation separates Solutions (grouped submenu) / Services / Portfolio (category submenu); keyboard-operable, Esc closes; mobile accordion menu | P0 | Done | `tests/browser/flows.py` keyboard-navigation, mobile-menu |
| F3 | Catalog of 4 business lines, 17 suites in 5 groups, 10 capabilities in 3 groups, each with status; search and group/status filters | P0 | Done | `test_counts_and_honest_statuses`; manual check on `/solutions` |
| F4 | Each suite page lists its menu/modules with per-module status; Functional Demo only when a running demo route exists | P0 | Done | `test_counts_and_honest_statuses` asserts evidence route returns 200 |
| F5 | Portfolio lists only completed work (Client Work with permission, or Independent Demo); category filter; honest empty state; card image is a real screenshot | P0 | Done | `test_portfolio_only_lists_projects_with_real_demos_and_images`; images from `tests/browser/capture.py` |
| F6 | Clicking a card image with a working demo opens `/portfolio/{slug}/demo` in the SQUBECK shell with Back, Case study, Reset, CTA; no Live Demo link without a demo | P0 | Done | flows: portfolio-to-demo-and-matching; 404 for demo of unknown slug |
| F7 | Work-to-cash demo: KPIs, charts with data tables, ready-to-bill queue, unidentified receipt matching (server rules), exceptions with decisions, trace dialog, CSV export, reset | P0 | Done | `tests/test_demos.py` (consistency, ordering, matching ≥80% top-1 vs ground truth: measured 96%) |
| F8 | Workforce demo: headcount on any reporting date, hires/exits/turnover, movement chart, directory with paging, leave balances and carry-forward risk | P0 | Done | `test_headcount_on_a_date_uses_history`, `test_workforce_endpoints` |
| F9 | Contact form: validation, honeypot, consent, stored with unique reference, confirmation, downloadable copy | P0 | Done | `tests/test_inquiries.py`; flows: contact-submit |
| F10 | Solution Builder: 8 steps, cross-suite module selection, per-step validation, review, .md and PDF download, draft in browser, submit → reference | P0 | Done | flows: solution-builder-cross-area-mcp; `test_builder_*`, `test_preview_and_pdf_store_nothing` |
| F11 | MCP options on proposal/brief: none / MCP-ready / client-hosted / SQUBECK-managed; AI hosts, data & tools, read/draft/write, human approval (required for write), hosting, support; stored in brief; admin sees it without implying a live server | P0 | Done | `test_mcp_write_requires_human_approval`, admin-review flow |
| F12 | Admin: login, search, filter by status/type, detail, notes, status change with history, CSV export, logout | P0 | Done | `tests/test_admin_security.py`, admin-review flow |
| F13 | Workflow / Automation / AI Agent / Agentic AI / mobile / WhatsApp / MCP shown with real status | P0 | Done | `/solutions` §04; `test_counts_and_honest_statuses` asserts AI/WhatsApp/MCP = Concept |
| F14 | Pilot and commercial model explained (paid pilot → implementation → optional subscription); ERP vs SaaS distinguished; no prices | P1 | Done | `/services`, `/how-we-work` |
| F15 | Client Portal | P2 | Done (platform, no client yet) | Phase 7; see F49 |
| F16 | DataBridge user-facing import (upload, mapping, validation, rollback) | P1 | Not started | Phase 3 |
| F17 | ReportPilot scheduled PDF/PPTX/XLSX reports with approval and snapshots | P1 | Not started | Phase 4 |
| F18 | Email notification to SQUBECK on new inquiry | P1 | Not started | Needs a mail provider and owner decision; admin must check `/admin` for now |
| F20 | Theme v2 from owner references: photo hero, app-shell dashboards, D3 charts, micro-interactions | P0 | Done | DESIGN.md §10; `capture.py` 0 console/CSP errors at 4 widths |
| F21 | DataBridge v1 (Phase 3): upload .csv/.xlsx, header detection + override, suggested and editable mapping, mapping templates in DB, type conversion, validation report with quality score, one-transaction commit, history, rollback | P0 | Done | `tests/test_databridge.py` (5 tests); flow databridge-import-commit-rollback (dev + PostgreSQL) |
| F22 | Command palette over pages, suites, modules and demos | P1 | Done | flow command-palette |
| F23 | Phase 3 pilot slice: export invoice drafts (labour + parts lines) as an accounting-import CSV, only for work that is ready to bill | P0 | Done | `test_invoice_export_only_ready_to_bill`; flow reportpilot-and-invoice-export |
| F24 | Phase 4 ReportPilot v1: monthly snapshot (work-to-cash, workforce), template summary, versioning, slide-to-approve, PDF (DRAFT watermark until approved) and Excel from the frozen snapshot | P0 | Done | `tests/test_reportpilot.py` (4 tests); flow reportpilot-and-invoice-export (dev + PostgreSQL) |
| F25 | Theme v3 polish: no monospace, rounded controls, motion, page visuals, icons, screenshot galleries | P0 | Done | DESIGN.md §11; capture.py clean |
| F26 | ReportPilot scheduling per organization, email distribution of drafts, PowerPoint output | P1 | Done (local) | `tests/test_operations.py`; flow admin-organizations-schedules-outbox. Real sending needs an email provider and `CRON_SECRET` on the deployment |
| F30 | Organizations, branches and tenant isolation on every client-data table | P0 | Done | `tests/test_tenancy.py` (select/get/update/delete scoped, cross-tenant writes refused) |
| F31 | Email outbox with SMTP/Resend providers, retries, admin view; internal notification on new inquiries | P0 | Done (local, console provider) | `tests/test_operations.py`; flow admin-organizations-schedules-outbox |
| F32 | Protected cron tick: scheduled reports, email retries, demo-data expiry | P1 | Done (local) | `test_cron_requires_secret`, `test_schedule_runs_once_per_period_and_mails_drafts`, `test_purge_only_touches_old_demo_rows` |
| F33 | Bank statement import (DataBridge target) feeding receipt matching | P1 | Done | `test_bank_statement_import_feeds_receipt_matching`; flow bank-import-to-receipt-matching |
| F34 | DataBridge scheduled sync, SQL/API sources, transformation rules | P2 | Not started | Waits for a pilot with a real source system |
| F35 | TimeOps: consolidate punches from different terminals, editable shift rules (grace, duplicates, overtime minimum/rounding/approval, break), night shifts, exceptions with corrections, payroll input file | P1 | Done (demo) | `tests/test_phase5.py` (engine unit tests + API); flow timeops-rules-corrections-export |
| F36 | School fee collection: invoices with discounts, virtual-account payments allocated oldest-first, unidentified payments, arrears stages, bilingual reminder drafts, student statement | P1 | Done (demo) | `test_school_allocation_is_oldest_first_and_conserves_money`, `test_unidentified_assignment_moves_money`, `test_arrears_stages_and_reminder_drafts`; flow school-assign-payment-and-reminder |
| F37 | Clinic & pharmacy: appointments, insurer claims with rejection reasons, lot expiry, FEFO pick list, reorder proposal; administrative data only | P1 | Done (demo) | `test_fefo_*`, `test_reorder_*`, `test_clinic_views_hold_no_clinical_or_identity_fields`; flow pharmacy-fefo-and-reorder |
| F38 | FinSight: cash position, 13-week forecast with scenarios, AR/AP aging, budget vs actual, close checklist | P1 | Done (demo) | `test_forecast_reconciles_and_reacts_to_scenarios`, `test_budget_flags_overspend_over_five_percent`; flow finsight-forecast-scenario |
| F39 | Workforce360 manpower plan: approved vs actual headcount, open requisitions, gap, payroll budget | P2 | Done (demo) | `test_manpower_plan` |
| F40 | PayFlow: monthly register from master data + TimeOps cards (proration, overtime, deductions, tax), blocking checks with holds, maker-checker approval bound to the register, bank file and payslips only after approval | P1 | Done (demo) | `test_proration_overtime_tax_and_net`, `test_checks_block_and_hold`, `test_maker_checker_signature_and_release`; flow payflow-hold-maker-checker-release |
| F41 | ServiceTrack: ticket queue with business-hours SLA clocks, pauses, escalation levels, dispatch by skill/region/load, performance and editable calendar | P1 | Done (demo) | `test_business_hours_and_pauses`, `test_escalation_levels`, `test_servicetrack_api_dispatch_and_calendar`; flow servicetrack-dispatch-and-calendar |
| F42 | StockIQ: three DCs, ABC/XYZ classes, safety stock and reorder points from demand, transfers before purchases, ageing, cycle-count accuracy | P1 | Done (demo) | `test_stock_plan_rules`, `test_transfers_only_from_excess`, `test_stock_views`; flow stockiq-plan-and-salespulse-forecast |
| F43 | SalesPulse: revenue vs target by rep/product/customer, weighted pipeline with editable stage probabilities, Q4 forecast, stale opportunities, lost reasons, customers at risk | P2 | Done (demo) | `test_pipeline_probabilities`, `test_sales_views`, `test_customer_status_rules` |
| F45 | ERP core: requisitions with an approval matrix → PO → goods receipt → supplier invoice with three-way match and price tolerance; payment proposal with required approvers; receivables; automatic journals at standard cost; trial balance, P&L, balance sheet; control accounts reconciled to subledgers; signed period close | P1 | Done (demo) | `test_ledger_balances_and_reconciles_by_default`, `test_three_way_match_rules_and_tolerance`, `test_decisions_post_or_drop_and_only_price_holds_can_be_approved`, `test_close_requires_matching_fingerprint_and_passing_checks`; flow erp-match-decisions-and-close |
| F46 | Dashboard and report builder over whitelisted sources (no SQL from users), Excel/CSV export, definitions exportable as JSON | P1 | Done (demo + portal) | `test_query_engine_whitelists_and_aggregates`, `test_report_subtotals_and_exports`; flow studio-widget-report-workflow-to-erp |
| F47 | Workflow builder: steps with conditions, response times, escalation; validation; simulation on sample records with uncovered-record warning; requisition route reused by the ERP demo | P1 | Done (demo + portal) | `test_workflow_validation_and_simulation`, `test_requisitions_follow_the_approval_matrix_and_custom_workflow` |
| F48 | Tenant provisioning and subscription lifecycle (trial, activate, renew, past due, suspend read-only, reinstate, cancel), reminders by cron, plans without prices | P1 | Done (platform, not used by a client) | `test_provision_invite_login_and_roles`, `test_subscription_lifecycle_actions_and_cron`, `test_suspended_workspace_is_read_only_but_support_stays_open`, `test_cancelled_workspace_cannot_sign_in`; flow saas-provision-support-backup |
| F49 | Client Portal: invitation, sign-in per workspace, owner/manager/viewer roles, seat limits, saved dashboards/reports/workflows, approved monthly reports, support tickets; tenant isolation | P1 | Done (platform, not used by a client) | `test_viewer_cannot_edit_and_csrf_is_required`, `test_tenant_isolation_between_workspaces`; flow portal-roles-and-mcp-key |
| F50 | Support desk: business-hour first-response targets per plan, internal notes, email on reply, breach state; health page; tenant export (signed) and restore into a new inactive workspace | P1 | Done (platform) | `test_support_sla_business_hours_and_staff_reply`, `test_export_and_restore_into_a_new_inactive_workspace`, `test_health_monitoring_and_probe` |
| F51 | Management narratives: rules-based from figures; optional AI rewrite accepted only if every number is in the figures (off by default) | P2 | Done (rules); AI rewrite NOT TESTED against a live model | `test_narrative_ai_rewrite_is_checked_for_numbers`, `test_dashboard_narrative_uses_only_widget_figures` |
| F52 | MCP endpoint (/mcp, Streamable HTTP, JSON-RPC): owner-issued keys with scopes, read tools, resources, one prompt, draft-only ticket tool, audit log, rate limit, origin check | P2 | Done (protocol-level tests); NOT TESTED with a client's AI host | `test_mcp_endpoint_keys_tools_and_isolation`, `test_pilot_plan_has_no_mcp` |
| F44 | DocuFlow: classify incoming vendor files by name, reviewer verification, completeness per vendor, approvals with SLA, licence/permit expiry | P2 | Done (demo) | `test_classifier_accuracy_and_ties`, `test_verification_completeness_and_approval_rules`; flow docuflow-verify-and-approve |
| F27 | HRIS demo (renamed from "Workforce"): Core HR, Time Management, Payroll, Claims & Loans, Talent, Recruitment and Reports modules; employee profile with 5-year leave history | P0 | Done | `tests/test_showcase.py`; flow hris-modules-profile-and-leave-audit |
| F28 | Second report format: annual leave audit register (landscape PDF, findings workbook, codes E1–E4) next to the portrait monthly report | P0 | Done | `test_leave_audit_report`; flow hris-modules-profile-and-leave-audit |
| F29 | Portfolio categories filled with real work: Distributor ordering portal (E-Commerce), Training & events hub (Events), SQUBECK company website (Company Website) | P0 | Done | `test_portfolio_only_lists_projects_with_real_demos_and_images`; flows distributor-order-rules, events-register-and-check-in |
| F19 | Production URL on Vercel with managed PostgreSQL | P0 | Blocked | Needs GitHub connection, Vercel account and database (see DEPLOYMENT.md) |

## 5. Non-functional requirements

| ID | Requirement | Priority | Status | Verification |
|---|---|---|---|---|
| N1 | Security: server-side authorisation, scrypt hashing, signed HttpOnly SameSite=Strict session, CSRF token on admin mutations, origin check on public POSTs, DB-backed rate limits (inquiries, login), strict CSP (no inline script), HSTS outside dev, CSV formula-injection guard, no raw IPs stored | P0 | Done | `tests/test_admin_security.py`, `test_cross_origin_post_rejected`, `test_rate_limit_per_network` |
| N2 | Privacy: demo data synthetic; identifiers, birth dates, bank, medical and family fields excluded from public previews and demos | P0 | Done | `build_demo_data.py` SENSITIVE filter; `test_workforce_endpoints` |
| N3 | Accessibility: WCAG 2.2 AA target — semantic landmarks, one h1, labelled controls, visible focus, keyboard tabs (arrow keys), dialogs, chart data tables, reduced motion, contrast ≥4.5:1 for text | P0 | Partial | Structural checks in `capture.py` pass at 4 widths; manual screen-reader test not yet done |
| N4 | Responsive at 390/768/1024/1440 with no horizontal overflow | P0 | Done | `docs/screenshots/report.json` |
| N5 | Performance: self-hosted fonts and D3.js (no third-party requests), static assets via CDN on Vercel, demo store read-only SQLite (3 MB), summaries < 200 ms locally | P1 | Partial | Lighthouse not run (no network to PageSpeed from workspace) |
| N6 | Durability: inquiries stored in PostgreSQL in Preview/Production; app refuses to accept inquiries without durable storage | P0 | Done (code) / Blocked (cloud) | Local PostgreSQL production simulation incl. restart; 503 path tested |
| N7 | Honest content: no fabricated clients, testimonials, stats, contacts or capabilities | P0 | Done | `test_no_fabricated_social_proof`; editorial review in QUALITY_GATES.md |
| N8 | Maintainability: modular monolith, one catalog source of truth, generated domain matrix, migrations via Alembic | P1 | Done | `scripts/gen_domain_matrix.py`, `migrations/` |

## 6. Assumptions and decisions (not fixed by the spec)

1. **Section 11A/11B/11C are not in the supplied master spec** (it ends at §31 with no 11A). Suite submodules were derived from the HRIS list in the implementation prompt and from the entities in the 17 demo workbooks. Review DOMAIN_MODULE_MATRIX.md and correct names you want changed in `backend/content/catalog.py`.
2. **"10 core bisnis"** was read as the ten reusable capabilities (Workforce360 … DataBridge). Each capability is mapped to the suites whose workbook data it would use.
3. **Demo data realism.** The workbooks keep their IDs, names, links and dates, but values were re-derived with documented rules (BUSINESS_RULES.md §3) because uniform placeholders (e.g. every quote +$67, parts cost above invoice value) would not convince a finance buyer.
4. **Two portfolio projects** are listed because two working demos exist. Ten remains a long-term target; no placeholder entries were added.
5. **Founder section** uses the name Hendri and a background in HR data, benefits administration and executive reporting, without naming an employer. Change `FOUNDER` in the catalog if you prefer otherwise.
6. **No public contact email, address or social links** are shown until `CONTACT_EMAIL` is configured.
7. **Privacy policy retention period (24 months)** is a proposed policy for the owner to confirm; nothing deletes data automatically yet.
8. **Logo palette vs. spec tokens.** The supplied logo uses forest green and lime; the UI uses the spec tokens (Ink/Petrol/Paper). The logo is used unchanged.
9. **Server-rendered Jinja2 pages + vanilla JS** were chosen over a SPA: better first paint, no build step, CSP without inline scripts, and FastAPI serves everything as one Vercel function.
