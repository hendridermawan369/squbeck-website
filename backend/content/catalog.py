"""Single source of truth for public catalog content.

Every status here must match what is actually implemented. If you ship a module,
change its status here, add the evidence (test or demo route) in `evidence`, and
regenerate DOMAIN_MODULE_MATRIX.md with `python scripts/gen_domain_matrix.py`.
"""
from __future__ import annotations

import json
from pathlib import Path

STATUSES = {
    "Concept": "Scoped and documented. No working software yet.",
    "In Development": "Code exists but is not ready to demonstrate.",
    "Functional Demo": "You can try it on this website with sample data. Not deployed for a client.",
    "Tested": "An interactive demo plus a recorded acceptance test with a client or reviewer.",
    "Production Deployment": "Running for a client in production.",
}
STATUS_ORDER = list(STATUSES)
# What a visitor reads on a badge. The stored status stays the same; only the wording on the page is plainer.
STATUS_LABEL = {"Functional Demo": "Interactive demo", "Production Deployment": "In production", "In Development": "In development"}
# Project types as a visitor reads them: a working demo, a planned-only entry and SQUBECK's own products stay distinct.
TYPE_LABEL = {"Own Product": "SQUBECK product", "Independent Demo": "Interactive demo", "Client Work": "Client work"}


def status_label(status: str) -> str:
    return STATUS_LABEL.get(status, status)


def type_label(project: dict) -> str:
    if project.get("type") == "Independent Demo" and not project.get("demo"):
        return "Independent project"
    return TYPE_LABEL.get(project.get("type"), project.get("type"))

DEMO_ENG = "/portfolio/work-order-to-cash-reconciliation/demo"
DEMO_HR = "/portfolio/human-resources-information-system/demo"


def m(name: str, desc: str, status: str = "Concept", evidence: str | None = None) -> dict:
    key = name.lower().replace("&", "and").replace("/", " ").replace(",", "")
    key = "-".join(key.split())
    return {"key": key, "name": name, "desc": desc, "status": status, "evidence": evidence}


# --------------------------------------------------------------------------- business lines
BUSINESS_LINES = [
    {
        "slug": "accounting-tax-automation", "icon": "accounting-tax-automation", "flow": ["Invoices", "Bank lines", "Match", "Review", "Export"], "name": "Accounting & Tax Automation", "scope": "Cross-industry",
        "status": "Functional Demo", "status_note": "Payment matching and withholding-evidence flags run in the job billing demo. Tax treatment, filing and posting to a ledger are Concept.",
        "buyer": "Finance managers and tax leads in companies that already run accounting software but reconcile in spreadsheets.",
        "handoff": "Invoices, bank statements and withholding slips live in different files, so closing a month means matching them by hand.",
        "pilot": "One entity, one bank account, one month: import invoices and the bank statement, review proposed matches, export the approved summary.",
        "measure": ["Reconciliation hours per 100 invoices", "Unresolved value at month end", "Payments missing withholding evidence"],
        "integrations": ["Existing accounting software (export/import file first, API later)", "Bank statement CSV/MT940"],
        "suites": ["accounting", "tax", "finance"], "capabilities": ["databridge", "finsight", "reportpilot"],
        "caveat": "Your finance or tax team approves every treatment. Country-specific tax rules and document formats need local validation before use.",
        "demo": DEMO_ENG,
    },
    {
        "slug": "engineering-support-services", "icon": "engineering-support-services", "flow": ["AC units", "Run status", "Energy & cost", "Abnormal pattern", "Inspection"],
        "name": "Engineering Support & Services", "headline": "Building AC Monitoring", "scope": "Building owners, facility managers and maintenance contractors with cassette AC units",
        "status": "Functional Demo", "status_note": "A one-floor prototype runs on this site on example readings: run status, electricity use, estimated cost at your tariff, unusual-pattern alerts and inspection records. No AC hardware is connected and no reading comes from a real building.",
        "buyer": "Facility and engineering managers who look after many cassette AC units across floors or buildings and pay the electricity bill for them.",
        "handoff": "Nobody sees which units are running, how much electricity each uses, or which one is drifting, until a tenant complains or a unit stops.",
        "pilot": "One building, one floor or one group of cassette units: list the units, read run status and electricity use, show the estimated cost per unit, and flag unusual patterns for a technician to inspect.",
        "measure": ["Units running outside the agreed hours", "Electricity use and estimated cost per unit and per floor", "Unusual patterns found before a complaint, and what the inspection found"],
        "integrations": ["Compatible AC controllers or electricity meters, connected through a gateway or PLC (to be confirmed per site)", "Additional temperature or current sensors where the unit gives no reading", "Maintenance records in a spreadsheet or the work order register"],
        "suites": ["building-ac-monitoring"], "capabilities": ["reportpilot"],
        "meta": "Building AC Monitoring: a one-floor prototype on example readings shows run status, electricity use, estimated cost and unusual patterns for cassette AC units. No hardware is connected.",
        "cta": ("Tell me what you need to monitor across your AC units.",
                "Which buildings or floors, roughly how many cassette units, and what you can read from them today. A few sentences are enough; I reply by email myself."),
        "related": "The field service and billing demos in the Portfolio (work orders, SLA clocks, invoices and payments) are separate projects. They do not read AC units and are not a working example of this monitoring.",
        "caveat": "Electricity readings alone cannot prove which part has failed. The system would show the reading that looks wrong, the usual causes for that pattern and the check a technician should do; it names a component only where the data and a clear rule support it.",
        "demo": "/solutions/suites/building-ac-monitoring/prototype", "demo_label": "Open the one-floor prototype",
    },
    {
        "slug": "health-services-pharmacy", "icon": "health-services-pharmacy", "flow": ["Appointment", "Visit", "Bill", "Daily close", "Stock"], "name": "Health Services & Pharmacy", "scope": "Clinics and pharmacies (administrative scope)",
        "status": "Concept", "status_note": "Sample data exists. No working module yet.",
        "buyer": "Clinic administrators and pharmacy owners running scheduling, cashier close and stock in separate tools.",
        "handoff": "Daily cash close and pharmacy stock by batch and expiry are reconciled after hours, and branch variances surface late.",
        "pilot": "One clinic branch: scheduling, cashier daily close, and pharmacy stock by batch and expiry.",
        "measure": ["Minutes to close the cashier each day", "Stock discrepancies per count", "Units within 90 days of expiry"],
        "integrations": ["Existing billing or POS export", "Supplier price lists"],
        "suites": ["clinic", "pharmacy"], "capabilities": ["stockiq", "reportpilot"],
        "caveat": "Clinical records and regulated pharmacy transactions need a separately scoped project with the facility's responsible professionals.",
        "demo": None,
    },
    {
        "slug": "education", "icon": "education-line", "flow": ["Enrolment", "Fee invoice", "Installment", "Bank match", "Overdue"], "name": "Education", "scope": "Schools and course centres",
        "status": "Concept", "status_note": "Sample data exists. No working module yet.",
        "buyer": "School bursars and course-centre owners who track fees, installments and attendance in spreadsheets.",
        "handoff": "Fee invoices, installment plans and bank transfers are matched manually, so overdue balances per learner are unclear.",
        "pilot": "One campus, one term: registration, fee invoices, installments, payment matching and overdue list.",
        "measure": ["Hours to reconcile fee payments per term", "Outstanding fees per learner", "Payments without a learner reference"],
        "integrations": ["Bank statement import", "Optional guardian notifications by WhatsApp"],
        "suites": ["education", "finance"], "capabilities": ["databridge", "reportpilot"],
        "caveat": "Learner data stays inside authenticated accounts. Notifications carry no grades or balances.",
        "demo": None,
    },
]

# --------------------------------------------------------------------------- suites
GROUPS = [
    {"key": "people", "name": "People"},
    {"key": "operations", "name": "Business Operations"},
    {"key": "revenue-finance", "name": "Revenue & Finance"},
    {"key": "governance", "name": "Governance"},
    {"key": "sector", "name": "Sector Solutions"},
]

FD = "Functional Demo"

