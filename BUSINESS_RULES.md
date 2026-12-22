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

## 8. Extended demo data (pass 4, `scripts/build_demo_data_ext.py`)
Run after `build_demo_data.py` with the same workbook folder. Everything is synthetic; identifiers, birth dates, bank, tax and medical fields from the source workbooks never enter the demo store.

**HRIS** (module groups follow established HRIS products: Core HR, Time Management, Payroll, Claims & Loans, Talent, Recruitment, Reports)
- Attendance: 12 months per active employee; working days from the calendar, present = scheduled − leave − absent; late arrivals and missing punches are counted, not timed.
- Overtime: weekday 1.5×, rest day 2×, public holiday 3× (illustrative multipliers, not a statutory rule); status Submitted → Approved/Rejected.
- Leave requests: two-step approval (supervisor, then manager); balance checked before approval.
- Payroll: 6 periods; base pay by grade band in USD, allowances, overtime, deductions (tax and loan installments) → gross and net. Records with a missing component are held as exceptions. Amounts are illustrative and follow no country's payroll law.
- Claims (medical/optical/travel/other) with verification; loans with monthly installment and outstanding balance.
- Performance (2026 cycle, self and manager rating 1–5, calibration), training (format, hours, cost, completion), career movements (12 months), vacancies with a funnel applicants ≥ screened ≥ interviewed ≥ offered ≥ hired.
- Region is derived from the work location (DKI Jakarta, West Java, East Java, North Sumatra, Remote).

**Annual leave audit (5 years)** — ReportPilot source `leave_audit`, landscape PDF and a findings workbook:
- E1 closing balance below zero · E2 carried-in days above the 6-day carry-forward cap · E3 entitlement granted before 12 months of service · E4 closing balance above one year's entitlement.
- The register lists employee, region, position (jabatan), year, entitlement, carried in, used, expired, closing and code. A small number of each error type is seeded deliberately so the audit has something to find.

**Training & events**: 59 sessions; capacity comes from the room (auditorium 250, meeting rooms 24–40, hall 120, webinars 100–300). Classroom 4 or 8 h, workshop 3–4 h, webinar 1–2 h. Check-ins exist only for past sessions and never exceed registrations. Registrations made in the demo stay in the browser tab.

**Distributor ordering**: 320 products named by category, variant and size; brand from the FMCG workbook; stock from finished-goods balances. Order rules checked on the server: quantity in multiples of the minimum order, quantity ≤ available stock, volume discount 1.5% from USD 2,000 and 3% from USD 5,000 (illustrative), open orders + new order ≤ credit limit, delivery date = data date + distributor lead time.

## 9. Operations (pass 5)
**Bank statement import** (DataBridge target `bank_lines`): transaction ID (key), value date, amount received > 0, payer, optional reference. Debit lines have no credit amount and are rejected as "required"; duplicates and impossible dates are rejected per row. Committed lines appear in the work-to-cash receipts list (marked Imported) for the same browser session and are ranked with the rules in §2.

**Report schedules**: one schedule = organization + report + day of month (1–28) + recipients (≤ 10) + files (PDF, Excel, PowerPoint). It runs when the day is reached and the latest complete month covered by the data has not been generated for it yet. Each run creates a new Draft version; approval happens in the admin area and locks that version. Emails say "Draft" in the subject and file names. The public demo organization cannot have schedules.

**Email**: written to the outbox in the same transaction as its cause; delivered after the response and by the daily tick; 5 attempts (retry after 5, 10, 20, 40 minutes) then Failed, with the last error kept. Attachments are capped at 4 MB per message. The site never emails visitors, so forms cannot be used to send mail to third parties.

**Demo data expiry**: public-demo imports, mapping templates and reports are deleted 24 hours after creation by the tick (and opportunistically by the import API).

## 10. Phase 5 demos (pass 6)
All data synthetic, data date 30 Sep 2026, amounts USD. Generated by `scripts/build_demo_data_phase5.py` (run after the two other build scripts).

