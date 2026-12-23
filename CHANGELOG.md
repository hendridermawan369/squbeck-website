# Changelog

Every change that reaches production is listed here, newest first. Each entry matches a pull request and a tagged
GitHub release (`vYYYY.MM.DD-N`), so the history can be read on GitHub under *Releases* or *Pull requests*.

## Unreleased · HRIS: upload approved loans and the outstanding-balance report

- The Loans page in the HRIS demo takes a CSV of loans approved outside the desk, for example by a loan committee. Each row is checked against the same loan policy as a loan request (who may borrow, the limit and term per type, affordability against last pay, no open loan of the same type, repaid before a leaving date) and against file rules (approval reference, employee on file, loan type and amounts, first deduction in an open payroll month).
- Ready rows come back with their installment schedule and can be added to an outstanding-balance report by loan type. The report adds them for this browser tab only; nothing is stored or sent to payroll.
- Loans already added in the tab go with every later upload, so a second file cannot add another loan of the same type for the same employee, reuse an approval reference, or push deductions past the affordability limit.
- An example file with five rows that pass and three that each break a rule shows how the check reads. Loan Upload & Report is now an interactive demo: HRIS has 26 of 36 modules to try.

## Unreleased · Building AC Monitoring: a one-floor prototype on example readings

- New page under Building AC Monitoring: twelve cassette units on one floor with one day of example readings. It shows which units run now, electricity use, and the estimated cost at a tariff you type.
- The floor's electricity and cost add up the readings received. When a unit has missing intervals, the tiles read "Electricity recorded today" and "Estimated cost, recorded use", and they name the unit and the missing time that is not counted.
- Four rules raise alerts, and each alert shows its reading and its rule. The rules cover running outside agreed hours, drawing more power than similar units, starting too often and a small temperature drop across the unit. Causes are listed as possibilities with the check to do, never as a confirmed fault.
- A unit with too few readings, or without a temperature sensor, says so and is not judged on that rule. "Not enough data" means the same in the tile, the filter and the unit list: a unit with at least one check that could not run. Its badge says "Missing readings" or "Check not run".
- Technicians can record an inspection against an alert. The server checks the record, and the browser tab keeps it.
- One short line says the readings are examples and no AC hardware is connected; its "What it is not connected to" link lists the building, controller, meter, gateway and PLC. On a 360 px phone the first figures show without scrolling.
- Both charts have a numbered y-axis (kW, and 0/16/32 °C), are drawn at the width they are shown at so labels stay readable on a phone, and come with a one-line summary of the peak and the temperature drop.
- Status changes only where the prototype works. Run status and electricity use, estimated energy cost, unusual-pattern alerts, and inspection guide and record are now interactive demos. The unit register stays Concept.

## Unreleased · Distributor ordering: one market, believable prices, a phone cart

- The demo now sells 48 everyday products in four categories (drinks, food, personal care, home care) from a fictional Indonesian supplier, priced in rupiah per unit and per case. A 600 ml bottle of water is Rp 2,700, sold in cases of 24.
- Six distributors with their own names and cities (for example "CV Sinar Abadi · Bandung") replace ten copies of each name. Each has its own credit limit, open orders and delivery time.
- First screen: "Order again" with the account's usual products, then four categories instead of 35 product-type filters. Quantities are typed and stepped in cases.
- On a phone a cart bar stays at the bottom with the number of products and the total, and opens the review.
- After placing an order no toast appears and earlier "Added" toasts are cleared: the confirmation card says the order is placed, so "See my orders" and "Order more" can be tapped at once.
- The server still checks whole cases, stock, the volume discount (1.5% from Rp 25 million, 3% from Rp 60 million) and the credit limit with open orders. New tests check the data's plausibility and the whole order flow, including in Chromium on a 360 and 412 px phone.
- The server adds up a product that appears on more than one line before it checks whole cases, stock, the discount and credit, so two lines that each fit cannot together order more than is in stock.

## Unreleased · Phone menu and demo drawer that never lock, plain status labels, one sample-data note