SUITES: list[dict] = [
    {
        "slug": "hris", "name": "HRIS", "full": "Human Resource Information System", "group": "people",
        "summary": "Employee records, organization, time, leave, claims, payroll inputs, performance, training and recruitment in one system with effective-dated history.",
        "roles": ["Employee", "Supervisor", "HR administrator", "Payroll officer", "HR director"],
        "problem": "Employee data sits in several spreadsheets, so headcount, leave balances and payroll inputs disagree and historical reports cannot be rebuilt.",
        "module_groups": [
            ("Organization", [m("Organization Structure", "Groups, departments, sections, positions and reporting lines with effective dates.")]),
            ("Employee", [
                m("Employee Information", "Personal, employment and assignment records with history.", FD, DEMO_HR),
                m("Employee Request", "Employee-initiated data changes routed for HR approval.", FD, DEMO_HR + "#desk"),
                m("Employee Report", "Headcount, composition and detail reports by any reporting date.", FD, DEMO_HR),
                m("Turnover Report", "Hires, separations and turnover rate by period and unit.", FD, DEMO_HR),
                m("Custom Fields & Criteria", "Company-specific attributes without code changes."),
            ]),
            ("Career", [m("Career Transition Request", "Promotion, transfer and demotion requests with approvals."),
                        m("Awards", "Recognition records."), m("Disciplines", "Case records with restricted access."),
                        m("Career Report", "Movement history by employee and unit.", FD, DEMO_HR + "#career")]),
            ("Time & Attendance", [
                m("Leave Request", "Requests validated against policy and balance.", FD, DEMO_HR + "#desk"),
                m("Leave Balance Maintenance", "Entitlement, accrual, carry-forward, expiry and reserved days.", FD, DEMO_HR),
                m("Overtime Request", "Pre-approved overtime with configurable rules.", FD, DEMO_HR + "#desk"),
                m("On Duty Request / Declaration / Cancellation", "Business travel and field duty.", FD, DEMO_HR + "#desk"),
                m("Shift Group & Schedule", "Shift patterns, cross-midnight shifts and calendars."),
                m("Attendance Upload & Edit", "Device or spreadsheet import with correction requests."),
                m("Attendance, Overtime & Status Reports", "Period reports for supervisors and payroll."),
            ]),
            ("Claims & Loans", [m("Claim Form", "Medical and other claims with receipts.", FD, DEMO_HR + "#desk"),
                                m("Reimbursement Balance & Request", "Limits per plan and position.", FD, DEMO_HR + "#desk"),
                                m("Doctor / Hospital List", "Panel clinics, hospitals, dentists and optical stores by city, with network status, direct billing and claims per provider.", FD, DEMO_HR + "#providers"),
                                m("Loan Request & Verification", "Limits per loan type, affordability against last pay and a proposed installment schedule for payroll deductions.", FD, DEMO_HR + "#desk"),
                                m("Loan Upload & Report", "Spreadsheet (CSV) import of approved loans, checked row by row against the loan policy, and the outstanding-balance report by loan type.", FD, DEMO_HR + "#loans")]),
            ("Compensation & Benefits", [m("Compensation & Benefits", "Components, eligibility and payroll handoff (see the payroll demo).")]),
            ("Performance", [m("Performance Plan, Planning & Evaluation", "Goals, reviews and calibration."), m("Performance Report", "Rating distribution by unit.")]),
            ("Training", [m("My Training, Training Request & E-Learning", "Requests, attendance and completion."), m("Training Report", "Hours and cost by unit.")]),
            ("Recruitment", [m("Manpower Planning & Request", "Approved versus filled headcount.", FD, DEMO_HR + "#manpower"), m("Vacancy", "Open positions and priority.", FD, DEMO_HR + "#recruitment"), m("Recruitment Report", "Applicants, offers and time to fill.")]),
            ("Administration", [m("System Settings per Domain", "Policies, calendars, numbering."), m("Workflow Approval", "Configurable approval chains."),
                                m("Access Management", "Roles and data scopes."), m("System Log", "Audit trail."), m("Template Management", "Letters and report templates."),
                                m("Request Inbox & My Requests", "One place to act on and track requests.", FD, DEMO_HR + "#desk")]),
        ],
        "flows": ["Leave request → policy and balance check → supervisor → manager → balance update → attendance and payroll input",
                  "Hire → position assignment → contract → onboarding checklist → first payroll"],
        "reports": ["Workforce Management Report", "Leave liability and carry-forward expiry", "Turnover by unit"],
        "controls": ["Effective-dated history; reports use the state at the reporting date", "Medical and discipline records restricted by role", "Maker-checker on payroll-affecting changes"],
        "ai_agent": "Answers employee policy questions from approved handbook text and the employee's own balance, with the source shown.",
        "agentic": "Prepares a leave or overtime request draft from a chat message; the employee submits and the supervisor approves in the app.",
        "channels": {"web": "Primary system", "mobile": "PWA for requests and approvals when field staff need it", "whatsapp": "Request status and reminders only; no salary or medical data", "mcp": "Read-only headcount and policy tools for an approved AI host"},
        "integrations": ["Attendance devices (CSV export)", "Existing payroll software or SQUBECK payroll", "Accounting journal export"],
        "capabilities": ["workforce360", "timeops", "payflow", "reportpilot"],
        "pilot": "One legal entity: employee master, organization and annual-leave balances with a monthly workforce report.",
        "sample": "hris",
    },
    {
        "slug": "purchasing", "name": "Purchasing", "full": "Procure-to-pay", "group": "operations",
        "summary": "Requisitions, sourcing, purchase orders, receipts and three-way match so that only received and approved goods reach accounts payable.",
        "roles": ["Requester", "Budget owner", "Buyer", "Warehouse receiver", "AP accountant"],
        "problem": "Purchase approvals happen in chat and invoices are paid without a check against what was received.",
        "module_groups": [("Procure-to-pay", [
            m("Purchase Requisition", "Requests checked against budget lines."), m("Sourcing & RFQ", "Quote comparison with approval."),
            m("Purchase Order", "Approved POs with supplier terms."), m("Goods Receipt", "Received and rejected quantities by lot."),
            m("Three-Way Match", "PO, receipt and invoice compared before AP posting."), m("Purchase Returns", "Returns with credit-note tracking."),
            m("Vendor Master & Scorecards", "Qualification, on-time delivery and quality."), m("Supplier Contracts", "Rate cards and renewal notices."),
            m("Purchasing Settings & Approval Matrix", "Thresholds by amount and category.")])],
        "flows": ["Requisition → budget check → RFQ → PO approval → receipt → three-way match → AP bill → tax evidence → payment"],
        "reports": ["Spend by category and supplier", "Match exceptions", "Supplier scorecard"],
        "controls": ["Segregation between requester, approver and receiver", "Tolerance rules on price and quantity"],
        "ai_agent": "Summarises quote comparisons and flags missing documents.",
        "agentic": "Drafts a PO from an approved requisition and selected quote; a buyer releases it.",
        "channels": {"web": "Primary system", "mobile": "Receipt capture at the warehouse", "whatsapp": "Approval reminders with a secure link", "mcp": "Read PO status for an approved AI host"},
        "integrations": ["Accounting AP", "Finance budget lines", "Logistics receipts"],
        "capabilities": ["docuflow", "stockiq", "finsight"], "pilot": "One branch: requisition to three-way match for one spend category.", "sample": "purchasing",
    },
    {
        "slug": "logistics", "name": "Logistics", "full": "Warehouse and distribution", "group": "operations",
        "summary": "Receipts, stock ledger by lot, transfers, shipments with proof of delivery, cycle counts and returns.",
        "roles": ["Warehouse lead", "Dispatcher", "Inventory controller", "Driver"],
        "problem": "Stock balances differ between warehouses and the system because transfers and returns are recorded late.",
        "module_groups": [("Warehouse & distribution", [
            m("Receiving & Put-away", "Receipts by lot with quality status."), m("Stock Ledger", "Every movement with running balance."),
            m("Transfer Orders", "Between warehouses with dispatch and receiving status."), m("Shipments & Proof of Delivery", "Dispatch, carrier and POD reference."),
            m("Cycle Counts", "Variance review before adjustment."), m("Customer Returns", "Return reason and quality disposition."),
            m("SKU Master & Reorder Points", "Units, storage type and reorder levels.")])],
        "flows": ["Receipt → put-away → stock ledger → pick → shipment → proof of delivery → invoice trigger"],
        "reports": ["Stock balance by warehouse", "Count variance", "Delivery performance"],
        "controls": ["Adjustments require reviewed count", "Lot traceability"],
        "ai_agent": "Explains a stock variance from ledger history.", "agentic": "Proposes a transfer when one warehouse falls below reorder point; a controller approves.",
        "channels": {"web": "Primary system", "mobile": "Scanning and POD capture", "whatsapp": "Delivery status to customers", "mcp": "Read stock availability"},
        "integrations": ["Purchasing receipts", "Commercial orders", "Accounting inventory valuation"],
        "capabilities": ["stockiq", "databridge"], "pilot": "One warehouse: ledger, cycle count and transfer review.", "sample": "logistics",
    },
    {
        "slug": "accounting", "name": "Accounting", "full": "General ledger, AR and AP", "group": "revenue-finance",
        "summary": "Chart of accounts, journals, AR and AP aging, bank reconciliation, fixed assets and month-end close.",
        "roles": ["Accountant", "AR officer", "AP officer", "Finance controller"],
        "problem": "Month-end close depends on spreadsheets that link invoices, bank lines and journals by hand.",
        "module_groups": [("Ledger & close", [
            m("Chart of Accounts", "Accounts, types and normal balance."), m("GL Journals", "Posting with source document links."),
            m("AR Invoices & Aging", "Invoices from accepted work or orders, with aging.", FD, DEMO_ENG),
            m("AP Bills & Aging", "Bills from three-way match."),
            m("Bank Feed & Reconciliation", "Proposed matches with human review of differences.", FD, DEMO_ENG),
            m("Fixed Assets & Depreciation", "Register, depreciation drafts, disposal."), m("Trial Balance", "Period balances by account."),
            m("Close Checklist & Period Lock", "Tasks, evidence and lock.")])],
        "flows": ["Accepted work → AR invoice → bank receipt → proposed match → reviewer decision → journal"],
        "reports": ["AR/AP aging", "Reconciliation status", "Trial balance"],
        "controls": ["Locked periods", "Reviewer approval on unmatched differences", "Journals keep source document links"],
        "ai_agent": "Explains why a bank line did not match, citing the candidates it compared.",
        "agentic": "Prepares a reconciliation pack for review; never posts to a closed period.",
        "channels": {"web": "Primary system", "mobile": "Approvals only", "whatsapp": "Not used for financial data", "mcp": "Read aging summaries; write actions need approval"},
        "integrations": ["Existing accounting software (export first)", "Bank statements"],
        "capabilities": ["finsight", "databridge", "reportpilot"], "pilot": "One entity, one bank account, one month of reconciliation.", "sample": "accounting",
    },
    {
        "slug": "tax", "name": "Tax", "full": "Tax evidence and workpapers", "group": "revenue-finance",
        "summary": "Tax documents, withholding certificates, workpapers, reconciliation to the ledger and obligation tracking for professional review.",
        "roles": ["Tax preparer", "Tax reviewer", "Finance controller"],
        "problem": "Withholding slips and tax invoices are collected late, so differences against the ledger are found at filing time.",
        "module_groups": [("Tax review", [
            m("Tax Codes & Entities", "Rates by jurisdiction with effective dates and owner."),
            m("Tax Documents & Evidence", "Source documents with evidence status."),
            m("Withholding Certificates", "Track certificates owed by customers.", FD, DEMO_ENG),
            m("Tax Workpapers", "Prepared amounts for professional review."), m("Tax Reconciliation", "Document versus ledger differences."),
            m("Obligations & Return Drafts", "Calendar and draft amounts."), m("Tax Payment Tracker", "Payment evidence and sign-off.")])],
        "flows": ["Invoice/bill → tax document → evidence → workpaper → reconciliation → reviewer sign-off → filing outside the system"],
        "reports": ["Missing evidence", "Reconciliation differences", "Obligation calendar"],
        "controls": ["No filing or tax treatment without a qualified reviewer", "Rules versioned by jurisdiction"],
        "ai_agent": "Lists documents missing evidence for a period.", "agentic": "Drafts reminder emails to customers for missing withholding certificates; a person sends them.",
        "channels": {"web": "Primary system", "mobile": "Not planned", "whatsapp": "Not used for tax data", "mcp": "Read evidence status only"},
        "integrations": ["Accounting", "Purchasing", "Government e-filing systems only by separate project"],
        "capabilities": ["docuflow", "reportpilot"], "pilot": "Withholding-evidence tracking for one entity and one month.", "sample": "tax",
    },
    {
        # Owner clarification (issue #19, 21 Dec 2026): Engineering Support & Services means building AC monitoring. It has its own
        # suite below; the work-order-to-invoice modules and their demos stay here under their own name and are not AC proof.
        "slug": "building-ac-monitoring", "name": "Building AC Monitoring", "full": "Cassette AC run status, electricity use and inspection", "group": "operations",
        "summary": "Run status, electricity use and estimated cost per cassette AC unit, unusual patterns, and an inspection guide that shows a technician which reading looked wrong and what to check.",
        "roles": ["Facility manager", "Building engineer", "Maintenance technician", "Finance (electricity cost)"],
        "problem": "Nobody sees which cassette units are running, how much electricity each uses, or which one is drifting, until a tenant complains or a unit stops.",
        "note": "A prototype for one floor runs on example readings. No AC hardware is connected and no reading on this site comes from a real building. "
                "The field service and billing demos in the Portfolio are separate projects and do not monitor AC units.",
        "module_groups": [("Building AC monitoring", [
            m("Building & AC Unit Register", "Buildings, floors and cassette units with model, capacity and service history."),
            m("Run Status & Electricity Use", "Which units are running, for how long, and how much electricity each uses. The prototype uses example readings; a site needs a compatible controller or meter.", FD, "/solutions/suites/building-ac-monitoring/prototype"),
            m("Estimated Energy Cost", "Electricity use turned into an estimated cost per unit and floor at a tariff you enter.", FD, "/solutions/suites/building-ac-monitoring/prototype"),
            m("Unusual Pattern Alerts", "Units that run outside agreed hours, draw more than similar units, start too often or cool too little, each with the reading and the rule, or marked as not enough data.", FD, "/solutions/suites/building-ac-monitoring/prototype"),
            m("Inspection Guide & Maintenance Record", "Possible causes and the check for each alert, and what the technician found and did (kept in the browser tab in the prototype).", FD, "/solutions/suites/building-ac-monitoring/prototype")])],
        "flows": ["AC unit register → run status and electricity readings from a compatible controller or meter → estimated cost per unit and floor → "
                  "unusual-pattern alert with the reading that triggered it → technician inspection → finding recorded against the unit"],
        "reports": ["Electricity use and estimated cost per unit, floor and building", "Units running outside the agreed hours", "Alerts raised, inspected, and what the inspection found"],
        "controls": ["Every alert shows the reading and the rule that raised it",
                     "A component is named only where the data and a documented rule support it; otherwise the alert lists the usual causes and the check to do",
                     "Estimated cost uses the tariff agreed with the client; it is not a utility bill"],
        "ai_agent": "Explains an alert in plain words from the readings and the inspection guide, without naming a failed part the data cannot show.",
        "agentic": "Drafts an inspection task for the flagged unit; the facility manager decides whether a technician goes.",
        "channels": {"web": "Facility manager dashboard", "mobile": "Technician inspection notes (PWA) after the first project",
                     "whatsapp": "Alert notice with a link; no readings or costs in the message", "mcp": "Read unit status and open alerts for an approved AI host"},
        "integrations": ["Compatible AC controllers or electricity meters, connected through a gateway or PLC (to be confirmed per site)",
                         "Additional temperature or current sensors where the unit gives no reading", "Maintenance records in a spreadsheet or the work order register"],
        "capabilities": ["reportpilot"], "pilot": "One building, one floor or one group of cassette units, for one month of readings.", "sample": None,
    },
    {
        "slug": "engineering", "name": "Field Service & Billing", "full": "Work orders to invoice for service contractors", "group": "operations",
        "summary": "Work orders, technician assignment, inspection checklists, parts, completion evidence, customer acceptance, SLA and the queue of accepted work waiting to be invoiced.",
        "roles": ["Service coordinator", "Technician", "Customer approver", "Billing officer"],
        "problem": "Completed jobs wait for photos and signatures sent by chat, so billing is late and approved work is forgotten.",
        "note": "These modules and their demos cover field work and billing for a service contractor. They do not monitor AC units; "
                "Building AC Monitoring is a separate suite and is still a Concept.",
        "module_groups": [("Work execution", [
            m("Service Contracts & Rate Cards", "Scope, SLA hours and rates."), m("Client Assets & Maintenance Plans", "Assets by site with service frequency."),
            m("Work Orders", "Requests through completion with full history.", FD, DEMO_ENG),
            m("Technician Assignment", "Skill-based scheduling and hours."), m("Inspection Checklists", "Safety and functional checks with photos."),
            m("Work Order Parts", "Parts and lots used per job."),
            m("Completion Evidence & Customer Acceptance", "Evidence completeness and sign-off.", FD, DEMO_ENG),
            m("Billable Work Queue", "Accepted work not yet invoiced, by age and value, with invoice-draft export.", FD, DEMO_ENG),
            m("Service SLA", "Target versus actual completion.")])],
        "flows": ["Work order → assignment → checklist and parts → completion evidence → coordinator review → customer acceptance → billable queue → invoice → payment"],
        "reports": ["Completion-to-invoice days", "Unbilled approved work", "SLA achievement"],
        "controls": ["Invoice only after evidence and acceptance", "Parts cost traced to lots"],
        "ai_agent": "Checks a completion pack for missing items before review.", "agentic": "Builds invoice drafts for accepted work and queues them for billing review.",
        "channels": {"web": "Coordinator and billing", "mobile": "Technician evidence capture (PWA) after the first project", "whatsapp": "Customer acceptance link and reminders", "mcp": "Read work order status"},
        "integrations": ["Accounting AR", "Customer portal (later)", "Purchasing for parts"],
        "capabilities": ["servicetrack", "docuflow", "databridge"], "pilot": "One branch, one job type, one billing cycle.", "sample": "engineering",
    },
    {
        "slug": "commercial", "name": "Commercial", "full": "Sales pipeline to order", "group": "revenue-finance",
        "summary": "Customers, contacts, pipeline, quotations, sales orders and contract renewals linked to invoicing.",
        "roles": ["Account manager", "Sales manager", "Sales admin"],
        "problem": "Quotes and orders live in email, so finance invoices from partial information.",
        "module_groups": [("Sales", [m("Customers & Contacts", "Accounts with consent status."), m("Sales Pipeline", "Leads and opportunities by stage."),
                                     m("Sales Activities", "Calls, visits and next actions."), m("Quotations", "Discount approval and customer decision."),
                                     m("Sales Orders", "Approved orders with fulfilment status."), m("Contract Renewals", "Renewal dates and owners.")])],
        "flows": ["Lead → opportunity → quotation → approval → sales order → fulfilment → AR invoice"],
        "reports": ["Pipeline by stage", "Quote win rate", "Renewals due"],
        "controls": ["Discount thresholds need approval", "Contact consent respected"],
        "ai_agent": "Summarises an account's open quotes and orders.", "agentic": "Drafts a renewal reminder and a follow-up task; the account owner sends.",
        "channels": {"web": "Primary system", "mobile": "Activity logging", "whatsapp": "Customer follow-up from approved templates", "mcp": "Read pipeline for an approved AI host"},
        "integrations": ["Accounting AR", "Logistics fulfilment"], "capabilities": ["salespulse", "reportpilot"],
        "pilot": "Quotation-to-order approval for one product line.", "sample": "commercial",
    },
    {
        "slug": "finance", "name": "Finance", "full": "Treasury, budget and collections", "group": "revenue-finance",
        "summary": "Budgets versus actuals, cash position, cash forecast, payment proposals with dual control, collections and cash matching.",
        "roles": ["Finance manager", "Treasury officer", "Budget owner", "Collections officer"],
        "problem": "Cash position and collections are rebuilt weekly from bank downloads and aging reports.",
        "module_groups": [("Treasury & control", [
            m("Budget Lines & Budget vs Actual", "Approved, committed and actual by cost centre."), m("Cash Position", "Opening, events and closing by account."),
            m("Cash Forecast", "Expected receipts and payments."), m("Payment Proposals & Batches", "Dual control before execution."),
            m("Collections & Follow-ups", "Owners and next actions per overdue invoice.", FD, DEMO_ENG),
            m("Cash Matching & Exceptions", "Receipts matched to invoices, differences queued.", FD, DEMO_ENG),
            m("Treasury Accounts", "Accounts, signatories and purpose.")])],
        "flows": ["AR invoice → expected receipt → bank line → match or exception → collection follow-up → cash position"],
        "reports": ["Cash position", "Collections aging", "Budget variance"],
        "controls": ["Dual control on payments", "No payment execution by automation"],
        "ai_agent": "Explains budget variance from transaction detail.", "agentic": "Prepares a payment batch for two approvers; it never releases payment.",
        "channels": {"web": "Primary system", "mobile": "Approvals", "whatsapp": "Not used for bank data", "mcp": "Read cash and aging summaries"},
        "integrations": ["Bank statements", "Accounting", "Purchasing budgets"], "capabilities": ["finsight", "reportpilot", "databridge"],
        "pilot": "Collections and cash matching for one bank account.", "sample": "finance",
    },
    {
        "slug": "operations", "name": "Operations", "full": "Service operations and quality", "group": "operations",
        "summary": "Service requests, schedules, shift handovers, quality audits, incidents and CAPA.",
        "roles": ["Operations manager", "Shift lead", "Quality reviewer"],
        "problem": "Open issues are lost between shifts and corrective actions are not followed to closure.",
        "module_groups": [("Operations", [m("Service Requests", "Triage, priority and owner."), m("Service Schedules", "Planned versus actual."),
                                          m("Shift Handovers", "Open issues acknowledged by the next shift."), m("Quality Audits", "Checklists and rework."),
                                          m("Incidents", "Severity and containment."), m("CAPA Cases", "Root cause, action, verification.")])],
        "flows": ["Request → triage → schedule → execution → quality audit → incident/CAPA if needed → closure"],
        "reports": ["Backlog and ageing", "Incident trend", "CAPA overdue"], "controls": ["CAPA closure needs verification evidence"],
        "ai_agent": "Summarises a shift's open issues for handover.", "agentic": "Opens a CAPA draft from a high-severity incident for a manager to assign.",
        "channels": {"web": "Primary system", "mobile": "Shift handover and audits", "whatsapp": "Escalation alerts with links", "mcp": "Read backlog"},
        "integrations": ["Field service work orders"], "capabilities": ["servicetrack", "reportpilot"], "pilot": "Shift handover and CAPA for one site.", "sample": "operations",
    },
    {
        "slug": "document-license", "name": "Document & License", "full": "Controlled documents and permits", "group": "governance",
        "summary": "Document versions, signature requests, retention rules, access logs and licence renewals.",
        "roles": ["Document controller", "Approver", "Compliance officer"],
        "problem": "Permits expire unnoticed and nobody can show which version of a document was approved.",
        "module_groups": [("Documents", [m("Document Register & Versions", "Versioned records with approval."), m("Signature Requests", "Signers and verification."),
                                         m("Retention Rules", "Periods and disposal actions."), m("Access Log", "Who opened or changed what."),
                                         m("Licence & Permit Renewals", "Expiry, notice and submission status.")])],
        "flows": ["Draft → review → approval → signature → issue → retention → renewal or disposal"],
        "reports": ["Expiring licences", "Overdue reviews"], "controls": ["Access by group", "Immutable access log"],
        "ai_agent": "Finds the approved version of a document and its approver.", "agentic": "Opens renewal tasks 90 days before expiry.",
        "channels": {"web": "Primary system", "mobile": "Approval and signature", "whatsapp": "Renewal reminders", "mcp": "Search approved documents"},
        "integrations": ["E-signature providers (separate scope)"], "capabilities": ["docuflow"], "pilot": "Licence register with renewal reminders for one entity.", "sample": "document-license",
    },
    {
        "slug": "legal", "name": "Legal", "full": "Contracts and matters", "group": "governance",
        "summary": "Contract register, approvals, obligations, renewal tracker and legal matters with restricted access.",
        "roles": ["Legal counsel", "Business owner", "Contract administrator"],
        "problem": "Contract obligations and renewal notice dates are tracked in personal calendars.",
        "module_groups": [("Legal", [m("Contract Register", "Counterparty, type, term and signed version."), m("Contract Approvals", "Review and signature status."),
                                     m("Contract Obligations", "Due dates and completion evidence."), m("Renewal Tracker", "Notice dates and decisions."),
                                     m("Legal Matters", "Restricted matter records.")])],
        "flows": ["Request → draft → review → approval → signature → obligations → renewal decision"],
        "reports": ["Obligations due", "Renewals by quarter"], "controls": ["Matter confidentiality groups", "Legal decisions stay with counsel"],
        "ai_agent": "Lists obligations due for a contract with clause references.", "agentic": "Prepares a renewal brief for counsel; no legal decision is automated.",
        "channels": {"web": "Primary system", "mobile": "Approvals", "whatsapp": "Not used for legal content", "mcp": "Read contract metadata only"},
        "integrations": ["Document & License"], "capabilities": ["docuflow"], "pilot": "Contract register and renewal tracker.", "sample": "legal",
    },
    {
        "slug": "clinic", "name": "Clinic", "full": "Clinic administration", "group": "sector",
        "summary": "Patients (administrative data), appointments and queues, visit administration, billing, insurer claims and daily close.",
        "roles": ["Front desk", "Cashier", "Clinic manager", "Claims officer"],
        "problem": "Queues, cashier close and insurer claims are reconciled at the end of the day by hand.",
        "module_groups": [("Clinic administration", [m("Patient Registration", "Administrative records with consent."), m("Appointments & Queue", "Scheduling and check-in."),
                                                      m("Service Catalog", "Services and standard fees."), m("Billing & Cashier Close", "Daily close with variance."),
                                                      m("Insurer Claims & Reconciliation", "Billed versus paid by insurer."), m("Providers", "Availability by branch.")])],
        "flows": ["Appointment → check-in → visit administration → bill → payment or claim → daily close"],
        "reports": ["Daily close variance", "Claims outstanding"], "controls": ["Clinical notes out of scope for the initial line", "Patient data access by role"],
        "ai_agent": "Answers front-desk questions about schedules and fees.", "agentic": "Sends appointment reminders from approved templates.",
        "channels": {"web": "Primary system", "mobile": "Patient booking (later)", "whatsapp": "Appointment reminders without clinical content", "mcp": "Not offered for patient data"},
        "integrations": ["Pharmacy", "Insurer portals (separate scope)"], "capabilities": ["reportpilot"], "pilot": "One branch: scheduling and cashier close.", "sample": "clinic",
    },
    {
        "slug": "pharmacy", "name": "Pharmacy", "full": "Pharmacy stock and sales administration", "group": "sector",
        "summary": "Products, lots with expiry (FEFO), stock movements, counts, replenishment and sale review by a responsible professional.",
        "roles": ["Pharmacist in charge", "Stock clerk", "Cashier"],
        "problem": "Expired stock and count variances are found late because batches are not tracked per sale.",
        "module_groups": [("Pharmacy stock", [m("Product Master", "Units, storage class and reorder point."), m("Stock Lots & FEFO", "Batches with expiry and priority."),
                                               m("Stock Movements & Sales", "Issues linked to sales or visits."), m("Stock Counts", "Expected versus counted."),
                                               m("Expiry Alerts", "Units near expiry and disposition."), m("Replenishment Orders", "Orders to approved vendors."),
                                               m("Sale Review", "Professional verification where required.")])],
        "flows": ["Receipt by lot → shelf → sale (professional review where required) → movement → count → replenishment"],
        "reports": ["Near-expiry units", "Count variance by branch"], "controls": ["Dispensing decisions stay with the pharmacist", "Regulated transactions need separate scope"],
        "ai_agent": "Lists lots expiring in the next 90 days.", "agentic": "Drafts a replenishment order below reorder point for approval.",
        "channels": {"web": "Primary system", "mobile": "Stock counts", "whatsapp": "Not used for patient data", "mcp": "Read stock levels only"},
        "integrations": ["Clinic", "Purchasing"], "capabilities": ["stockiq"], "pilot": "Stock by batch and expiry for one branch.", "sample": "pharmacy",
    },
    {
        "slug": "education", "name": "Education", "full": "Student administration and fees", "group": "sector",
        "summary": "Programs, classes, applications and enrolments, attendance, assessments, certificates, fees and guardian messages.",
        "roles": ["Registrar", "Bursar", "Teacher", "Guardian"],
        "problem": "Fee payments and installments are matched manually and overdue balances per learner are unclear.",
        "module_groups": [("Student administration", [m("Programs & Classes", "Capacity and schedule."), m("Applications & Enrolments", "Admission to class placement."),
                                                       m("Student Attendance", "Daily attendance with corrections."), m("Assessments & Certificates", "Scores and issued certificates."),
                                                       m("Fee Invoices & Payments", "Installments and bank matching."), m("Guardian Messages", "Notices with delivery status."),
                                                       m("Teacher Assignments", "Classes per instructor.")])],
        "flows": ["Application → admission → enrolment → fee invoice → installment payment → bank match → overdue follow-up"],
        "reports": ["Outstanding fees per learner", "Attendance rate by class"], "controls": ["Learner data stays in authenticated accounts"],
        "ai_agent": "Answers guardian questions about schedules from published calendars.", "agentic": "Prepares overdue-fee reminders for the bursar to approve.",
        "channels": {"web": "Primary system", "mobile": "Guardian app (later)", "whatsapp": "Schedules and reminders, no grades or balances", "mcp": "Not offered for learner data"},
        "integrations": ["Bank statements", "Finance"], "capabilities": ["databridge", "reportpilot"], "pilot": "One campus, one term: fees to payment matching.", "sample": "education",
    },
    {
        "slug": "project-management", "name": "Project Management", "full": "Projects, timesheets and milestones", "group": "operations",
        "summary": "Projects, tasks, milestones and acceptance, resource allocation, timesheets, budgets, risks and change requests.",
        "roles": ["Project manager", "Sponsor", "Team member", "Billing officer"],
        "problem": "Milestones are accepted but not billed, and change requests alter scope without updating budgets.",
        "module_groups": [("Delivery", [m("Projects & Charters", "Intake, sponsor and baseline."), m("Tasks & Dependencies", "Workstreams and status."),
                                        m("Milestones & Acceptance", "Customer sign-off that triggers billing."), m("Resource Allocation", "Planned versus logged hours."),
                                        m("Timesheets", "Billable hours with approval."), m("Project Budgets", "Baseline, changes and actuals."),
                                        m("Risks", "Probability, impact and owner."), m("Change Requests", "Cost and schedule impact with sponsor decision.")])],
        "flows": ["Intake → charter → plan → timesheets → milestone acceptance → invoice trigger → budget update"],
        "reports": ["Budget burn", "Milestones accepted not billed", "Risk register"], "controls": ["Baseline changes need sponsor approval"],
        "ai_agent": "Summarises project status from tasks, risks and budget.", "agentic": "Drafts a change request from a scope email for the PM to complete.",
        "channels": {"web": "Primary system", "mobile": "Timesheets", "whatsapp": "Approval reminders", "mcp": "Read project status"},
        "integrations": ["Field service work orders", "Accounting AR"], "capabilities": ["reportpilot", "finsight"], "pilot": "Milestone-to-invoice for one project portfolio.", "sample": "project-management",
    },
    {
        "slug": "fnb", "name": "F&B", "full": "Food and beverage outlets", "group": "sector",
        "summary": "Menu and recipes, POS orders, kitchen tickets, ingredient stock and waste, food-safety checks, refunds and shift close.",
        "roles": ["Outlet manager", "Cashier", "Kitchen lead", "Finance"],
        "problem": "Ingredient usage and waste are not tied to sales, so margin per menu item is a guess.",
        "module_groups": [("Outlet", [m("Menu Items & Recipes", "Standard cost per item."), m("POS Orders", "Sales by outlet and item."),
                                      m("Kitchen Tickets", "Preparation times and handoff."), m("Ingredient Stock & Waste", "Lots, consumption and waste."),
                                      m("Food Safety Checks", "Allergen labels and storage."), m("Refunds", "Approval and settlement."),
                                      m("Shift Close & Outlet Daily Summary", "Cash, card and variance.")])],
        "flows": ["POS order → kitchen ticket → ingredient consumption → stock → shift close → daily summary"],
        "reports": ["Food cost by item", "Waste by outlet", "Cashier variance"], "controls": ["Refunds need approval"],
        "ai_agent": "Explains a day's food-cost variance.", "agentic": "Drafts ingredient orders from par levels for approval.",
        "channels": {"web": "Back office", "mobile": "Stock counts and checks", "whatsapp": "Daily summary to the owner", "mcp": "Read daily sales summary"},
        "integrations": ["POS export", "Purchasing"], "capabilities": ["stockiq", "salespulse"], "pilot": "Recipe costing and waste for one outlet.", "sample": "fnb",
    },
    {
        "slug": "fmcg", "name": "FMCG", "full": "Manufacturing and distribution", "group": "sector",
        "summary": "Demand plan, bill of materials, production orders, QC release, finished goods, distributor orders, distribution and return claims.",
        "roles": ["Planner", "Production supervisor", "QC reviewer", "Distributor manager"],
        "problem": "Production, QC release and distributor allocation are planned in separate spreadsheets.",
        "module_groups": [("Make & distribute", [m("Product Master & BOM", "Versions and standard cost."), m("Demand Plan", "Forecast by region and channel."),
                                                 m("Material Receipts", "Lots with inspection."), m("Production Orders", "Planned versus actual yield and scrap."),
                                                 m("QC Results & Release", "Release before distribution."), m("Finished Goods Balances", "Available and allocated units."),
                                                 m("Distributor Orders & Distribution", "Allocation, delivery and proof."), m("Return Claims", "Disposition and credit notes.")])],
        "flows": ["Demand plan → material PO → production → QC release → allocation → distributor delivery → invoice → returns"],
        "reports": ["Yield and scrap", "Fill rate by distributor"], "controls": ["No distribution before QC release"],
        "ai_agent": "Summarises yield loss by product.", "agentic": "Proposes allocation when supply is short for a planner to confirm.",
        "channels": {"web": "Primary system", "mobile": "QC and warehouse", "whatsapp": "Distributor order status", "mcp": "Read availability"},
        "integrations": ["Purchasing", "Logistics", "Accounting"], "capabilities": ["stockiq", "salespulse"], "pilot": "Production order to QC release for one line.", "sample": "fmcg",
    },
]