**TimeOps** (pay period 14–27 Sep 2026, 180 employees from the HRIS demo): shifts Morning 07–15, Afternoon 15–23, Night 23–07 (next day), Office 08–17 with an unpaid break. Defaults: late after 5 min grace, early leave before 5 min grace, duplicate punches within 120 s merged, overtime counted from 30 min and rounded down to 15 min, paid only up to approved requests. The terminal's in/out key is ignored; first and last punch of the shift window (start − 4 h to end + 6 h) are the clock-in and clock-out. One punch on a shift = missing punch; no punch and no leave = absence. Work on a rest day = rest-day overtime under the same approval rule. Corrections (set time, excuse late, approve overtime, mark leave) are applied on recalculation; the raw punches never change.

**School fees** (1,637 students, two campuses, KG B–grade 12): tuition due on the 10th (USD 160–310 by stage), activity, books and one-time development fee due 15 July. Discount = larger of scholarship (25/50%) or sibling (10% from the second child), tuition only. Each payment to a student's virtual account settles that student's oldest open invoice first (by due date); any excess is credit. Payments to an unknown account are never placed automatically: candidates score 60 for the registered guardian's exact name, 25 for a matching family name, 40 for an amount equal to an open balance (15 within 1%); only candidates with 55+ are shown. Reminder stage by days overdue of the oldest unpaid invoice: 1–14 friendly, 15–44 second, 45+ meeting with the finance office.

**Clinic & pharmacy** (3 branches, Aug–mid Oct 2026): no-show rate counts booked and follow-up appointments only. Claim statuses Submitted → Approved/Partially approved/Rejected → Paid; amount lost = billed − approved. Lots: Expired (past expiry), expiring within 30 days, 31–90 days, more than 90, Quarantine (never dispensable). FEFO picks released lots by earliest expiry, skipping lots that expire within the minimum shelf life (default 30 days). Reorder: daily use = last 30 days' issues / 30; reorder point = daily use × (vendor lead time + safety days); when usable stock + open orders < reorder point, propose daily use × (lead + safety + cover days) − position, rounded up to the pack size.

**FinSight** (one company, four bank accounts): DSO = open receivables / last 90 days' invoicing × 90; DPO likewise for bills. Forecast: 13 weeks from 1 Oct; open invoices arrive at due date + the customer's usual delay + scenario delay (overdue items in week 1); bills at due date + deferral; payroll USD 720,000 on the 24th, tax USD 160,000 on the 12th; new business at the trailing 12-week collection and payment run-rate once current invoices would have been collected. Minimum cash default USD 2.5 M. Budget lines are flagged Over budget when actual is more than 5% above budget to date, Watch when 0–5% above.

**Workforce360 manpower plan**: approved headcount per department and quarter; gap = approved (Q3) − actual on the data date − open requisitions. Over plan when actual > approved.

## 11. Phase 6 demos (pass 7)
All data synthetic, data date 30 Sep 2026, amounts USD. Generated by `scripts/build_demo_data_phase6.py` (run after the three other build scripts). Rates, tax bands and social contributions are **illustrative**, not any country's law; a pilot replaces them with the client's policy.

**PayFlow** (September 2026, 180 employees, attendance from TimeOps): joiners and leavers are prorated by calendar days (or working days, editable). Overtime pay = base / 173 × hours × 1.5 (weekday) or 2.0 (rest day / holiday), from TimeOps approved hours only. Employee social contribution 3% of base, employer 6.24% (cost only). Tax per month: first USD 450 free, 5% up to USD 600 of taxable pay, 15% above. Checks: **blocking** — no bank account (unless the payment is held), net pay ≤ 0; **warning** — loan instalment above 30% of gross, net pay changed more than 10% versus August; **info** — prorated. Approval requires no blocking checks, a checker different from the maker, and the register fingerprint (policy + holds + lines) unchanged since submission; the server signs the approval (HMAC). The bank file and payslips are released only with that signature; held employees are left out of the bank file.

**ServiceTrack** (502 tickets, 18 technicians, 25 sites): response / resolution targets in business hours — P1 1 h / 4 h, P2 2 h / 8 h, P3 4 h / 24 h, P4 8 h / 40 h; contract tier multiplies the target (Gold ×1, Silver ×1.25, Standard ×1.5). Business hours 08:00–17:00, Monday–Friday plus Saturday (editable); P1 runs 24×7. Time waiting for the customer pauses the clock (editable). At risk from 75% of target (L1 team lead), breached at 100% (L2 service manager), 150% (L3 account manager). Dispatch ranks technicians by required skill, same region, then open load; an unknown technician is rejected.

