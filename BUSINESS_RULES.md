# BUSINESS_RULES

Rules implemented in code, with the test that pins each one.

## 1. Inquiries

| Rule | Code | Test |
|---|---|---|
| Reference `SQB-<year>-<6 chars>` from an alphabet without 0/O/1/I; unique constraint with retry | `api/inquiries.py:new_reference` | `test_contact_inquiry_is_stored_with_unique_reference` |
| Max 5 submissions per network per hour (configurable) | `_rate_limit` | `test_rate_limit_per_network` |
| Inquiries are accepted only with durable storage (Postgres outside dev) | `config.storage_ready` | manual (DEPLOYMENT §5) |
| Brief preview and PDF never store data | `/briefs/preview`, `/briefs/pdf` | `test_preview_and_pdf_store_nothing` |
| Selection needs a business line, ≥1 module, or a described custom app | `schemas.Selection` | `test_builder_rejects_unknown_module_and_empty_selection` |
| MCP: a mode other than "none" needs ≥1 permission; "write" needs an approval description | `schemas.Mcp` | `test_mcp_write_requires_human_approval` |
| Lead statuses New → Contacted → Discovery → Proposal → Negotiation → Won/Lost; any change is audited | `api/admin.py` | `test_status_notes_search_filter_export` |
| CSV export prefixes cells starting with = + - @ | `export_csv` | same |

## 2. Work-to-cash demo

| Rule | Detail |
|---|---|
| Invoice value | labour hours × skill rate (Mechanical 58, Electrical 64, Inspection 46, Field IT 72 USD/h) + parts cost × 1.15 |
| Invoice only after acceptance | invoice date > acceptance date ≥ completion date (`test_no_invoice_before_acceptance_or_payment_before_invoice`) |
| Ready to bill | accepted, not invoiced; age = reporting date − acceptance date |
| Days to invoice KPI | median (invoice date − completion date) for invoices dated in the 90 days to the reporting date |
| Exceptions | short payment (bank charge ≤ USD 50), partial payment (35–65%), withholding at a 2% **sample** rate on labour without a certificate |
| Matching candidates | same payer and customer, invoice dated on/before receipt; score 1.0 exact, 0.9 invoice − 2% labour, 0.8 short ≤ 50, 0.55 partial; minus up to 0.2 for invoices older than 30 days; top 5 shown. Measured top-1 accuracy on the 92 unreferenced receipts: 96% (`test_matching_finds_the_true_invoice_for_most_unreferenced_receipts` requires ≥80%) |
| Reviewer actions | stored in the browser tab only; never change server data |

The withholding rate illustrates evidence tracking. It is not a tax rule; treatment is decided by the client's tax reviewer for the jurisdiction.

## 3. How the demo data was derived (`scripts/build_demo_data.py`)

Kept from the workbooks: work order, customer, site, asset, contract, technician IDs and links; request/schedule/completion dates; field hours; skill; evidence and acceptance status for recent work; employee IDs, names, education, employment type, job title, grade; leave policy structure.

Re-derived (seeded, reproducible):
- Work older than 30 days cannot still be awaiting acceptance; 97% resolves to accepted (rework adds 14 days).
- Acceptance-to-invoice lag is log-normal (median ≈ 9 days), with 5% of accepted jobs never invoiced, which is the backlog the pilot targets.
- Parts cost log-normal (median ≈ USD 150); inspections rarely use parts. The source had parts cost above invoice value.
- 12% of invoices remain unpaid; of paid ones 78% exact, 12% net of withholding, 6% short by bank charges, 4% partial; 30% of payments in the last 45 days arrive without a usable reference.
- Workbook rows without an AR id receive `AR-E<number>` so they never collide with the Accounting workbook's AR ids.
- Departments renamed from "Department 01 Finance" to fifteen realistic departments in five groups, weighted (Operations 44% … Technology 9%); locations weighted (Jakarta 34% … Remote 8%).
- Join dates spread over 14 years (exponential tenure); ~20% of employees have a separation in the last 24 months (≈ 14% turnover in the latest 12 months), with realistic exit reasons.
- Leave: available = accrued + carried − used − expired − pending, never negative (no advance leave in this policy); carry-forward expires 31 Dec.

## 4. Headcount on a reporting date

Employed on date d ⇔ join date ≤ d and (no separation date or separation date > d). Hires/exits = events in (d − 365 days, d]. Turnover = exits ÷ average(headcount at d − 365, headcount at d). Pinned by `test_headcount_on_a_date_uses_history`.

## 5. DataBridge import (Phase 3, `backend/modules/databridge/engine.py`)

| Rule | Detail |
|---|---|
| Files | `.csv` (UTF-8 or Latin-1, delimiter sniffed) or `.xlsx` (first sheet, cached values only, formulas never evaluated); ≤ 2 MB, ≤ 5,000 rows, ≤ 40 columns |
| Header row | First of the top 10 rows whose cells are mostly non-numeric labels; user can override |
| Mapping | Suggested from field names, labels and synonyms (incl. Indonesian HR terms) with a similarity threshold of 0.72; editable; templates saved per session in `mapping_templates` |
| Conversion | Dates: ISO, DD/MM/YYYY, DD-MM-YYYY, DD.MM.YYYY, Excel serials. Amounts: `$1,234.50`, `Rp 1.234.567,89`, `7,5`. Enums accept aliases (Tetap → Permanent, PKWT → Fixed Term) |
| Rejections | Required field empty; unparseable value; outside min/max; unknown enum; value starting with `=` (formula); duplicate key in file; key already committed in this session; termination before join date |
| Quality score | valid data rows ÷ non-blank data rows × 100 |
| Commit | Only valid rows, one transaction, into `sandbox_records`; job status Committed |
| Rollback | Deletes exactly that job's rows; status Rolled back; UI gives a 6-second undo before calling the API |
| Isolation & retention | Anonymous session cookie (HttpOnly); every query filters by session; jobs, records and templates older than 24 h are deleted on the next upload; 20 uploads per session per hour |

## 6. Invoice draft export (Phase 3 pilot slice)

Only work orders in "Ready to bill" can be exported (others are rejected with their stage). One CSV row per invoice line: labour (hours × skill rate) and, when parts were used, parts at cost + 15%. Draft number `DRAFT-<work order number>`, invoice date = data date, due date +30 days. Nothing is posted anywhere. Pinned by `test_invoice_export_only_ready_to_bill`.

## 7. ReportPilot monthly reports (Phase 4, `backend/modules/reportpilot/`)

| Rule | Detail |
|---|---|
| Periods | The 12 months up to the data date |
| Snapshot | Computed once at generation and stored as JSON; PDF and Excel always render from the stored snapshot, so reprints reproduce the same figures even if data changes |
| Versions | Generating the same source and month again creates version n+1 as a Draft; earlier versions are kept |
| Approval | Reviewer name required (2–80 chars); approval locks the version (a second approval returns 409); approver and UTC time are printed in the report |
| Draft marking | Draft PDFs carry a DRAFT watermark and `-DRAFT` in the file name |
| Summary text | Deterministic template filled from computed KPIs; states values and changes only, never causes |
| Work-to-cash KPIs | Invoiced, collected, invoices issued, median days completion→invoice, approved-not-invoiced at month end (value and >14 days), exceptions received and their value; previous month and % change; 6-month trend; invoiced by job type; 10 oldest unbilled jobs |
| Workforce KPIs | Headcount at month end, hires, exits, trailing-12-month turnover, average tenure; 6-month trend; by department and location |
| Isolation | Same anonymous demo session as DataBridge; 30 reports per session per hour |