# --------------------------------------------------------------------------- capabilities
CAPABILITY_GROUPS = [("data-reporting", "Data & Reporting"), ("people-operations", "People & Operations"), ("business-workflows", "Business Workflows")]

CAPABILITIES = [
    {"slug": "databridge", "name": "Data Import & Validation", "tagline": "Bring spreadsheet and CSV data in, with checks before it is saved", "group": "data-reporting", "status": "Concept",
     "status_note": "The demo data on this site was prepared with an offline script, not with the import tool. The user-facing import tool is not built.",
     "does": "Upload Excel or CSV, map columns, validate, preview, commit with rollback, and keep mapping templates in the database.",
     "inputs": "Excel, CSV, SQL views, API exports", "outputs": "Validated tables, import history, error lists, data quality report",
     "suites": ["hris", "accounting", "finance", "education", "logistics"]},
    {"slug": "reportpilot", "name": "Monthly Reporting", "tagline": "Monthly management reports from checked figures, approved before they go out", "group": "data-reporting", "status": "Concept",
     "status_note": "Not built. The demos offer CSV export of tables only.",
     "does": "Turn validated data into scheduled PDF, PowerPoint and Excel management reports with approval and archived snapshots.",
     "inputs": "Validated tables, KPI definitions, templates", "outputs": "Monthly reports, execution logs, reproducible snapshots",
     "suites": ["hris", "accounting", "finance", "operations", "commercial", "building-ac-monitoring"]},
    {"slug": "finsight", "name": "Finance Dashboard", "tagline": "Cash, receivables, payables and budget against actual", "group": "data-reporting", "status": "Concept",
     "status_note": "Not built.", "does": "Budget versus actual by cost centre, versioned budgets, rolling forecast and what-if scenarios kept separate from actuals.",
     "inputs": "GL journals, budget lines, cost centres", "outputs": "Variance analysis, forecast, executive financial report", "suites": ["finance", "accounting", "project-management"]},
    {"slug": "workforce360", "name": "Workforce Analytics", "tagline": "Headcount, movements, turnover and the manpower plan", "group": "people-operations", "status": "Functional Demo",
     "status_note": "Headcount at any reporting date, movement, turnover, leave balances, organization, recruitment funnel and the monthly HR report run in the HRIS demo. Approved-versus-actual manpower planning is Concept.",
     "does": "Headcount and composition at any reporting date, hires and separations, turnover, tenure, and approved versus actual manpower.",
     "inputs": "Employee master, career history, org units", "outputs": "Executive dashboard, employee database, monthly workforce report", "suites": ["hris"], "demo": DEMO_HR},
    {"slug": "payflow", "name": "Payroll", "tagline": "Monthly pay calculation, checks and approval", "group": "people-operations", "status": "Concept",
     "status_note": "Not built. The HRIS demo shows a read-only payroll register with illustrative amounts; the calculation engine, period locking and reconciliation are not built. Payroll rules would come from a validated policy configuration, not hard-coded country rules.",
     "does": "Configurable components, proration, loans, maker-checker approval, reconciliation and period locking.",
     "inputs": "Compensation, attendance, loans", "outputs": "Payroll register, reconciliation, payroll report", "suites": ["hris", "finance"]},
    {"slug": "timeops", "name": "Attendance & Overtime", "tagline": "Punches, shifts and overtime turned into payroll input", "group": "people-operations", "status": "Concept",
     "status_note": "Not built. The HRIS demo shows read-only attendance and overtime registers; device-file consolidation and shift rules are not built.", "does": "Consolidate attendance files, map columns, apply shift, break and overtime rules including cross-midnight shifts.",
     "inputs": "Device exports, schedules, holiday calendars", "outputs": "Timesheets, exceptions, overtime cost", "suites": ["hris", "operations"]},
    {"slug": "docuflow", "name": "Documents & Approvals", "tagline": "Collect, check and approve supporting documents", "group": "business-workflows", "status": "Concept",
     "status_note": "Not built.", "does": "Bulk PDF intake, classification, completeness checklists, human verification, approvals and SLA tracking.",
     "inputs": "PDFs, scans, metadata", "outputs": "Verified document sets, archive, SLA report", "suites": ["document-license", "legal", "engineering", "tax", "purchasing"]},
    {"slug": "stockiq", "name": "Inventory", "tagline": "Stock value, reorder points and transfers between warehouses", "group": "business-workflows", "status": "Concept",
     "status_note": "Not built.", "does": "Multi-warehouse stock history, valuation, ageing, ABC analysis, reorder planning and count reconciliation.",
     "inputs": "Stock ledger, receipts, issues", "outputs": "Inventory report, reorder proposals", "suites": ["logistics", "pharmacy", "fmcg", "fnb"]},
    {"slug": "salespulse", "name": "Sales Dashboard", "tagline": "Targets, pipeline forecast and customer retention", "group": "business-workflows", "status": "Concept",
     "status_note": "Not built.", "does": "Target versus actual, pipeline funnel, product and regional performance, retention.",
     "inputs": "Orders, quotations, pipeline", "outputs": "Commercial performance report", "suites": ["commercial", "fmcg", "fnb"]},
    {"slug": "servicetrack", "name": "Field Service", "tagline": "Service tickets with response and fix-time targets", "group": "business-workflows", "status": "Concept",
     "status_note": "Not built. The engineering demo tracks billing stages, not SLA clocks.",
     "does": "Queues, SLA targets on business calendars with approved pauses, ageing, escalation and breach detection.",
     "inputs": "Tickets, work orders, calendars", "outputs": "Service level report", "suites": ["operations", "engineering"]},
]