**StockIQ** (150 SKUs × 3 DCs; lead times JKT 3, SBY 5, MDN 9 days): ABC by cumulative 26-week value (A to 80%, B to 95%, editable; B must exceed A), XYZ by coefficient of variation of weekly demand (X < 0.5, Y < 1, Z ≥ 1 or no demand). Safety stock = z × σ(weekly) × √(lead + review weeks), service level 90–99% (z 1.28–2.33), review 2 weeks; reorder point = mean × lead + safety; max = reorder point + mean × review. A DC below its reorder point first takes stock from another DC holding above its maximum; only the remaining shortfall becomes a purchase. Count accuracy = counted lines within tolerance / lines counted.

**SalesPulse** (facility services; 12 reps, 140 customers): weighted pipeline = amount × stage probability; defaults Qualified 10%, Site survey 25%, Proposal sent 45%, Negotiation 70%, Verbal commit 90% (editable; all five required). Q4 forecast = recurring revenue (maintenance + parts, July–September run-rate) + weighted pipeline closing in Q4. Stale = no activity for 21+ days (editable). Customer status: At risk when 75–150 days without an order after at least 3 active months; Lost after 150 days.

**DocuFlow** (27 vendors, 48 incoming files): a file is classified from its name (document-type keywords and vendor-name tokens); a tie between vendors lowers confidence by 0.3 and always goes to a reviewer. A pack is complete when every required document type (plus ISO / K3 where the vendor needs them) is verified and in date. Review SLA 16 business hours, approval 8 (ServiceTrack calendar). An incomplete pack cannot be approved (the server rejects it); it can be returned to the vendor. Licences expire in the expiry view at 30 / 60 / 90 days.

## 12. Phase 7 (pass 8)
**ERP demo** (September 2026; generated by `scripts/build_demo_data_phase7.py`, run after the other four build scripts). Opening balances at 31 August are derived from the open items, so every control account starts reconciled. Inventory is at standard cost: a goods receipt debits inventory at standard and credits goods-received-not-invoiced (GRNI) at the PO price, the difference to purchase price variance (PPV). A supplier invoice is matched line by line: no receipt on the PO → *No receipt*; invoiced quantity above what was received and not yet invoiced → *Quantity above receipt*; unit price more than the tolerance (default 2%, 0–10) above the PO → *Price above tolerance*. Smaller differences post automatically to PPV. Only a price hold can be approved (the variance is expensed); any hold can be rejected (nothing posts). Posting: invoice debits GRNI at PO price, PPV for the difference, VAT input 11%, credits payables; sales invoice debits receivables, credits revenue and VAT output; stock issue debits COGS at standard; payroll from the PayFlow register (gross and employer social security as cost; employee and employer social security, tax, loan deductions and net pay as liabilities; the bank file total paid on the 25th). Every journal must balance to the cent. Close needs: all journals balanced, trial balance and balance sheet balanced, payables/receivables/GRNI/inventory subledgers equal to their accounts, no invoice on hold, payroll posted. The server signs the exact state (tolerance, decisions, payroll flag, approval route). Payment proposal: posted items due within the window (default 14 days), grouped per supplier, approvers from the vendor-payment route; suppliers with a pending bank-detail change are held back. Requisition approval matrix (default): department head always; finance manager above USD 2,000 or when over budget; director above USD 10,000.

**Studio**: sources and fields are a fixed whitelist; filters are applied in Python; at most 3 measures, 2 group-by fields, 8 filters, 500 rows per widget, 12 widgets per dashboard; report exports up to 20,000 rows. Workflow: 1–8 steps, response time 1–120 business hours, up to 4 conditions per step (all/any), escalation role must differ from the approver; a definition whose sample records can pass without any step is flagged.

