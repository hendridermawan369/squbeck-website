# TASKS

Updated 9 Dec 2026 (end of Phase 1 + minimum Phase 2).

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

## Blocked (needs the owner)
- [ ] Connect GitHub to Claude or push the repo yourself (DEPLOYMENT §1)
- [ ] Create Vercel Pro project and Neon databases, set env vars (DEPLOYMENT §2–4)
- [ ] Run release checklist on Preview and Production URLs (DEPLOYMENT §5)
- [ ] Confirm founder text, privacy retention period (24 months) and whether to publish a contact email

## Next (Phase 2 completion → Phase 3)
- [ ] Email notification to the admin on new inquiry (provider decision: Resend/Postmark/SMTP)
- [ ] Manual screen-reader pass (NVDA + VoiceOver) and Lighthouse run on the Preview URL
- [ ] Review the eight blocked design references; update DESIGN.md
- [ ] Organization/tenant model (`organizations`, `organization_id` on domain tables) before the first client pilot
- [ ] DataBridge v1: upload Excel/CSV, header detection, mapping templates, validation preview, commit/rollback
- [ ] Engineering pilot slice on real (anonymised) samples: work order → evidence → billable queue → invoice export file
- [ ] Buyer interviews (up to five) per spec §28 Phase 0; record findings in PRODUCT.md