# --------------------------------------------------------------------------- cross-cutting layers
LAYERS = [
    {"name": "Workflow", "status": "Functional Demo", "note": "Fixed stages run in both demos. A configurable workflow builder is Concept.",
     "desc": "Request, validation, role-based review, execution, exception handling, report and audit in one shared model."},
    {"name": "Automation", "status": "Functional Demo", "note": "Rule-based matching, import validation and monthly report generation run in the demos. Scheduled jobs are not built.",
     "desc": "Rule-based steps such as imports, matching, reminders and scheduled reports. Deterministic and auditable."},
    {"name": "AI Agent", "status": "Concept", "note": "Not built. No AI is called anywhere on this website.",
     "desc": "Answers questions and prepares drafts from approved sources, showing where each answer came from."},
    {"name": "Agentic AI", "status": "Concept", "note": "Not built.",
     "desc": "Orchestrates multi-step actions across tools within permissions, with preview, human approval for consequential actions, and a manual fallback."},
    {"name": "Mobile", "status": "Concept", "note": "Public site and demos are responsive. A PWA or native app follows validated field needs.",
     "desc": "Responsive web first; PWA or Android/iOS only where field work needs it."},
    {"name": "WhatsApp", "status": "Concept", "note": "Not integrated.",
     "desc": "Optional channel for simple requests, status, reminders and secure approval links. Sensitive data stays in the app."},
    {"name": "MCP", "status": "Concept", "note": "Requirements can be captured in a project inquiry. No MCP server is running.",
     "desc": "Model Context Protocol server that lets an approved external AI client use selected tools with tenant limits and audit."},
]

# --------------------------------------------------------------------------- services
# What a first paid project is, what the client receives, and what moves the price. No prices are published: they depend on these factors.
PILOT = {
    "scope": ["One workflow that is late or error-prone today, chosen with you", "One branch, entity or team, and one business cycle (usually a month)",
              "Your real data, imported from the files and systems you already use", "Two named owners on your side: one from operations, one from finance or HR"],
    "deliverables": ["A baseline: how long the workflow takes today, measured on your samples", "A working application for that process, used by your team during the first project",
                     "Import templates, validation rules and the exception queue, documented", "A comparison against the baseline and a written recommendation: extend, change or stop",
                     "Source code, data export and a rollback plan"],
    "cost_factors": ["How many data sources must be imported or connected", "How many approval steps and user roles the workflow has",
                     "Where it runs: our hosting, your cloud account or your server", "Reports and exports needed (PDF, Excel, PowerPoint, accounting import)",
                     "Data quality of the source files, and how much cleaning they need"],
}

SERVICES = [
    {"slug": "workflow-discovery-paid-pilot", "name": "Process Review and First Project", "problem": "You know a process is slow but not which step loses the time or money.",
     "input": "Anonymised samples of one delayed transaction, current files, the people involved.", "solution": "Map the handoff, agree a baseline, run one workflow for one branch and one cycle.",
     "deliverable": "Baseline measurements, a working first version, and a go/no-go comparison.", "solutions": ["engineering-support-services", "accounting-tax-automation"]},
    {"slug": "custom-web-applications-modular-erp", "name": "Custom Web Applications and Modular ERP", "problem": "Off-the-shelf software forces your process to change, or a spreadsheet has become a system.",
     "input": "Process maps, current files, roles and approval rules.", "solution": "Build the modules you need on a shared core: users, roles, audit, imports, reports.",
     "deliverable": "Deployed web application with documentation and tests.", "solutions": []},
    {"slug": "process-approval-automation", "name": "Business Process and Approval Automation", "problem": "Approvals happen in chat and nobody can show who approved what.",
     "input": "Approval matrix, thresholds, request forms.", "solution": "Configurable request and approval flows with notifications and audit trail.",
     "deliverable": "Working approval flows and an audit report.", "solutions": []},
    {"slug": "excel-to-web-migration", "name": "Excel-to-Web, Data Consolidation, and Migration", "problem": "Several spreadsheets hold the same data with different values.",
     "input": "The spreadsheets, their owners, and the decisions they support.", "solution": "Consolidate, validate and migrate into a database with mapping templates.",
     "deliverable": "Clean data model, import history, data-quality report.", "solutions": []},
    {"slug": "system-integration", "name": "Integration with Existing Systems", "problem": "Your accounting, ERP or HRIS works, but data is retyped between systems.",
     "input": "Export formats or API access, field mapping, owners.", "solution": "File-based integration first, API integration once the mapping is stable.",
     "deliverable": "Scheduled or on-demand transfers with error handling and logs.", "solutions": ["accounting-tax-automation"]},
    {"slug": "dashboards-business-intelligence", "name": "Custom Dashboards and Business Intelligence", "problem": "Management sees numbers that cannot be traced to source.",
     "input": "KPI definitions, source data, reporting periods.", "solution": "Dashboards built for the decision they support: executive, operational or analytical.",
     "deliverable": "Dashboard with documented metric definitions and drill-down.", "solutions": []},
    {"slug": "monthly-report-automation", "name": "Monthly Report Automation", "problem": "The same monthly report takes days of copying and pasting.",
     "input": "Last three reports, the source files, distribution list.", "solution": "Validated pipeline from source to PDF, PowerPoint or Excel, with review before sending.",
     "deliverable": "Report templates, schedule, archived snapshots.", "solutions": []},
    {"slug": "document-evidence-management", "name": "Document Processing and Evidence Management", "problem": "Supporting documents are missing when an invoice, claim or audit needs them.",
     "input": "Document types, checklists, retention rules.", "solution": "Intake, completeness checks, human verification and archive linked to transactions.",
     "deliverable": "Evidence register linked to each transaction.", "solutions": ["accounting-tax-automation"]},
    {"slug": "implementation-training", "name": "System Implementation, Configuration, and Training", "problem": "A system was bought but the team still works around it.",
     "input": "Current configuration, user roles, pain points.", "solution": "Configure, migrate opening data, train by role, and support go-live.",
     "deliverable": "Configured system, training materials, go-live checklist.", "solutions": []},
    {"slug": "maintenance-hosting-support", "name": "Maintenance, Managed Hosting, and Support", "problem": "Software needs updates, backups and someone to call.",
     "input": "Deployed application and agreed service levels.", "solution": "Maintenance and support for applications SQUBECK builds. Managed hosting is offered only after backup, monitoring and tenant controls are in place for that client.",
     "deliverable": "Support agreement, update log, backup checks.", "solutions": [], "availability": "Scoped per client"},
]

PROCESS = [
    ("Discovery", "Trace one delayed transaction with anonymised samples. Agree who owns it and how to measure it."),
    ("Requirements", "Write down roles, rules, inputs, outputs and acceptance tests in plain language."),
    ("Design", "Screens and data model reviewed with the people who will use them."),
    ("Development", "Small working slices on a shared core, demonstrated every week or two."),
    ("Testing", "Automated tests for calculations and permissions, plus acceptance tests with your team."),
    ("Deployment", "Staging first, then production with backups and a rollback plan."),
    ("Support", "Fixes, small changes and monitoring under an agreed service level."),
]

# --------------------------------------------------------------------------- portfolio
# Portfolio filters are business areas only (owner review, 21 Dec 2026): a buyer looks for their own department, not a technology.
PORTFOLIO_CATEGORIES = ["HR", "Finance", "Operations", "Sales & distribution", "Healthcare", "Education", "Data & reporting", "SQUBECK products"]
# Old filter links keep working: /portfolio?category=<old> opens the matching business area.
CATEGORY_ALIASES = {"Human Capital Information System": "HR", "Events": "HR", "ERP": "Finance", "Dashboard": "Data & reporting", "SaaS": "SQUBECK products",
                    "Company Website": "SQUBECK products", "E-Commerce": "Sales & distribution"}