**Plans** (limits, no prices): Paid pilot (3-month term, 5 seats, first response P1/P2/P3 8/16/40 business hours, no MCP), Standard (12 months, 15 seats, 4/8/24, MCP), Managed (12 months, 50 seats, 2/6/16, MCP). New workspaces start with a 30-day trial. Lifecycle: Trial → Active (activate) → Past due at the renewal date (cron) → Suspended after 14 days' grace (cron) → Active (reinstate); Trial → Suspended at trial end (cron); any → Cancelled (with reason). Suspended = sign-in allowed, read-only, support open; Cancelled = no sign-in. Renewal reminders 14 days before, once per renewal date. Business hours for support: Monday–Friday 08:00–17:00 in the organization's time zone.

**Portal roles**: viewer reads; manager also saves dashboards/reports/workflows and submits draft tickets; owner also manages people (at least one active owner; seats enforced) and API keys (at most 5 active). Invitations expire after 7 days and are single-use; passwords need 12+ characters with letters and digits.

**Backups**: a tenant export contains every tenant-table row of one organization except password hashes, invitation hashes and API keys; it carries a SHA-256 checksum and an HMAC signature with `SECRET_KEY`. A restore verifies both and always creates a new, inactive organization (`<slug>-restored`), renumbering keys. A different `SECRET_KEY` cannot restore another deployment's export.

**MCP**: keys are `sqb_<prefix>_<secret>`, stored as HMAC digests; scopes `read` (always) and `tickets:draft`. 120 calls per minute per key; calls from a browser origin other than `SITE_URL` are refused; every call is audited. Only Trial/Active/Past-due workspaces on a plan with MCP can use it.

**Narratives**: facts are ordered by weight and size of change; the headline uses the top three. With `NARRATIVE_AI=true` and an API key, the AI text is accepted only if every number in it already appears in the rules-based draft.


## 13. Distinct flagship demos (pass 10)

### HR request desk (`backend/api/hrdesk.py`)
- Inbox: pending leave (waiting supervisor or manager), pending overtime and submitted or receipt-less claims from the last 14 days; older synthetic backlog is counted and shown, not hidden. Target: HR verifies within 3 calendar days of submission.
- Leave checks: L1 employed on the dates; L2 annual-leave balance after this and other pending requests ≥ 0 (other leave types: supporting document needed for sick leave over 2 days and for marriage, bereavement, maternity and paternity leave); L3 seven days' notice (warning only); L4 no overlapping leave; L5 team coverage, at most 10% of the department off on any day (warning only).
- Overtime checks: employed on the date; at most 4 h on a workday and 8 h on a rest day or public holiday; 40 h a month (warning); not a future date.
- Claim checks: readable receipt; illustrative yearly limits Outpatient USD 600, Dental USD 300, Optical USD 250 (warning above); duplicate = same category and amount within 30 days (warning); employed on the claim date.
- Workflow: Submitted → Verified (HR administrator) → Approved (HR manager). Reject only after verification; return to employee from Submitted or Verified. Reject and return need a reason (≥ 5 characters). A failed check blocks verification unless the administrator records an override reason (≥ 15 characters). The verifier cannot approve (maker-checker). For inbox items the server uses its own checks, not the browser's.
- Synthetic document flag: about four in five requests have their document (stable per request id).
- Employee data changes (Employee Request): twelve synthetic changes from the employee portal in the last 14 days. D1 still employed; D2 the field is open to self-service (home address, mobile phone, emergency contact, marital status, dependants, education level), while job title and department change only through a career transition request; D3 a document is needed for marital status (marriage or divorce certificate), dependants (family card) and education level (diploma or transcript); D4 one open change per employee and field, the newer request fails until the older one is settled; D5 marital status and dependants change the tax status, so a request after the 20th is flagged for next month's payroll (warning), and a lower education level than on record is flagged as a possible typing slip (warning). Approval updates the record from that day and keeps the old value in its history. Same workflow and maker-checker as the other requests.
- On duty trips (On Duty Request / Declaration / Cancellation): ten synthetic items from the travel desk. U1 employed for the whole trip. A request before the trip: U2 three days' notice (warning when shorter); U3 no leave on the travel dates; U4 one trip per employee on the same dates, the later booking fails until the earlier one is settled; U5 the advance stays within policy (illustrative: USD 30 a day at a plant or branch, USD 45 at a remote site, USD 25 at head office, plus USD 60 a night for lodging). A declaration after the trip: U6 declared within seven days of return (warning when late); U7 lodging and transport receipts attached; U8 settlement against the advance, with spending above policy capped (warning). A cancellation: U9 cancelled before departure (warning when on or after the departure date); U10 the advance is recovered in the next payroll. Same workflow and maker-checker as the other requests.
- Reimbursements (Reimbursement Balance & Request): ten synthetic non-medical benefit requests from the employee portal. The plan follows the grade (illustrative, USD a year): Staff G1–G3, Senior G4–G6, Manager G7–G9, with limits for phone & internet (120 / 180 / 300), fitness (150 / 200 / 300), professional course (300 / 600 / 1,200) and work equipment (100 / 150 / 250). Fixed-term staff are covered for phone & internet only. R1 employed on the receipt date; R2 the benefit is in the employee's plan; R3 a receipt is attached and no older than 60 days; R4 the amount fits what is left of the yearly limit (warning: only the balance can be paid); R5 not the same amount for the same benefit within a month (warning). The amount already used is synthetic and stable per employee and benefit. Same workflow and maker-checker as the other requests.
- Loans (Loan Request & Verification): eight synthetic requests from the employee portal. Illustrative policy: employee advance up to one month of base pay over at most 3 months (fixed-term staff may apply, 3 months of service); transport up to USD 3,000 over 24 months and housing support up to USD 6,000 over 36 months (permanent staff, 12 months of service). N1 eligible for the type; N2 within the type's amount and term; N3 all installments together, existing loans included, take at most 30% of last month's gross pay; N4 no open loan of the same type in the loan register; N5 the last installment falls before any leaving date. The proposed schedule starts with the payroll after the request and splits the principal evenly, the last installment taking the rounding. Approving it in the demo changes neither payroll nor the loan register. For a request typed in the demo, the browser sends what was submitted with each action and the server reruns the checks, so a failed check still needs an override. Same workflow and maker-checker as the other requests. Loan upload and the outstanding-balance report are still Concept.
- Doctors & hospitals (Doctor / Hospital List): 32 placeholder panel providers, eight per city (Jakarta, Surabaya, Medan, Bandung): two each of clinic, hospital, dental clinic and optical store. Names are placeholders, not real clinics or hospitals. A suspended provider is out of network; only active clinics and hospitals bill the company directly. Each 2026 claim is placed, stably per claim, with a provider of its category in the claimant's city (Remote Hub staff use Jakarta), so the list shows claims and amounts per provider. Read-only.

