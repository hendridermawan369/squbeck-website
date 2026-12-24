# QUALITY_GATES

Pass 11 (issue #19: AC monitoring separated from billing, Portfolio first screen, HRIS limits, 21 Dec 2026): `pytest` 226 passed (new `tests/test_issue19_ac_monitoring.py`: AC line and suite show Concept only with no demo link, field service suite says it is not AC monitoring, AC call to action and contact topic, AC page metadata, Portfolio compact head with the count note kept, HRIS limits and what is kept, old AC module ids accepted, builder hero suite count from the catalog). `capture.py` (system Chrome instead of Playwright's Chromium, new pages `suite-ac-monitoring`, `suite-field-service`, `project-hris`): 0 console errors and 0 CSP violations on every page × 390/768/1024/1440, and no overflow on the pages this change touches. Two overflows remain and are the same on `main` before this change, so they are not fixed here: the HR desk request-type filter at 390 px (147 px) and the HRIS suite modules at 768 px (12 px). Only the screenshots of the changed pages are committed. `flows.py` on dev SQLite: 30/30 PASS after two stale selectors were updated (the contact topic label now has its "&", and the Portfolio card link is `.wk__go` since the one-card change); `requests`, needed by the portal flow, is now in `requirements-dev.txt`. Portfolio checked at 1366×900 and 390×844: names, screenshots and open buttons of the first three demos visible on the first desktop screen. NOT TESTED: Vercel Preview (opened by the PR), screen readers.

Pass 10 (distinct flagship demos, 13 Dec 2026): `pytest` 171 passed (new `tests/test_distinct_demos.py`: HR desk checks and workflow, clinic billing and payer split, FEFO order, review-queue suggestions, contact context, pilot copy, preview key and build). `flows.py`: all flows PASS on dev SQLite, including the four new ones (`hris-desk-verify-approve-audit`, `clinic-front-desk-visit-claim-and-pharmacy`, `work-to-cash-guided-review`, `distributor-storefront-order-rules`). `capture.py`: 0 console errors, 0 CSP violations, 0 px overflow on all pages × 390/768/1024/1440. Vercel Preview (PR #1): 10 read-only flows PASS and 10 pages × 2 widths with no errors or overflow; contact and builder submissions were not run on Preview because it shares the production database. GitHub Actions: pytest and migrations green. NOT TESTED: screen readers, Lighthouse.

Pass 9 (mobile layout and link previews, 13 Dec 2026): `pytest` 150 passed (5 new in `tests/test_mobile_and_sharing.py`); `flows.py` 27/27 PASS on dev SQLite; `capture.py` 0 console errors, 0 CSP violations, 0 px overflow at 390/768/1024/1440. Home at 390 px went from 20,203 px to about 10,200 px tall, the portfolio from 11,723 px to about 5,000 px. Link previews checked from the HTML meta tags only; NOT TESTED inside the WhatsApp, LinkedIn or X apps (they cache previews and need the public URL).

Pass 8 (Phase 7, 13 Dec 2026): `pytest` 144 passed; `flows.py` 27/27 PASS on dev SQLite and production mode on PostgreSQL 16 (migration `d9a3f1c2b7e4` applied incrementally to a database with data); `capture.py --admin` 0 console errors, 0 CSP violations, 0 px overflow on 62 pages × 4 widths, including the Client Portal and the admin subscriptions, support and health pages. NOT TESTED: the MCP endpoint with a real AI host (protocol-level tests only), the AI narrative rewrite against a live model (off; tested with a fake provider), real email delivery, Vercel Cron, provider backups and alerting. No client workspace exists.

Pass 7 (Phase 6 demos, 12 Dec 2026): `pytest` 120 passed; `flows.py` 23/23 PASS on dev SQLite and production mode on PostgreSQL 16; `capture.py` 0 console errors, 0 CSP violations, 0 px overflow on all pages × 4 widths. Phase 6 demos are NOT validated with any buyer.

Pass 6 (Phase 5 demos, 12 Dec 2026): `pytest` 98 passed; `flows.py` 19/19 PASS on dev SQLite and production mode on PostgreSQL 16; `capture.py` 0 console errors, 0 CSP violations, 0 px overflow on all pages × 4 widths (35 pages incl. the new demo views). Phase 5 demos are NOT validated with any buyer.

Pass 5 (tenancy, outbox, schedules, cron, PowerPoint, bank import, 10 Dec 2026): `pytest` 73 passed; `flows.py` 15/15 PASS on dev SQLite and production mode on PostgreSQL 16 (migration `c4d1e7a9f203` applied incrementally to an existing database with data, and its downgrade tested on SQLite); `capture.py` clean; admin pages checked at 1366 and 390 px with no overflow or console errors. Real email delivery and Vercel Cron are NOT TESTED (no provider account or deployment).

Pass 4 (HRIS modules, leave audit report, ordering and events demos, 10 Dec 2026): `pytest` 58 passed; `flows.py` 13/13 PASS on dev SQLite and production mode on PostgreSQL 16; `capture.py` 0 console errors, 0 CSP violations, 0 px overflow on 26 pages × 4 widths after fixing a 400 px overflow of the payroll register (app content grid now `minmax(0, 1fr)`).

Pass 3 (polish + Phase 3 export + Phase 4 ReportPilot): `pytest` 38 passed; `flows.py` 10/10 PASS on dev SQLite and production mode on PostgreSQL 16 (migration `reportpilot runs` applied incrementally); `capture.py` 0 console errors, 0 CSP violations, 0 px overflow on 21 pages × 4 widths after fixing an 80 px overflow of the suites table at 768 px.

Pass 2 (theme v2 + DataBridge): `pytest` 34 passed; `flows.py` 9/9 PASS on dev SQLite and on production mode with PostgreSQL 16 (incremental migration applied); `capture.py` 0 console errors, 0 CSP violations, 0 px overflow, structural a11y checks clean on 21 pages × 4 widths. Note: rerunning flows within an hour on the same database trips the 5-per-hour inquiry limit by design.

Pass 1 results recorded on 9 Dec 2026 in the build workspace (Linux, Python 3.13, Chromium 158 via Playwright). Values: PASS / FAIL / NOT TESTED / N/A.

| Gate | Result | Evidence |
|---|---|---|
| G1 Product review | PASS | Every page maps to a flow in PRODUCT_REQUIREMENTS §3; KPIs state period and basis |
| G2 Art direction | PASS (structure-only reference) | DESIGN.md §2; screenshots in `docs/screenshots/` |
| G3 Anti-slop | PASS | No gradients/glass/counters/carousels; rows instead of card grids; `test_no_fabricated_social_proof` |
| G4 UX & accessibility | PARTIAL | Structural a11y checks (one h1, alt text, labelled controls, named buttons) pass on 20 pages × 4 widths; keyboard flows pass; contrast table below. **NOT TESTED:** screen readers, Lighthouse |
| G5 Editorial | PASS | Plain English, no banned phrases, statuses on every claim; two editing passes |
| G6 Functional | PASS (local) | `pytest`: 29 passed. `tests/browser/flows.py`: 7/7 PASS on dev (SQLite) and on production mode with PostgreSQL 16; restart persistence verified (2 inquiries survived restart with statuses) |
| G7 Browser | PASS (local) / NOT TESTED (Preview, Production) | `capture.py`: 0 console errors, 0 CSP violations, 0 px horizontal overflow at 390/768/1024/1440 |
| G8 Engineering | PARTIAL | pyflakes clean; security tests pass; deployment blocked (DEPLOYMENT.md) |

## Commands

```bash
python -m pytest -q
python tests/browser/capture.py http://127.0.0.1:8000
python tests/browser/flows.py http://127.0.0.1:8000 <admin-email> <password-file>
```

## Contrast (WCAG 2.x formula)

ink/paper 15.24 · text-2/paper 6.77 · petrol/paper 6.95 · white/ink 16.38 · warning/white 5.02 · danger/white 6.47 · footer/ink 10.69 · spec Slate/paper **4.43 (not used for text)**.

## Findings

| ID | Priority | Finding | State |
|---|---|---|---|
| Q1 | P0 | Site not deployed; no production URL | Blocked on GitHub/Vercel/DB access |
| Q2 | P1 | No email alert on new inquiry; admin must check `/admin` | Open |
| Q3 | P1 | Rate limiting depends on the platform's client-IP header on Vercel; locally it uses the socket address | Accepted, documented |
| Q4 | P2 | Screen reader and Lighthouse not run | Open |
| Q5 | P2 | Eight design references not reviewed (network) | Open |
| Q6 | P3 | Demo reviewer actions are per-tab (sessionStorage); closing the tab resets them | By design, disclosed in UI |

## Performance (not a benchmark)

Local dev server, warm: demo summary endpoints and page renders respond in tens of milliseconds; first demo request loads 5,000 work orders / 5,000 employees into memory once per process. Formal benchmarks per spec §25 are NOT TESTED.

## 21 Dec 2026 · Phone menu, search and dark theme

- CI on the branch: pytest (SQLite) and migrations (PostgreSQL 16) green.
- Vercel preview checked in a 500px-wide browser (narrowest the review browser allows): home, services, solutions, contact, solution builder in both themes; phone menu with Solutions open; search on a touch-size screen (no key hints, Cancel closes it); theme choice carried to the next page with no flash; HRIS demo stays light while the site is dark.
- Not run: `tests/browser/capture.py` (Playwright browsers are not installed in this workspace), so `docs/screenshots/` were not regenerated.

## 24 Dec 2026 · Building AC case selection

- A local JavaScript harness used the example floor response and returned AC-708's readings after AC-711 was already selected. The original script replaced AC-711's chart and inspection form. The corrected script kept AC-711's evidence and focus, showed a retry message on a failed request, and recovered on retry.
- Added a Chromium regression for this request order in `tests/browser/test_ac_prototype_flow.py`. The PR's Actions run records the browser result. Direct Vercel preview review requires access to the deployment.