PROJECTS = [
    {
        "slug": "work-order-to-cash-reconciliation", "short": "Job billing & payments",
        "title": "From completed field work to a matched payment",
        "subtitle": "Work order, evidence, invoice and bank matching in one traceable flow",
        "type": "Independent Demo", "year": 2026, "categories": ["Finance", "ERP", "Dashboard"],
        "suites": ["engineering", "accounting", "finance", "tax"], "lines": ["accounting-tax-automation"],
        "capabilities": [], "demo": True, "image": "/static/img/screens/work-order-to-cash.png",
        "problem": "A maintenance contractor finishes jobs on time but invoices days or weeks later, because completion photos and customer sign-off arrive by chat. When payments come in, customers deduct bank charges or withholding, and finance matches lines by hand.",
        "built": [
            "Work order register with stage, evidence and acceptance status for 5,000 example jobs.",
            "Billable work queue that ages accepted work not yet invoiced and totals its value.",
            "Invoice-to-bank matching that proposes candidates for unreferenced receipts by customer, amount and date.",
            "Exception queue for short payments, partial payments and missing withholding evidence, with a reviewer decision.",
            "Trace view showing one job from request to cash on a single timeline.",
            "Export of invoice drafts as an accounting-import CSV (labour and parts lines), limited to work that is ready to bill.",
            "Monthly management report: frozen snapshot, factual summary, approval, PDF, Excel and PowerPoint.",
        ],
        "constraints": "Sample data only. Reviewer decisions are kept in your browser session and reset when you click Reset. No accounting system is connected; invoice export is shown as a file, not posted to a ledger. Withholding uses a 2% sample rate to illustrate evidence tracking, not a tax rule.",
        "role": "SQUBECK designed the data model, the matching rules, the interface and the tests.",
        "tech": ["FastAPI", "SQLite (read-only demo store)", "Chart.js", "Vanilla JavaScript", "pytest"],
        "outcome": "Not a client project, so there are no business results to report. The demo shows the measurements a first project would track: median days from completion to invoice, value of approved work not billed, and open payment exceptions.",
    },
    {
        "slug": "human-resources-information-system", "short": "HRIS",
        "title": "Human Resources Information System",
        "subtitle": "Core HR, attendance and overtime, payroll, claims, training and events, talent, recruitment and HR reports in one system with effective-dated history",
        "type": "Independent Demo", "year": 2026, "categories": ["Human Capital Information System", "Dashboard", "SaaS"],
        "suites": ["hris"], "lines": [], "capabilities": ["workforce360", "reportpilot"], "demo": True,
        "image": "/static/img/screens/hris.png",
        "problem": "HR teams keep a current employee list, so last quarter's headcount changes every time someone is updated. Attendance, leave, overtime, payroll inputs, claims and training sit in separate files, and leave balances are audited by hand once a year.",
        "built": [
            "Module structure modelled on established HRIS products: Core HR, Time Management, Payroll, Claims & Loans, Talent, Recruitment and Reports.",
            "Employee profile combining employment, 5-year leave history, attendance, payroll, training, claims, loans, performance and career movements.",
            "Organization view by group and department with tenure, permanent share and open vacancies.",
            "Attendance and payroll by period, overtime and leave requests with approval status, claims and loans, performance ratings, training and a recruitment funnel.",
            "Annual leave audit (5 years) as a landscape audit register with finding codes, plus a monthly HR report; both with approval and PDF, Excel and PowerPoint.",
            "Headcount, hires, separations and annualised turnover recalculated for any reporting date.",
            "Breakdown by group, department, location and employment type.",
            "Monthly movement chart for the 24 months before the reporting date.",
            "Searchable employee directory with server-side pagination.",
            "Annual leave balances with carry-forward days at risk of expiry.",
            "Monthly HR report with approval and PDF, Excel and PowerPoint downloads.",
        ],
        "constraints": "5,000 example employees. Personal identifiers, birth dates, bank and medical fields from the source workbook are excluded from the demo. Payroll uses illustrative grade-based amounts in USD, not any country's statutory rules. "
                       "What you can try: submit a request as an employee, then return, verify, reject or approve it in the HR desk, switching between the "
                       "HR administrator and HR manager roles (a switch in the demo, not a sign-in). The server runs the checks and refuses a step the rules do not allow, "
                       "but the request, its status and the audit trail are kept only in your browser tab and are cleared by Reset or when the tab closes. "
                       "You can also generate and approve a monthly HR report or the leave audit; that version is kept on the server for your browser only, for up to 24 hours. "
                       "Employee records, leave balances, attendance and payroll figures never change.",
        "role": "SQUBECK designed the effective-date logic, the dashboard and the tests.",
        "tech": ["FastAPI", "SQLite (read-only demo store)", "Chart.js", "Vanilla JavaScript", "pytest"],
        "outcome": "Not a client project, so there are no business results to report.",
    },
]


FOUNDER = {
    "name": "Hendri",
    "bio": ("SQUBECK was founded by Hendri, whose background is in human capital data: HR data management, employee benefit "
            "administration, and analytical reports and presentations prepared for executive management. He designs and builds "
            "SQUBECK's software himself."),
}

PROJECTS.append({
    "slug": "databridge-excel-import", "short": "Data import & validation",
    "title": "Messy spreadsheet in, validated records out, with rollback",
    "subtitle": "Upload, header detection, column mapping, validation, commit and rollback for Excel and CSV files",
    "type": "Independent Demo", "year": 2026, "categories": ["ERP", "SaaS"],
    "suites": ["engineering", "hris"], "lines": [], "capabilities": ["databridge"], "demo": True,
    "image": "/static/img/screens/databridge-import.png",
    "problem": "Every system migration and monthly report starts with someone else's spreadsheet: a title row above the headers, local column names, dates in three formats, amounts with currency symbols, duplicate IDs and the odd formula. Teams fix these by hand, and nobody can undo a bad import.",
    "built": [
        "Upload of .csv and .xlsx (2 MB, 5,000 rows) with automatic header-row detection and a manual override.",
        "Column mapping suggested from names and synonyms (including Indonesian HR headers such as NIK and Tanggal Masuk), editable in the browser and savable as a template.",
        "Type conversion for dates (ISO, DD/MM/YYYY, Excel serials) and amounts (USD and Rupiah formats), allowed-value checks with aliases, duplicate and cross-import key checks, formula detection.",
        "Validation report with a defined quality score (valid rows / total rows) and errors by field and row.",
        "Commit of valid rows in one transaction, import history, and rollback that removes exactly the rows of that import.",
        "Bank statement target: an internet-banking export (Indonesian headers, title rows, debit lines) becomes receipts that the job billing demo ranks against open invoices.",
    ],
    "constraints": "Public demo: imports belong to an anonymous browser session and are deleted after 24 hours. Three target schemas (work orders, employee master, bank statement). Three deliberately messy sample files are provided; do not upload real personal or client data.",
    "role": "SQUBECK designed the import engine, validation rules, interface and tests.",
    "tech": ["FastAPI", "PostgreSQL / SQLite", "openpyxl", "D3.js", "Vanilla JavaScript", "pytest"],
    "outcome": "Not a client project, so there are no business results to report. On the bundled work-order sample the validator flags 6 of 60 rows (quality score 90%), each with a row number and reason.",
})
PROJECTS.extend([
    {
        "slug": "distributor-ordering-portal", "short": "Distributor ordering",
        "title": "Distributor ordering",
        "subtitle": "Distributors order everyday goods by the case, and the supplier's rules are checked before the order goes in",
        "type": "Independent Demo", "year": 2026, "categories": ["E-Commerce", "ERP"],
        "suites": ["fmcg", "commercial"], "lines": [], "capabilities": [], "demo": True,
        "image": "/static/img/screens/distributor-ordering-portal.png",
        "problem": "FMCG distributors send orders by chat or spreadsheet. Sales admins re-key them, then find out later that quantities break case sizes, stock is short or the distributor is over its credit limit.",
        "built": [
            "Catalogue of 48 example products in four categories (drinks, food, personal care, home care), priced in rupiah per unit and per case, with search and sorting.",
            "Six example distributors in different cities, each with its own credit limit, open orders and delivery lead time, and a reorder shortcut for their usual products.",
            "Ordering in whole cases, with a cart bar that stays at the bottom of a phone screen.",
            "Server-side order check: case multiples, available stock, volume discount (1.5% from IDR 25 million, 3% from IDR 60 million) and credit limit including open orders.",
            "Slide-to-confirm order placement and an order history that combines placed orders with the distributor's past orders.",
        ],
        "constraints": "Example catalogue, prices and distributors in one market (Indonesia, IDR). Orders are not real transactions: the cart and placed orders stay in your browser tab, and nothing is shipped, invoiced or stored on the server. Prices and discount thresholds are illustrative.",
        "role": "SQUBECK designed the order rules, the interface and the tests.",
        "tech": ["FastAPI", "Vanilla JavaScript", "pytest"],
        "outcome": "Not a client project, so there are no business results to report. A first project would measure orders rejected before entry, re-keying time and credit-limit breaches caught before dispatch.",
    },
    {
        "slug": "training-and-events-hub", "short": "Training & events",
        "title": "Training and company events with seats, tickets and check-in",
        "subtitle": "Session calendar, registration, waitlist, ticket check-in and attendance rates",
        "type": "Independent Demo", "year": 2026, "categories": ["Events", "Human Capital Information System"],
        "suites": ["hris", "education"], "lines": [], "capabilities": [], "demo": True,
        "image": "/static/img/screens/training-and-events-hub.png",
        "problem": "HR and learning teams announce trainings and town halls by email, collect names in a spreadsheet, and count attendance on paper. Nobody knows how many seats are left or who actually came.",
        "built": [
            "Calendar of 48 example sessions (classroom, webinar, workshop, town hall, offsite) with live seat counts and fill bars.",
            "Registration with ticket codes, waitlist when a session is full, and cancellation with undo.",
            "Check-in desk that validates a ticket code, refuses waitlisted or already-used tickets, and lists attendees.",
            "Past sessions with registered versus checked-in counts and attendance rate by session type.",
        ],
        "constraints": "Example sessions. Registrations and check-ins stay in your browser tab; no emails are sent and no personal data is stored. QR scanning is represented by typing the ticket code.",
        "role": "SQUBECK designed the flow, the interface and the tests.",
        "tech": ["FastAPI", "SQLite (read-only demo store)", "D3.js", "Vanilla JavaScript", "pytest"],
        "outcome": "Not a client project, so there are no business results to report. A first project would measure no-show rate, seats filled per session and time spent compiling attendance.",
    },
    {
        "slug": "squbeck-company-website", "short": "Company website",
        "title": "SQUBECK company website with built-in demos and lead intake",
        "subtitle": "Server-rendered business website with solution catalogue, portfolio, project description form and admin inbox",
        "type": "Own Product", "year": 2026, "categories": ["Company Website", "SaaS"],
        "suites": [], "lines": [], "capabilities": ["databridge", "reportpilot"], "demo": False,
        "image": "/static/img/screens/squbeck-company-website.png",
        "problem": "A new software studio needs a website that proves its work instead of describing it: buyers should be able to open real demos, see what is built and what is only planned, and send a structured brief.",
        "built": [
            f"Solutions catalogue of {len(SUITES)} suites and {len(CAPABILITIES)} capabilities with honest delivery statuses, generated from one content source.",
            "Portfolio limited to real, runnable work; every demo opens inside the site.",
            "Contact form and an 8-step project description form that produces a PDF brief, including AI-access (MCP) options with human approval for write actions.",
            "Admin inbox with search, status changes, notes, audit log and CSV export.",
            "Security: signed sessions, scrypt passwords, CSRF and origin checks, rate limits, strict Content Security Policy with no inline scripts.",
            "Search across pages, suites and modules; responsive layout tested at four widths.",
        ],
        "constraints": "This website is SQUBECK's own product, not client work. Photos are original renders. The production deployment is described in the repository; it is not claimed as live until the production URL has been tested.",
        "role": "SQUBECK designed, wrote and tested the whole site.",
        "tech": ["FastAPI", "Jinja2", "PostgreSQL / SQLite", "SQLAlchemy + Alembic", "D3.js", "ReportLab", "Playwright", "pytest"],
        "outcome": "You are using it. Results such as enquiries received will be reported only once there are real numbers.",
    },
])