### Clinic front desk (`backend/api/clinic.py`, `/desk/*`)
- Simulated clinic day: 1 October 2026, the first fully booked day after the data cut-off. Statuses: Booked → Checked in → With provider → Completed, or No-show. Kept in the browser tab.
- Services are recorded from the provider's own service list; anything else is refused.
- Illustrative payer rules (not real insurer terms): which service groups each payer covers and which documents the front desk must hold before a claim is sent (eligibility, guarantee letter, signed itemised bill, referral letter for physiotherapy, employee card for corporate payers). Uncovered services move to the patient's share. The claim button stays disabled until every document is ticked.
- Pharmacy shelf: lots by product in expiry order; actions: expired → remove from shelf; quarantine → hold; ≤ 30 days → dispense first; within the horizon → use next.

### Work order to cash review queue (`backend/api/demos.py`, `/work-to-cash/review-queue`)
- Ready to bill: oldest acceptance first; a job is billable when evidence is complete, the coordinator verified it and the customer accepted it.
- Suggested decision (the reviewer decides): short payment ≤ USD 50 → accept as bank charge; above → escalate to the finance manager; partial payment → request the balance; withholding without evidence → close only when the certificate is on file.
- The ready-to-bill backlog (median about 150 days) is a deliberate property of the synthetic data and is explained on the page.

### Distributor storefront (`backend/api/showcase.py`)
- Product type comes from the product name (fixed list). "Featured mix" is a stable shuffle by SKU so the first page shows different product types.
- Quantities move in full cases; the browser refuses a partial case before the server does. The server still checks case multiples, stock, volume discount (1.5% from USD 2,000, 3% from USD 5,000) and credit (limit − open orders, including orders placed in the tab).
