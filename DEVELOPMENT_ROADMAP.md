# DEVELOPMENT_ROADMAP

| Phase | Scope | Status (12 Dec 2026) | Exit criteria |
|---|---|---|---|
| 0 Discovery & design foundation | Docs, tokens, quality gates, data curation, reference review | **Done** except buyer interviews (owner activity) and 8 blocked design references | Docs exist with real decisions |
| 1 Corporate website | Pages, catalog with statuses, portfolio, demos, contact, builder, admin | **Done locally**; not yet deployed | Browser flows pass on Production URL |
| 2 Shared framework (minimum) | FastAPI, DB, auth, audit, migrations, error handling | **Done locally**: inquiries/admin, organizations and branches, tenant isolation guard with tests, email outbox (console/SMTP/Resend), cron tick. Not built: client-user logins and roles (needed once a client uses the system directly) | Tenant-isolated tables + tests before any client data |
| 3 DataBridge + first engineering pilot | Import/mapping/validation; work order → evidence → billable queue → invoice export | **DataBridge v1 done** (demo, session-scoped, tested on PostgreSQL); engineering pilot waits for a paying buyer and anonymised samples | Paid pilot agreed with a buyer; baseline recorded |
| 4 Finance reconciliation + ReportPilot | Bank import, match proposals, withholding evidence, report templates, scheduling | **Done (demo + admin scope)**: matching rules, exception decisions, invoice-draft export, bank-statement import feeding matching, ReportPilot (snapshots, approval, PDF/Excel/PowerPoint, monthly schedules per organization, emailed drafts). Pilot comparison waits for a buyer | Pilot vs baseline comparison |
| — | **Gate before Phase 5** | Spec §28 ties Phases 5–7 to paid demand. On 12 Dec 2026 the owner asked to build Phase 5 ahead of buyers, so it exists as **demos on synthetic data**; the gate still applies before any of it is sold or piloted as a product. | A signed paid pilot and its baseline |
| 5 Validated sector expansion | Education fees, Health & Pharmacy admin; TimeOps, Workforce360, FinSight | **Demo scope done, not validated**: school fee collection, clinic & pharmacy operations, TimeOps engine, FinSight, Workforce360 manpower plan (see PRODUCT_REQUIREMENTS F35–F39). No buyer has seen them yet | Paid demand per line |
| 6 Additional applications | PayFlow, SalesPulse, StockIQ, DocuFlow, ServiceTrack | Concept | — |
| 7 Customization & ERP/SaaS | Dashboard/workflow builders, ERP modules, subscriptions, tenant provisioning, Client Portal, AI narratives, MCP server | Concept | Hosting, backup, monitoring, support in place before selling SaaS |
| 8 Testing & deployment | Audits, benchmarks, docs, release | Ongoing per phase | — |

Commercial validation (spec §06, planning hypothesis, not a launch date): days 1–30 five buyer interviews and one traced delayed invoice; days 31–60 one-branch pilot if agreed; days 61–90 compare to baseline and decide. If the nearest qualified buyer is a school, run the fee-to-payment pilot on the same payment core.