# --------------------------------------------------------------------------- Phase 5 demos (sector expansion; synthetic data, not validated with a buyer)
PROJECTS.extend([
    {
        "slug": "attendance-and-overtime-engine", "short": "Attendance & overtime",
        "title": "Attendance and overtime engine for shift and office staff",
        "subtitle": "Raw punches from different terminals become timecards, exceptions and payroll input under editable shift rules",
        "type": "Independent Demo", "year": 2026, "categories": ["Human Capital Information System", "SaaS"],
        "suites": ["hris"], "lines": [], "capabilities": ["timeops"], "demo": True,
        "image": "/static/img/screens/attendance-and-overtime-engine.png",
        "problem": "Plants and branches run different attendance terminals. HR exports each one, fixes night shifts and double punches in a spreadsheet, and argues with supervisors about overtime nobody approved, every pay period.",
        "built": [
            "Consolidation of 4,000 raw punches from two fingerprint terminals and one face terminal, with device users linked to employees and unknown users flagged.",
            "Shift rules that HR can change: grace periods, duplicate-punch window, minimum overtime, rounding, approval requirement and unpaid break; every figure is recalculated on the server.",
            "Night shifts that end the next morning stay one shift; the terminals' in/out key is ignored because staff press it wrongly.",
            "Exception queue (missing punch, absence, late arrival, early leave, overtime without approval, unlinked device user) with corrections that are applied on recalculation and can be undone.",
            "Daily timecard per employee next to the raw punches it came from, and a payroll input file per employee.",
        ],
        "constraints": "Example punches for 180 employees from the HRIS demo over one two-week pay period. Corrections stay in your browser tab. Overtime multipliers and pay calculation are out of scope here; they run in the payroll demo.",
        "role": "SQUBECK designed the rules engine, the interface and the tests.",
        "tech": ["FastAPI", "Python rules engine", "SQLite (read-only demo store)", "D3.js", "Vanilla JavaScript", "pytest"],
        "outcome": "Not a client project, so there are no business results to report. A first project would measure hours spent preparing attendance per pay period and unapproved overtime caught before payroll.",
    },
    {
        "slug": "school-fee-collection", "short": "School fees",
        "title": "School fee collection with virtual accounts and guardian reminders",
        "subtitle": "Invoices per student, oldest-first payment allocation, unidentified payments and escalating reminders",
        "type": "Independent Demo", "year": 2026, "categories": ["Education", "Finance"],
        "suites": ["education", "finance"], "lines": ["education"], "capabilities": [], "demo": True,
        "image": "/static/img/screens/school-fee-collection.png",
        "problem": "School bursars match bank transfers to students by hand. Families pay several months at once, pay part of a bill, or pay to an old account number, so nobody can say quickly who is in arrears and by how much.",
        "built": [
            "1,600 example students on two campuses from kindergarten to grade 12, with scholarship and sibling discounts.",
            "Monthly tuition and one-off fees as invoices; each family pays to its own virtual account and payments settle the oldest open invoice first, with credit for advance payments.",
            "Unidentified payments (closed or mistyped account) ranked against students by guardian name and open balances; finance assigns them and can undo.",
            "Arrears list with reminder stage by days overdue, and reminder drafts in English and Bahasa Indonesia; the demo never sends messages.",
            "Student statement with every invoice, payment and balance.",
        ],
        "constraints": "Example students, guardians and payments; amounts in USD. No birth dates, contact details or grades. Assignments and the reminder log stay in your browser tab.",
        "role": "SQUBECK designed the allocation rules, the interface and the tests.",
        "tech": ["FastAPI", "SQLite (read-only demo store)", "D3.js", "Vanilla JavaScript", "pytest"],
        "outcome": "Not a client project, so there are no business results to report. A first project would measure hours to reconcile fee payments per month, unidentified payments and the share of families paying by the due date.",
    },
    {
        "slug": "clinic-and-pharmacy-operations", "short": "Clinic & pharmacy",
        "title": "Clinic and pharmacy operations: claims, expiry and replenishment",
        "subtitle": "Appointments, insurer claims with rejection reasons, lot expiry, first-expiry-first-out picking and reorder proposals",
        "type": "Independent Demo", "year": 2026, "categories": ["Healthcare", "ERP"],
        "suites": ["clinic", "pharmacy"], "lines": ["health-services-pharmacy"], "capabilities": [], "demo": True,
        "image": "/static/img/screens/clinic-and-pharmacy-operations.png",
        "problem": "Small clinic groups lose money in the back office: insurer claims rejected for missing referrals, medicines expiring on the shelf, and orders placed by feel rather than by usage.",
        "built": [
            "Appointments for three branches with no-show rate, waiting time and the next two weeks' bookings; patients appear only as pseudonymous references.",
            "Billing and insurer/corporate claims with status, approved amount, days to pay and money lost by rejection reason.",
            "Pharmacy lots by bin and expiry, with expired and quarantined stock separated from what can be dispensed.",
            "First-expiry-first-out pick list that skips expired, quarantined and short-dated lots and reports shortages.",
            "Reorder proposal from 30-day usage, vendor lead time, safety stock and open purchase orders, rounded to pack sizes.",
        ],
        "constraints": "Administrative data only: no patient names, diagnoses, clinical notes or prescribing logic. Medicine names are generic examples; nothing here is clinical guidance. Sample data, read-only.",
        "role": "SQUBECK designed the stock rules, the interface and the tests.",
        "tech": ["FastAPI", "SQLite (read-only demo store)", "D3.js", "Vanilla JavaScript", "pytest"],
        "outcome": "Not a client project, so there are no business results to report. A first project would measure rejected claim value, expired stock written off and stock-outs per month.",
    },
    {
        "slug": "finance-cash-and-budget-insight", "short": "Cash & budget dashboard",
        "title": "Cash position, 13-week forecast and budget control",
        "subtitle": "Bank balances, scenario forecast, receivables and payables aging, budget vs actual and month-end close",
        "type": "Independent Demo", "year": 2026, "categories": ["Finance", "Dashboard"],
        "suites": ["finance", "accounting"], "lines": ["accounting-tax-automation"], "capabilities": ["finsight"], "demo": True,
        "image": "/static/img/screens/finance-cash-and-budget-insight.png",
        "problem": "Finance managers rebuild the cash forecast in a spreadsheet every week, from bank balances, aging reports and the payroll calendar, and still cannot answer quickly what happens if a large customer pays a month late.",
        "built": [
            "Daily closing balances for four bank accounts with the Friday trend and balance by account.",
            "13-week forecast from open invoices (each customer's usual delay), open bills, payroll and tax dates and the recent run-rate, with sliders for late collections, deferred payments and a minimum-cash threshold.",
            "Receivables and payables aging with days past due and cost centers.",
            "Budget vs actual per cost center and account, with overspends flagged and open commitments deducted from what is left.",
            "Month-end close checklist with owner, due workday, evidence reference and status.",
        ],
        "constraints": "One example company; balances, ledgers and budgets are generated. Bank names identify account types only. Read-only; scenario settings are not stored.",
        "role": "SQUBECK designed the forecast logic, the interface and the tests.",
        "tech": ["FastAPI", "SQLite (read-only demo store)", "D3.js", "Vanilla JavaScript", "pytest"],
        "outcome": "Not a client project, so there are no business results to report. A first project would measure time to produce the weekly cash forecast and its error against actual balances.",
    },
])
GALLERIES_P5 = {
    "attendance-and-overtime-engine": [("overview", "Pay period overview after the shift rules"), ("exceptions", "Exception queue with corrections"),
        ("timecard", "Daily timecard next to the raw punches"), ("rules", "Editable shift rules")],
    "school-fee-collection": [("overview", "Collection overview by month and level"), ("unidentified", "Unidentified payments with ranked candidates"),
        ("arrears", "Arrears with reminder stages"), ("students", "Students with balances")],
    "clinic-and-pharmacy-operations": [("appointments", "Appointments across three branches"), ("billing", "Insurer claims and rejection reasons"),
        ("stock", "Pharmacy lots by expiry"), ("reorder", "Reorder proposal")],
    "finance-cash-and-budget-insight": [("overview", "Cash position and trend"), ("forecast", "13-week forecast with scenario sliders"),
        ("budget", "Budget vs actual by cost center"), ("receivables", "Receivables aging")],
}

# Module statuses backed by the Phase 5 demos (evidence = the demo view that runs it)
_P5_MODULES = {
    "hris": {"Organization Structure": "/portfolio/human-resources-information-system/demo#organization",
             "Shift Group & Schedule": "/portfolio/attendance-and-overtime-engine/demo#rules",
             "Attendance Upload & Edit": "/portfolio/attendance-and-overtime-engine/demo#exceptions",
             "Attendance, Overtime & Status Reports": "/portfolio/attendance-and-overtime-engine/demo#employees",
             "Performance Report": "/portfolio/human-resources-information-system/demo#performance",
             "Training Report": "/portfolio/human-resources-information-system/demo#training",
             "Recruitment Report": "/portfolio/human-resources-information-system/demo#recruitment"},
    "finance": {"Budget Lines & Budget vs Actual": "/portfolio/finance-cash-and-budget-insight/demo#budget",
                "Cash Position": "/portfolio/finance-cash-and-budget-insight/demo#overview",
                "Cash Forecast": "/portfolio/finance-cash-and-budget-insight/demo#forecast"},
    "accounting": {"AP Bills & Aging": "/portfolio/finance-cash-and-budget-insight/demo#payables"},
    "clinic": {"Insurer Claims & Reconciliation": "/portfolio/clinic-and-pharmacy-operations/demo#billing"},
    "pharmacy": {"Stock Lots & FEFO": "/portfolio/clinic-and-pharmacy-operations/demo#dispense",
                 "Expiry Alerts": "/portfolio/clinic-and-pharmacy-operations/demo#stock"},
    "education": {"Fee Invoices & Payments": "/portfolio/school-fee-collection/demo#invoices"},
}
for _s in SUITES:
    for _, _mods in _s["module_groups"]:
        for _m in _mods:
            _ev = _P5_MODULES.get(_s["slug"], {}).get(_m["name"])
            if _ev:
                _m["status"], _m["evidence"] = FD, _ev

for _line in BUSINESS_LINES:
    if _line["slug"] == "education":
        _line.update(status=FD, demo="/portfolio/school-fee-collection/demo",
                     status_note="Fee invoices, virtual-account payment allocation, unidentified payments and arrears reminders run in the school fee demo on sample data. Registration, attendance and grades are Concept; not yet validated with a school.")
    if _line["slug"] == "health-services-pharmacy":
        _line.update(status=FD, demo="/portfolio/clinic-and-pharmacy-operations/demo",
                     status_note="Insurer claim tracking, pharmacy expiry, first-expiry-first-out picking and reorder proposals run in the clinic and pharmacy demo on administrative sample data. Patient registration, cashier close and anything clinical are out of scope; not yet validated with a clinic.")

# --------------------------------------------------------------------------- Phase 6 demos (additional applications; synthetic data, not validated with a buyer)
def _p6(slug, short, title, subtitle, cats, suites, caps, problem, built, constraints, outcome, tech=None):
    return {"slug": slug, "short": short, "title": title, "subtitle": subtitle, "type": "Independent Demo", "year": 2026, "categories": cats,
            "suites": suites, "lines": [], "capabilities": caps, "demo": True, "image": f"/static/img/screens/{slug}.png", "problem": problem, "built": built,
            "constraints": constraints, "role": "SQUBECK designed the rules, the interface and the tests.",
            "tech": tech or ["FastAPI", "Python rules engine", "SQLite (read-only demo store)", "D3.js", "Vanilla JavaScript", "pytest"], "outcome": outcome}


PROJECTS.extend([
    _p6("payroll-calculation-and-approval", "Payroll & approvals", "Payroll calculation with maker-checker approval",
        "Pay components, proration, overtime from the attendance module, loans, checks, signed approval, bank file and payslips",
        ["Human Capital Information System", "Finance"], ["hris", "finance"], ["payflow", "timeops"],
        "Payroll is rebuilt in a spreadsheet every month from attendance, overtime and loan files. Mid-month joiners are prorated by hand, nobody compares the result with last month, and the bank file can still be changed after the manager has signed.",
        ["Register for 180 employees: base pay, transport, shift and meal allowances, overtime from the approved attendance timecards, social security, withholding and loan installments.",
         "Proration for joiners and leavers by calendar or working days; overtime with first-hour and following-hour multipliers and rest-day rates.",
         "Checks before approval: missing bank account (blocking, can be held), zero or negative net, loan installment too high, net pay change above a threshold versus August.",
         "Maker-checker approval: the server signs the exact register; any later change to policy, holds or inputs voids the approval.",
         "Release only after approval: bank transfer file that reconciles to the register, payslips as PDF, and a cost summary per department with the employer's share."],
        "Example pay data in USD. Every rate (overtime, social security, withholding table) is an illustrative default, not a statement of any country's law; a client's validated policy replaces it. Approvals stay in your browser tab.",
        "Not a client project, so there are no business results to report. A first project would measure payroll preparation time, corrections after payment and differences between register and bank file.",
        ["FastAPI", "Python payroll engine", "HMAC-signed approvals", "ReportLab", "SQLite (read-only demo store)", "D3.js", "pytest"]),
    _p6("field-service-sla-tracking", "Field service desk", "Field service desk with SLA clocks, escalation and dispatch",
        "Business-hours SLA clocks with customer pauses, at-risk and breach escalation, dispatch suggestions and monthly compliance",
        ["ERP", "Dashboard"], ["operations", "engineering"], ["servicetrack"],
        "Facility-maintenance teams promise response and resolution times per contract, then measure them in calendar hours, forget the time spent waiting for the customer, and learn about a breach only when the customer complains.",
        ["Open queue of tickets for 25 customer sites with live response and resolution clocks per priority and contract tier.",
         "Clocks on a configurable business calendar (hours, Saturday, 24x7 for P1) that stop while the ticket waits for the customer.",
         "At-risk and breach states with escalation levels (team lead, service manager, account manager).",
         "Dispatch suggestions for new tickets by skill, home area and current workload; the coordinator assigns and can undo.",
         "September compliance by priority, contract tier and skill, with response and resolution hours against target."],
        "Example tickets, sites and technicians; 'now' is fixed at 30 September 2026, 15:00. Calendar settings and assignments stay in your browser tab.",
        "Not a client project, so there are no business results to report. A first project would measure SLA compliance, breaches caught before they happen and time from call to dispatch."),
    _p6("multi-warehouse-inventory-planning", "Inventory planning", "Multi-warehouse inventory planning: ABC/XYZ, reorder points and transfers",
        "FIFO valuation and ageing, demand-based safety stock, transfers between warehouses before purchasing, cycle-count reconciliation",
        ["ERP", "Dashboard"], ["logistics", "fmcg"], ["stockiq"],
        "Distributors with several warehouses reorder by feel: one DC runs out while another holds months of the same product, old stock is found at year-end, and count differences are adjusted without anyone asking why.",
        ["Stock position for 150 SKUs in three distribution centers, valued from FIFO receipt layers, with weeks of cover and dead stock.",
         "ABC (consumption value) by XYZ (demand variability) matrix with adjustable thresholds.",
         "Safety stock, reorder point and maximum per SKU and DC from 26 weeks of demand, lead time, review period and service level.",
         "Transfers from DCs above their maximum to DCs below their reorder point, before any purchase is proposed.",
         "Stock ageing by receipt layer and cycle-count reconciliation with tolerance and investigation thresholds."],
        "Example stock ledger and costs. Planning settings are not stored; nothing is ordered, moved or adjusted.",
        "Not a client project, so there are no business results to report. A first project would measure stock-outs, stock value and write-offs of old stock."),
    _p6("sales-performance-and-pipeline", "Sales dashboard", "Sales performance, pipeline forecast and customer retention",
        "Target vs actual, rep leaderboard, product and regional trends, weighted forecast with stage probabilities, stale deals and at-risk customers",
        ["Dashboard", "SaaS"], ["commercial"], ["salespulse"],
        "Sales managers collect each rep's spreadsheet on Monday, argue about which deals are real, and notice that a good customer stopped ordering only months later.",
        ["Revenue against monthly targets per rep and region, year to date.",
         "Rep leaderboard with attainment, win rate and open pipeline.",
         "Product line and region trends, last six months against the six before.",
         "Quarter forecast from recurring revenue plus open opportunities weighted by stage probabilities that the manager can change; stale opportunities and lost value by reason.",
         "Retention: active, new, at-risk and lost customers by ordering pattern, with revenue at risk per rep."],
        "Example customers, orders, targets and opportunities for a facility-services company. Probabilities are not stored.",
        "Not a client project, so there are no business results to report. A first project would measure forecast accuracy and revenue recovered from at-risk customers."),
    _p6("vendor-document-intake-and-approval", "Vendor documents & approvals", "Vendor document intake, verification and approval with SLA",
        "File-name classification, human verification, completeness checklists, approvals on a business calendar and licence expiry",
        ["ERP", "SaaS"], ["purchasing", "document-license"], ["docuflow"],
        "Procurement receives vendor documents by email with names like scan0012.pdf, files them by hand, approves vendors whose bank letter or licence has expired, and has no idea how long a pack has been waiting.",
        ["Intake of 48 incoming files: rules suggest document type and vendor from the file name with a confidence score; ties and unknown names go to a person.",
         "Try-it-yourself classification of your own file names; only the names are sent, never the content.",
         "Human verification and rejection with undo; verified documents count towards completeness immediately.",
         "Completeness checklist per vendor (NIB, NPWP, deed, bank letter, code of conduct, plus ISO and K3 where required), including expired documents.",
         "Approval queue with business-hours SLA timers; incomplete packs cannot be approved. Expiry calendar for documents with a validity period."],
        "Example vendors and file names. Classification uses file names only (no OCR in this demo). Decisions stay in your browser tab.",
        "Not a client project, so there are no business results to report. A first project would measure time from document receipt to vendor approval and payments blocked by expired documents."),
])
GALLERIES_P6 = {
    "payroll-calculation-and-approval": [("register", "Payroll register with checks"), ("checks", "Checks and payment holds"), ("approval", "Maker-checker approval and release"), ("policy", "Configurable pay policy")],
    "field-service-sla-tracking": [("queue", "Open queue with SLA clocks"), ("dispatch", "Dispatch suggestions"), ("performance", "September SLA performance"), ("calendar", "SLA calendar")],
    "multi-warehouse-inventory-planning": [("overview", "Stock position and ageing"), ("classes", "ABC / XYZ matrix"), ("plan", "Reorder and transfer plan"), ("counts", "Count reconciliation")],
    "sales-performance-and-pipeline": [("overview", "Target vs actual"), ("pipeline", "Pipeline and forecast"), ("reps", "Rep leaderboard"), ("customers", "Customer retention")],
    "vendor-document-intake-and-approval": [("intake", "Incoming documents with suggestions"), ("completeness", "Completeness per vendor"), ("approvals", "Approvals with SLA timers"), ("expiry", "Expiry calendar")],
}
_P6_MODULES = {
    "hris": {"Compensation & Benefits": "/portfolio/payroll-calculation-and-approval/demo#register",
             "Loan Request, Verification, Upload & Report": None},
    "engineering": {"Technician Assignment": "/portfolio/field-service-sla-tracking/demo#dispatch", "Service SLA": "/portfolio/field-service-sla-tracking/demo#queue"},
    "operations": {"Service Requests": "/portfolio/field-service-sla-tracking/demo#queue"},
    "logistics": {"Cycle Counts": "/portfolio/multi-warehouse-inventory-planning/demo#counts", "SKU Master & Reorder Points": "/portfolio/multi-warehouse-inventory-planning/demo#plan",
                  "Stock Ledger": "/portfolio/multi-warehouse-inventory-planning/demo#ageing"},
    "commercial": {"Sales Pipeline": "/portfolio/sales-performance-and-pipeline/demo#pipeline"},
    "purchasing": {"Vendor Master & Scorecards": None},
    "document-license": {"Licence & Permit Renewals": "/portfolio/vendor-document-intake-and-approval/demo#expiry",
                         "Document Register & Versions": "/portfolio/vendor-document-intake-and-approval/demo#intake"},
}
for _s in SUITES:
    for _, _mods in _s["module_groups"]:
        for _m in _mods:
            _ev = _P6_MODULES.get(_s["slug"], {}).get(_m["name"])
            if _ev:
                _m["status"], _m["evidence"] = FD, _ev