- Phone menu: a fixed panel under the header with a backdrop. It scrolls on its own, the page behind stays put, and it closes on a link, a tap outside, Escape, browser Back, a page restored from the back-forward cache and a wider screen. The header keeps one height on a phone, so opening the menu or scrolling no longer shifts the page.
- Demo sidebar on a phone: full screen height, its list scrolls between the brand and the role card so every item can be reached, a backdrop blocks the page behind, and a close button, a tap outside, Escape and Back all close it.
- New interactive tests in Chromium (tap, swipe, Back, Escape) at 360, 390, 412 and 768 px plus desktop, run by a new CI job that also saves before and after phone pictures.
- Badges read "Interactive demo" (filled) and "Concept" (outlined); suite lines say "7 of 8 modules can be tried" instead of repeating the badge. Project types read "Interactive demo", "SQUBECK product" or "Independent project".
- Demos: one short "Demo with sample data" line at the top replaces the sidebar, header, chip, floating badge and footer copies. Its "What this demo keeps and changes" link opens the full limits, so on a phone the work starts right under it. The HRIS limits are kept word for word; the ordering note says orders are not real transactions.
- On screens up to 1080 px the page keeps the same scrollbar gutter whether or not the menu or demo drawer is open, so opening either no longer narrows the page.

## v2026.12.22-15 · HRIS: doctors and hospitals list

- New HRIS view "Doctors & hospitals" under Claims & Loans: 32 placeholder panel providers in four cities with network status, direct billing, contract end and the 2026 claims each received. Searchable by name, ID, city or type; filterable by status.
- Doctor / Hospital List is now a functional demo. HRIS runs 25 of 36 modules.

## v2026.12.22-14 · HRIS: loan request and verification

- HR desk inbox gains eight loan requests (employee advance, transport, housing support). Checks: eligibility for the loan type, amount and term limits, installments against last month's gross pay (30% with existing loans), no second open loan of the same type, repaid before any leaving date. Each request shows a proposed repayment schedule (monthly installment, first and last payroll period) and the employee's open loans; approving it in the demo does not change payroll or the loan register.
- Visitors can submit a loan as an employee and take it through verify and approve, like the other requests.
- The old module "Loan Request, Verification, Upload & Report" is split: Loan Request & Verification is now a functional demo; Loan Upload & Report stays Concept.

## v2026.12.21-13 · Building AC Monitoring on its own, a quicker Portfolio, accurate HRIS limits (issue #19)