for _cap in CAPABILITIES:
    if _cap["slug"] == "reportpilot":
        _cap["status"] = "Functional Demo"
        _cap["status_note"] = ("Monthly snapshots, a template-based summary, approval that locks the version, and downloads run in the "
                               "job billing and HRIS demos, in two formats: a portrait monthly report and a landscape annual leave audit register, with PDF, "
                               "Excel and PowerPoint (native, editable charts) downloads. Monthly schedules per organization and email distribution of "
                               "drafts run in the private admin area and need an email provider and a cron trigger on the deployment.")
        _cap["demo"] = DEMO_ENG + "#reports"
    if _cap["slug"] == "databridge":
        _cap["status"] = "Functional Demo"
        _cap["status_note"] = ("Upload, header detection, mapping templates, validation, commit and rollback run in the import demo for three target schemas: "
                               "work orders, employees and bank statements. Imported bank lines feed receipt matching in the job billing demo. "
                               "Scheduled synchronisation, SQL/API sources and transformation rules are Concept.")
        _cap["demo"] = "/portfolio/databridge-excel-import/demo"
    if _cap["slug"] == "timeops":
        _cap["status"] = FD
        _cap["status_note"] = ("Punch consolidation from different terminals, editable shift rules, night shifts, overtime approval, exceptions with corrections "
                               "and a payroll input file run in the attendance and overtime demo on sample data. Live device connections and leave integration are Concept.")
        _cap["demo"] = "/portfolio/attendance-and-overtime-engine/demo"
    if _cap["slug"] == "finsight":
        _cap["status"] = FD
        _cap["status_note"] = ("Cash position, a 13-week forecast with scenarios, receivables and payables aging, budget vs actual and the close checklist run in "
                               "the cash and budget dashboard demo on one example company. Ledger integration, driver-based planning and cost allocation are Concept.")
        _cap["demo"] = "/portfolio/finance-cash-and-budget-insight/demo"
    if _cap["slug"] == "workforce360":
        _cap["status_note"] = ("Headcount at any reporting date, movement, turnover, leave balances, organization, recruitment funnel, the manpower plan "
                               "(approved vs actual headcount and payroll budget) and the monthly HR report run in the HRIS demo. Workforce cost forecasting is Concept.")
    if _cap["slug"] == "stockiq":
        _cap.update(status=FD, demo="/portfolio/multi-warehouse-inventory-planning/demo", status_note=(
            "FIFO valuation and ageing, ABC/XYZ, demand-based safety stock and reorder points, transfers between warehouses and count reconciliation "
            "run in the inventory planning demo on sample data; the clinic demo adds FEFO picking. Posting adjustments and purchase orders to an ERP is Concept."))
    if _cap["slug"] == "payflow":
        _cap.update(status=FD, demo="/portfolio/payroll-calculation-and-approval/demo", status_note=(
            "Configurable components, proration, overtime from the attendance module, loans, checks, maker-checker approval with a signed register, bank file, payslips and "
            "cost summary run in the payroll demo with illustrative rates. Statutory tax and social-security tables, retro pay and year-end are Concept."))
    if _cap["slug"] == "salespulse":
        _cap.update(status=FD, demo="/portfolio/sales-performance-and-pipeline/demo", status_note=(
            "Target vs actual, rep, product and regional performance, weighted pipeline forecast and retention run in the sales dashboard demo on sample data. "
            "CRM integration and commission calculation are Concept."))
    if _cap["slug"] == "docuflow":
        _cap.update(status=FD, demo="/portfolio/vendor-document-intake-and-approval/demo", status_note=(
            "Intake with file-name classification, human verification, completeness checklists, approvals with SLA timers and expiry tracking run in the "
            "vendor documents demo. OCR of document contents, storage of the files and e-signature are Concept."))
    if _cap["slug"] == "servicetrack":
        _cap.update(status=FD, demo="/portfolio/field-service-sla-tracking/demo", status_note=(
            "SLA clocks on a business calendar with customer pauses, at-risk and breach escalation, dispatch suggestions and monthly compliance run in the "
            "field service demo. A technician mobile app and notifications are Concept."))

# --------------------------------------------------------------------------- Phase 7 (owner request 12 Dec 2026; demos and platform, not validated)
DEMO_ERP = "/portfolio/procure-to-pay-and-general-ledger/demo"
DEMO_STUDIO = "/portfolio/dashboard-report-and-workflow-builder/demo"
PROJECTS.extend([
    _p6("procure-to-pay-and-general-ledger", "Purchasing & general ledger", "Purchasing, payables and general ledger with month-end close",
        "Requisitions with an approval matrix, three-way match, payment proposal, receivables, automatic journals, statements and a signed close",
        ["ERP", "Finance"], ["purchasing", "accounting", "finance"], [],
        "A distributor runs purchasing in email, keys supplier invoices into accounting without checking them against what arrived, and "
        "closes the month by reconciling spreadsheets. Nobody can say whether payables, receivables or stock in the ledger agree with the detail.",
        ["Purchase requisitions routed by amount and budget status through an approval matrix that can be redesigned in the workflow builder.",
         "Three-way match of every supplier invoice against the PO price and the quantity received, with a price tolerance; holds need a decision.",
         "Automatic journals from goods receipts, supplier invoices, payments, sales invoices, stock issues, customer receipts and the payroll demo, "
         "with inventory at standard cost and purchase price variance.",
         "Trial balance, profit and loss and balance sheet; control accounts reconciled to the payables, receivables, received-not-invoiced and stock subledgers.",
         "Payment proposal with the approvers each payment needs, holding back suppliers whose bank details changed; a period close that signs the exact state that passed its checks."],
        "Example books of an invented distributor for September 2026, amounts in USD; VAT at 11% is for illustration. Decisions and the close stay in your browser tab.",
        "Not a client project, so there are no business results to report. A first project would measure days to close, invoices posted without a check and unreconciled differences at month end.",
        ["FastAPI", "Python posting engine", "HMAC-signed close", "SQLite (read-only demo store)", "D3.js", "pytest"]),
    _p6("dashboard-report-and-workflow-builder", "Report & dashboard builder", "Dashboard, report and workflow builder",
        "Dashboards and reports that users build from approved data sources, approval routes tested on sample records, rules-based summaries",
        ["Dashboard", "SaaS"], ["hris", "purchasing"], ["reportpilot"],
        "Every new chart, report column or approval rule becomes a change request to a developer, so managers wait weeks for small changes "
        "and approval rules live in people's heads.",
        ["Dashboard builder: numbers, bars, ranked bars, trend lines and tables from five data sources, with filters, grouping by up to two fields and time grains.",
         "Report builder: columns, filters, sort and subtotals, with the full result downloaded as Excel or CSV.",
         "Workflow builder: approval steps with conditions, response times and escalation for purchase requisitions, leave requests and vendor payments, "
         "tested on real sample records before use, with a warning when a record would pass without any approval.",
         "Rules-based dashboard summaries in plain English, built only from the widget figures.",
         "Definitions are JSON: they can be exported, imported, saved per organization in the Client Portal and read by an approved AI client over MCP."],
        "Sample data from the other demos. Queries run over whitelisted sources and fields only; a definition cannot reach any other table. Definitions stay in your browser tab.",
        "Not a client project, so there are no business results to report. A first project would measure how many report and approval changes users make without a developer.",
        ["FastAPI", "Python query engine (no SQL from users)", "openpyxl", "D3.js", "Vanilla JavaScript", "pytest"]),
])
PROJECTS.append({
    "slug": "client-portal-and-saas-operations", "short": "Client Portal", "title": "Client Portal and SaaS operations",
    "subtitle": "Workspaces with roles, subscriptions, support with response targets, tenant backup and restore, monitoring and an MCP endpoint",
    "type": "Own Product", "year": 2026, "categories": ["SaaS"], "suites": [], "lines": [], "capabilities": ["reportpilot"], "demo": False,
    "image": "/static/img/screens/client-portal-and-saas-operations.png",
    "problem": "Selling software as a service needs more than the application: someone has to create workspaces, control who signs in, renew or "
               "suspend subscriptions, answer support within an agreed time, restore a customer's data and know when something breaks.",
    "built": ["Provisioning: an admin creates a workspace, its first branch, a 30-day trial and an emailed invitation for the owner in one step.",
              "Client Portal with owner, manager and viewer roles, seat limits, saved dashboards, reports and workflows, approved monthly reports and support tickets.",
              "Subscription lifecycle: activate, renew, suspend, reinstate and cancel, with reminders, automatic past-due and read-only suspension after a grace period.",
              "Support desk with business-hour response targets per plan, internal notes and email replies.",
              "Tenant export with checksum and signature, and restore into a new inactive workspace; health page for database, email, scheduled jobs, errors and backups.",
              "MCP endpoint: workspace owners issue keys; an approved AI client can read dashboards, reports, tickets and the subscription, and only draft a ticket for a person to submit."],
    "constraints": "Runs in this deployment's private admin area and for invited workspaces only, so there is no public live demo; the screenshots show a test "
                   "workspace with sample data. Plans carry no prices: prices are agreed per contract. Data views use the sample demo sources until a first project connects a client's systems.",
    "role": "SQUBECK designed the platform, the security model and the tests.",
    "tech": ["FastAPI", "SQLAlchemy + Alembic", "PostgreSQL", "Signed sessions + CSRF", "Tenant guard", "Model Context Protocol (JSON-RPC)", "pytest", "Playwright"],
    "outcome": "No client workspace exists yet. The platform is tested end to end on SQLite and PostgreSQL; it has not run a paying customer.",
})
GALLERIES_P7 = {
    "procure-to-pay-and-general-ledger": [("requisitions", "Requisitions with approval routes"), ("match", "Three-way match decisions"), ("statements", "Profit and loss and balance sheet"), ("close", "Reconciliations and period close")],
    "dashboard-report-and-workflow-builder": [("dashboard", "Dashboard builder"), ("widget", "Widget editor with preview"), ("report", "Report builder with subtotals"), ("workflow", "Workflow builder with simulation")],
    "client-portal-and-saas-operations": [("portal", "Client Portal overview"), ("support", "Support ticket with response target"), ("subscriptions", "Admin: subscriptions and provisioning"), ("health", "Admin: health and backups")],
}
_P7_MODULES = {
    "purchasing": {"Purchase Requisition": DEMO_ERP + "#requisitions", "Purchase Order": DEMO_ERP + "#requisitions", "Goods Receipt": DEMO_ERP + "#requisitions",
                   "Three-Way Match": DEMO_ERP + "#match", "Purchasing Settings & Approval Matrix": DEMO_STUDIO + "#workflow"},
    "accounting": {"Chart of Accounts": DEMO_ERP + "#trial", "GL Journals": DEMO_ERP + "#journal", "Trial Balance": DEMO_ERP + "#trial",
                   "Close Checklist & Period Lock": DEMO_ERP + "#close"},
    "finance": {"Payment Proposals & Batches": DEMO_ERP + "#payments"},
    "hris": {"Workflow Approval": DEMO_STUDIO + "#workflow"},
}
for _s in SUITES:
    for _, _mods in _s["module_groups"]:
        for _m in _mods:
            _ev = _P7_MODULES.get(_s["slug"], {}).get(_m["name"])
            if _ev:
                _m["status"], _m["evidence"] = FD, _ev