- Building AC Monitoring is now its own suite with five Concept modules, and Engineering Support & Services links only to it. The old Engineering suite keeps its address (`/solutions/suites/engineering`), its working modules and their demos under the name Field Service & Billing, and both suite pages say that the field service and billing demos do not monitor AC units. No status changed: AC monitoring stays a Concept, and the pages still say electricity readings alone cannot prove which part failed.
- The AC line and suite pages end with "Tell me what you need to monitor across your AC units." Their contact link preselects Engineering Support & Services; other business lines now also pass their name to the contact form. The AC page title and description name the Concept.
- Portfolio: a compact heading (title and the count note side by side) and three cards per row, so on a 1366×900 screen the first demos show their name, screenshot and open button without scrolling. The explanation of 15 entries and 16 demos is unchanged.
- HRIS: "Read-only except report approval" is replaced by what can actually be tried and what is kept: submitted requests, decisions and the audit trail stay in the browser tab until Reset, the role switch is not a sign-in, report versions are kept for up to 24 hours, employee data never changes.
- Briefs saved in a browser before this change still submit: the old AC module ids are translated to the new suite.
- The Solution Builder hero now takes its suite count from the catalog (18) instead of a fixed 17 (review on PR #20).

## v2026.12.21-12 · Plain names, Building AC Monitoring, a layout per flagship case study

- Owner review: visible project and module names now say what the system does. DataBridge → Data Import & Validation, ReportPilot → Monthly Reporting, FinSight → Finance Dashboard (project: Cash & budget dashboard), Workforce360 → Workforce Analytics, PayFlow → Payroll (project: Payroll & approvals), TimeOps → Attendance & Overtime, DocuFlow → Documents & Approvals (project: Vendor documents & approvals), StockIQ → Inventory (project: Inventory planning), SalesPulse → Sales Dashboard, ServiceTrack → Field Service (project: Field service desk), Studio → Report & dashboard builder, Excel import → Data import & validation, Ledger & procurement → Purchasing & general ledger, Work order to cash → Job billing & payments, Solution Builder → Describe your project. "Pilot" now reads "first project". URLs and demo routes are unchanged.
- Engineering Support & Services now presents Building AC Monitoring (cassette units: run status, electricity use and estimated cost, unusual patterns, inspection guide) as a Concept, with five Concept modules in the Engineering suite. The job billing demo is no longer shown as the engineering example; it stays under Finance.
- The four flagship case studies each have their own layout file: HRIS leads with tasks by role, the clinic with the visit-to-claim sequence, the distributor with the order rules, job billing with a transaction trace. Other projects keep the shared layout.
- Portfolio filters are business areas (HR, Finance, Operations, Sales & distribution, Healthcare, Education, Data & reporting, SQUBECK products); old filter links still open the matching area. The portfolio intro explains the 15 entries, 13 demos, 2 products and 16 demos in all.

## v2026.12.21-11 · Reimbursements in the HR desk

- New HRIS module, Reimbursement Balance & Request: non-medical benefits (phone and internet, fitness, professional course, work equipment) reach the HR request inbox with their own checks: the plan that follows the employee's grade, fixed-term coverage, receipt age, the yearly balance left, and duplicates. Each request shows the employee's balance this year. Try it under "Reimbursement" in the inbox or submit one yourself. HRIS now runs 23 of its 35 modules.

## v2026.12.21-10 · Fewer words, one card shape

- Every project now uses one card: a rounded frame tinted in the demo's own colour, the name, one tag, one line and an arrow. Portfolio is one grid with the four main demos first, no repeated section.
- Home, About, Services, How We Work and Contact lose the paragraphs a visitor does not need: header labels and side lists, the automation pipeline and suite index on Home, the worked example on How We Work, input and approach rows on each service.
- Public pages share one shape scale, so cards, frames and screenshots no longer mix square and round corners.

## v2026.12.21-9 · A clearer path for a prospective client

- About opens with what SQUBECK solves for HR, operations and finance teams, with two actions right under the introduction: explore a working demo, or discuss your workflow. Three demos (HR desk, distributor ordering, work order to cash) each say which job a visitor can try. "What SQUBECK is, and is not" is replaced by four buyer questions: who you work with, what a pilot gives you, who decides and what happens at handover, and what the demos prove.
- The module progress count moves from About to Solutions ("Where things stand").
- Every public count (demos, portfolio entries, own products, suites, modules) is read from one place in the catalog. Portfolio says in one line why 15 entries and 16 demos differ: the HRIS entry holds three demos that also open on their own.
- Services starts with how a project starts: conversation, fixed-price proposal, paid pilot, measurement, then extend or stop. How We Work says the same in its introduction and marks the 90-day outline as an example where it first appears.
- Contact describes the form as it is (name, email and a message; company and topic optional). A service link now preselects its topic on the server too, and project context is kept as before.

## v2026.12.21-8 · On duty trips in the HR desk, gallery screenshots in each demo's colours

- New HRIS module, On Duty Request / Declaration / Cancellation: business travel and field duty reach the HR request inbox from the travel desk, with their own checks (notice, leave and double bookings, advance within policy, late or receipt-less declarations, cancellations after departure). Try it under "On duty" in the inbox or submit a trip yourself. HRIS now runs 22 of its 35 modules.
- 54 case-study gallery screenshots are retaken in each demo's own colours. The rest follow.
- Fix: the "OK" status dot stays green in every demo, also where the demo's accent is red or amber.

## v2026.12.21-7 · Each demo has its own colour and style

- Owner request: the demos all looked like one green template. Each demo now has its own accent colour and its own style: canvas tone, a light, tinted or dark sidebar, rounded or square corners, and how the key figure is shown (tinted, solid or outlined). Charts follow the demo's colour. Colours are set in one table in `scripts/gen_brands.py`, which writes `static/css/brands.css`.
- Portfolio and featured cards carry the same colour as their demo (status label and a thin bar under the screenshot), in day and night mode. Portfolio card screenshots are retaken in the new colours; the case-study galleries follow.
- Fix: status dots on chips inside the demos came back (yesterday's change to public chips had removed them).

## v2026.12.21-6 · Own voice, own look

- Owner request: the site should not read as AI-made. The home page now opens with Hendri in his own words and a real screen from the HR desk demo, instead of a stock landscape photo, a glass card and a slogan.
- Copy across the main pages is in the first person ("I build", "tell me"), since SQUBECK is one person. Generic headings ("Four entry points, one shared core", "Seven steps, small working slices", "Mission and vision") are replaced with plain, specific ones. The problem list is rewritten in everyday terms.
- About: "Mission and vision" is replaced by "Where things stand", which counts working and concept modules straight from the catalog.
- Design: no more stock photos behind the call-to-action, the demo showcase or the page fact panels (plain colour instead), and no "(01)" section markers. Works in day and night mode.

## v2026.12.21-5 · HRIS: employee data change requests

- The HR desk in the HRIS demo now receives personal data changes from the employee portal (address, phone, emergency contact, marital status, dependants, education). Each is checked before HR verifies it: the field must be open to employees, the right document must be attached, only one open change per field, and the payroll cut-off for tax-related changes. The HR manager approves, and the audit trail records each step. Visitors can submit one themselves from "Submit a request".
- The Employee Request module moves from Concept to Functional Demo (HRIS: 21 of 35).

## v2026.12.21-4 · One entry for the HR system

- The portfolio lists the Human Resources Information System once. TimeOps (attendance and overtime), PayFlow (payroll) and Training & events now show as modules inside that entry, with links to their demos, instead of as three separate projects. Their demos and case studies stay online, and each case study links back to the HR system.
- Project counts on the portfolio, menu, home page and the projects API count the HR system once (15 projects, 16 working demos).

## v2026.12.21-3 · Seven HRIS modules marked as running

- Leave Request, Overtime Request, Claim Form and Request Inbox & My Requests run in the HRIS demo's HR desk (submit, checks, verify, approve, audit trail); Career Report, Manpower Planning & Request and Vacancy run in its Career movements, Manpower plan and Vacancies views. The catalog and the module matrix now say so, with the view as evidence. HRIS: 20 of 35 modules in a functional demo.
- Demo scripts also carry the deploy version, like the site's own scripts.

## v2026.12.21-2 · Fresh styles after every deploy

- Stylesheets and scripts now carry a version in their address, so phones that kept yesterday's copy (cached for a day) load the new one straight after a deploy instead of mixing old styles with new pages.

## v2026.12.21-1 · Phone menu, search and day/night mode

- Phone menu: the Solutions and Portfolio arrows are small again (they filled the screen), links are grouped with labels and chips, and the page behind stays still while the menu is open.
- Phone header: search, day/night and menu sit together on the right as round buttons; the menu button is an icon that turns into a close mark.
- Search: the keyboard hints (↑↓, Enter, Esc) are gone on phones and touch screens; a Cancel button closes search there.
- Day/night mode on every public page, with a sun/moon button in the header. It follows the device setting until the visitor picks one, remembers the choice, and never flashes on load. Demos, admin and the client portal stay light.

## v2026.12.13-4 · Editorial layout for About, Services and Portfolio

- New editorial layer (`static/css/editorial.css`, `components/editorial.html`): one 12-column grid, one type scale, 64ch paragraphs, one section rhythm with rules instead of boxes.
- Page heads are big type with a short facts column and a lede, not text-left + card-right.
- About tells the founder's story and how the studio works, with real demo screenshots; Services opens with an index of all services and gives each one an entry; Portfolio puts project pictures first.
- Motion only moves things now: no page fade and no opacity reveal, so content is visible before and without animation.

## v2026.12.13-3 · Copy, spacing and a catalogue race

- HR desk: clearer wording for leave types that always need a document.
- Review queue and HR desk: a little room between the heading and the guide.
- Distributor catalogue: a slow response for an earlier filter can no longer replace the results of a newer one.

## v2026.12.13-2 · Distinct flagship demos, conversation-first CTAs

Four demos now open on the work of one person instead of a shared dashboard template:

- **HRIS**: HR desk first screen. Request inbox (leave, overtime, claims) with server-side checks, verify → approve
  with maker-checker, return/reject with reasons, an audit trail, and a form to submit your own request. The
  headcount dashboard moved to *Reports & analytics*.
- **Clinic & Pharmacy**: tabbed front-desk shell. Day schedule by provider, check-in and waiting room, visit billing
  split between payer and patient, claim document checklist, claims to fix; a pharmacy shelf with FEFO actions and a
  purchase-request draft.
- **Distributor ordering**: rebuilt as a buyer's storefront. Search, categories and product types, generated product
  pictures per type, case-size steppers, an order panel with credit left, discount progress and delivery date, a
  checkout that shows which rule passed, a confirmation and order cards.
- **Work order to cash**: reviewer queue first. Ready-to-bill and payment-exception queues, a trace from work order
  to decision, suggested decisions, a four-step guided scenario and an explanation of the synthetic backlog. Billing
  Summary stays as the manager view.

Site:

- Mega menus rebuilt (padding, compact business-line cards, suite chips, flagship demos with thumbnails).
- Home and Portfolio lead with the four flagships: problem, role, what to try, status.
- "Discuss your project" and "Start a conversation" open a short Contact form; the Solution Builder is the second
  option ("Build a detailed brief"). Demos and case studies pass the project to both.
- How We Work explains what a paid pilot includes, what the client receives and what decides the cost (no prices).
- Preview deployments start without a configured SECRET_KEY (per-instance random key); production still refuses.

## v2026.12.13-1 · Mobile layout and link previews

- One mobile spacing scale, single-line scrolling chip groups, swipe rows, compact portfolio list, tables as cards.
- 1200×630 link-preview images per page and per project; optional WhatsApp button from `WHATSAPP_NUMBER`.

## Earlier

Phases 0–7 and the first production deployment: see `git log` and DEVELOPMENT_ROADMAP.md.