_LAYER_NOTES = {
    "Workflow": ("Functional Demo", "Fixed stages run in every demo. A configurable workflow builder (conditions, response times, escalation, simulation on sample records) "
                                    "runs in the report and dashboard builder demo, and its requisition route drives the ERP demo."),
    "Automation": ("Functional Demo", "Rule-based matching, posting, import validation, scheduled reports, subscription renewals and email retries run; scheduled jobs need a cron trigger on the deployment."),
    "AI Agent": ("Concept", "Management summaries are written by rules from the figures. An optional AI rewrite is built with a check that rejects any number "
                            "not in the figures; it is switched off on this site, so no AI model is called here."),
    "MCP": ("In Development", "A read-only MCP endpoint for Client Portal workspaces (owner-issued keys, audit log, rate limit; one tool can draft a support ticket for a "
                      "person to submit) is tested at protocol level. It has not been used with a client's AI host yet."),
}
for _l in LAYERS:
    if _l["name"] in _LAYER_NOTES:
        _l["status"], _l["note"] = _LAYER_NOTES[_l["name"]]

GALLERIES = {
    "work-order-to-cash-reconciliation": [("overview", "Billing summary: KPIs for the selected period, invoiced vs collected, unbilled ageing"),
        ("billing", "Ready to bill: accepted jobs as cards, oldest first, with invoice-draft action and undo"),
        ("receipts", "Unidentified receipts: candidates ranked by the matching rules, slide to confirm"),
        ("exceptions", "Payment exceptions: type breakdown and a decision per receipt"),
        ("reports", "Monthly report: snapshot, approval and PDF, Excel and PowerPoint downloads")],
    "human-resources-information-system": [("overview", "Workforce summary on a chosen reporting date"), ("organization", "Organization by group and department"),
        ("attendance", "Attendance by period and department"), ("payroll", "Payroll register with six-month trend"), ("recruitment", "Recruitment funnel and vacancies"),
        ("leave-audit", "Annual leave audit: 5-year register with finding codes")],
    "databridge-excel-import": [("upload", "Upload with sample files and target choice"), ("mapping", "Suggested column mapping with sample values"),
        ("validation", "Validation report: quality score, problems by row and field"), ("history", "Import history with rollback")],
    "distributor-ordering-portal": [("catalog", "Catalogue with category tabs, stock and case quantities"), ("cart", "Cart with server-checked order rules"),
        ("orders", "Order history per distributor")],
    "training-and-events-hub": [("upcoming", "Upcoming sessions with seats left"), ("past", "Attendance rate by session type"), ("checkin", "Check-in desk")],
    "squbeck-company-website": [("home", "Home page"), ("solutions", "Solutions catalogue"), ("builder", "Describe your project"), ("admin", "Admin inbox")],
}
GALLERIES.update(GALLERIES_P5)
GALLERIES.update(GALLERIES_P6)
GALLERIES.update(GALLERIES_P7)
for _p in PROJECTS:
    _p["gallery"] = [{"src": f"/static/img/screens/{_p['slug']}/{k}.png", "caption": c} for k, c in GALLERIES.get(_p["slug"], [])]

# --------------------------------------------------------------------------- helpers
def _load_samples() -> dict:
    path = Path(__file__).with_name("suite_samples.json")
    return json.loads(path.read_text()) if path.exists() else {}


SAMPLES = _load_samples()
SUITE_BY_SLUG = {s["slug"]: s for s in SUITES}
CAP_BY_SLUG = {c["slug"]: c for c in CAPABILITIES}
LINE_BY_SLUG = {b["slug"]: b for b in BUSINESS_LINES}
PROJECT_BY_SLUG = {p["slug"]: p for p in PROJECTS}
PROJECT_AREAS = {
    "work-order-to-cash-reconciliation": ["Finance", "Operations"], "human-resources-information-system": ["HR"],
    "databridge-excel-import": ["Data & reporting"], "distributor-ordering-portal": ["Sales & distribution"],
    "training-and-events-hub": ["HR"], "squbeck-company-website": ["SQUBECK products"], "attendance-and-overtime-engine": ["HR"],
    "school-fee-collection": ["Education", "Finance"], "clinic-and-pharmacy-operations": ["Healthcare"],
    "finance-cash-and-budget-insight": ["Finance", "Data & reporting"], "field-service-sla-tracking": ["Operations"],
    "multi-warehouse-inventory-planning": ["Operations"], "sales-performance-and-pipeline": ["Sales & distribution", "Data & reporting"],
    "vendor-document-intake-and-approval": ["Operations", "Finance"], "procure-to-pay-and-general-ledger": ["Finance"],
    "dashboard-report-and-workflow-builder": ["Data & reporting"], "client-portal-and-saas-operations": ["SQUBECK products"],
    "payroll-calculation-and-approval": ["HR", "Finance"],
}
for _p in PROJECTS:
    _p["categories"] = list(PROJECT_AREAS[_p["slug"]])
# One portfolio entry for the HR system (owner request, 21 Dec 2026). These demos stay online and keep their own case
# studies, but the portfolio lists them as modules of the HRIS entry instead of as separate projects.
HRIS_PARTS = ["attendance-and-overtime-engine", "payroll-calculation-and-approval", "training-and-events-hub"]
_hr = PROJECT_BY_SLUG["human-resources-information-system"]
_hr["parts"] = HRIS_PARTS
_hr["built"].append("Three more modules of the same system open as their own working apps: attendance and overtime, "
                    "payroll with approval, and training and company events with seats, tickets and check-in.")
for _slug in HRIS_PARTS:
    PROJECT_BY_SLUG[_slug]["part_of"] = _hr["slug"]
    _hr["categories"] += [x for x in PROJECT_BY_SLUG[_slug]["categories"] if x not in _hr["categories"]]
    _hr["suites"] += [x for x in PROJECT_BY_SLUG[_slug]["suites"] if x not in _hr["suites"]]
    _hr["capabilities"] += [x for x in PROJECT_BY_SLUG[_slug]["capabilities"] if x not in _hr["capabilities"]]
# What the portfolio lists and counts: every project except the modules shown inside another entry.
PORTFOLIO_PROJECTS = [p for p in PROJECTS if not p.get("part_of")]
# Flagship demos: four different jobs, shown first on Home, Portfolio and in the menu. The rest stay in the full list.
# Every line describes the demo as built (synthetic data); none of it is a client claim.
FLAGSHIP_PROJECTS = ["human-resources-information-system", "clinic-and-pharmacy-operations", "distributor-ordering-portal", "work-order-to-cash-reconciliation"]
FLAGSHIP_INFO = {
    "human-resources-information-system": {
        "problem": "Leave, overtime and claim requests arrive from three systems with no checks and no trail.",
        "role": "HR administrator", "screen": "Request inbox with verification checks",
        "try": "Verify a leave request, approve it as the HR manager and read the audit trail."},
    "clinic-and-pharmacy-operations": {
        "problem": "Visits, insurer claims and expiring stock are tracked on separate sheets.",
        "role": "Front desk and pharmacy", "screen": "Day schedule by provider",
        "try": "Check a patient in, bill the visit, send the insurer claim, then pick stock first-expiry-first-out."},
    "distributor-ordering-portal": {
        "problem": "Orders come in by chat and break case sizes, stock and credit limits.",
        "role": "Buyer at a distributor", "screen": "Wholesale catalogue and order panel",
        "try": "Fill a cart in full cases, pass the credit check and place the order."},
    "work-order-to-cash-reconciliation": {
        "problem": "Finished jobs wait weeks for an invoice and payments rarely match it.",
        "role": "Finance reviewer", "screen": "Review queue with job trace",
        "try": "Draft the invoice for the oldest job, classify a short payment, trace it end to end."},
}
assert all(s in PROJECT_BY_SLUG for s in FLAGSHIP_PROJECTS) and set(FLAGSHIP_INFO) == set(FLAGSHIP_PROJECTS)
for _slug, _line in {
        "human-resources-information-system": "HR desk as the first screen: one inbox for leave, overtime and claim requests, server-side checks (balance, overlap, notice, team coverage, overtime limits, claim caps, receipts), verify-then-approve with maker-checker and an audit trail.",
        "clinic-and-pharmacy-operations": "Front desk as the first screen: the day's schedule by provider, check-in and waiting room, visit billing split between payer and patient under illustrative payer rules, and the document checklist before a claim is sent.",
        "distributor-ordering-portal": "Rebuilt as a buyer's storefront: the account's usual products first, four categories, generated product pictures, whole-case steppers, an order panel with credit left and delivery date, and a checkout that shows which order rule passed.",
        "work-order-to-cash-reconciliation": "Reviewer queue as the first screen: jobs ready to invoice oldest first, payment exceptions with a suggested decision, a trace from work order to decision, and a four-step guided scenario. The Billing Summary stays as the manager view."}.items():
    PROJECT_BY_SLUG[_slug]["built"].insert(0, _line)
for _slug, _shots in {"human-resources-information-system": [("desk", "HR desk: request inbox, verification checks and audit trail")],
                      "clinic-and-pharmacy-operations": [("desk", "Front desk: the day's schedule by provider"), ("pharmacy", "Pharmacy shelf: first-expiry-first-out actions and purchase request")],
                      "work-order-to-cash-reconciliation": [("review", "Reviewer queue with the trace from work order to payment")]}.items():
    PROJECT_BY_SLUG[_slug]["gallery"][:0] = [{"src": f"/static/img/screens/{_slug}/{k}.png", "caption": cap} for k, cap in _shots]
GROUP_NAME = {g["key"]: g["name"] for g in GROUPS}
CAP_GROUP_NAME = dict(CAPABILITY_GROUPS)


def suite_modules(suite: dict) -> list[dict]:
    return [mod for _, mods in suite["module_groups"] for mod in mods]


def suite_status(suite: dict) -> dict:
    mods = suite_modules(suite)
    demo = [x for x in mods if x["status"] == FD]
    return {"label": FD if demo else "Concept", "demo_modules": len(demo), "total_modules": len(mods),
            "text": (f"All {len(mods)} modules can be tried" if len(demo) == len(mods) else f"{len(demo)} of {len(mods)} modules can be tried")
            if demo else f"{len(mods)} modules planned, none built yet"}


def module_catalog() -> list[dict]:
    """Every selectable module for the Solution Builder, across all suites."""
    out = []
    for s in SUITES:
        for grp, mods in s["module_groups"]:
            for mod in mods:
                out.append({"id": f"{s['slug']}:{mod['key']}", "suite": s["slug"], "suite_name": s["name"], "group": grp,
                            "suite_group": s["group"], "name": mod["name"], "status": mod["status"]})
    for c in CAPABILITIES:
        out.append({"id": f"capability:{c['slug']}", "suite": "capability", "suite_name": "Capabilities", "group": c["tagline"],
                    "suite_group": "capability", "name": c["name"], "status": c["status"]})
    return out


MODULE_IDS = {x["id"] for x in module_catalog()}
# Module ids that moved (issue #19: the AC monitoring modules left the old Engineering suite). A brief saved in a browser
# before the move still submits the old id, so it is translated instead of rejected.
MODULE_ALIASES = {f"engineering:{mod['key']}": f"building-ac-monitoring:{mod['key']}" for mod in suite_modules(SUITE_BY_SLUG["building-ac-monitoring"])}
assert set(MODULE_ALIASES.values()) <= MODULE_IDS and not set(MODULE_ALIASES) & MODULE_IDS
MODULE_COUNT = sum(len(suite_modules(s)) for s in SUITES)
# How many modules sit at each status today (shown on the About page, so it always matches the catalog)
MODULE_STATUS_COUNTS = {st: sum(1 for s in SUITES for mod in suite_modules(s) if mod["status"] == st) for st in STATUSES}

# Public counts. Every page reads these, so the numbers on Home, About, Portfolio and Solutions cannot drift apart.
# They count different things on purpose:
#   demos              every working demo route on this site (project records with a demo)
#   portfolio_entries  cards in the Portfolio; demos that also live inside a larger system (HRIS) are not listed twice
#   own_products       SQUBECK's own products (this website and the client portal); they have no demo route
#   modules_*          rows in the Solutions catalog, each with its own status
_DEMOS = [p for p in PROJECTS if p.get("demo")]
_BUNDLED = [p for p in _DEMOS if p.get("part_of")]
COUNTS = {
    "demos": len(_DEMOS),
    "portfolio_entries": len(PORTFOLIO_PROJECTS),
    "portfolio_demo_entries": sum(1 for p in PORTFOLIO_PROJECTS if p.get("demo")),
    "bundled_demos": len(_BUNDLED),
    "bundle_hosts": sorted({p["part_of"] for p in _BUNDLED}),
    "own_products": sum(1 for p in PROJECTS if p["type"] == "Own Product"),
    "client_work": sum(1 for p in PROJECTS if p["type"] not in ("Independent Demo", "Own Product")),
    "suites": len(SUITES),
    "capabilities": len(CAPABILITIES),
    "modules": MODULE_COUNT,
    "modules_demo": MODULE_STATUS_COUNTS.get(FD, 0),
    "modules_concept": MODULE_STATUS_COUNTS.get("Concept", 0),
}
assert COUNTS["portfolio_demo_entries"] + COUNTS["bundled_demos"] == COUNTS["demos"]
assert COUNTS["portfolio_demo_entries"] + COUNTS["own_products"] + COUNTS["client_work"] == COUNTS["portfolio_entries"]
_hosts = ", ".join(PROJECT_BY_SLUG[h]["short"] for h in COUNTS["bundle_hosts"])
COUNTS_NOTE = (f"That is {COUNTS['portfolio_demo_entries']} demos and {COUNTS['own_products']} own products. "
               f"{_hosts} also holds {COUNTS['bundled_demos']} more demos that open on their own, so the site runs {COUNTS['demos']} demos in all. "
               f"Modules are counted separately, on Solutions.")

# Three demos for the About page: one each for an HR, an operations and a finance team.
ABOUT_PROOF = ["human-resources-information-system", "distributor-ordering-portal", "work-order-to-cash-reconciliation"]
assert all(s in FLAGSHIP_INFO for s in ABOUT_PROOF)
