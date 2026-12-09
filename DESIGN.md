# DESIGN

## 1. Product context

Public marketing site for an independent B2B software studio, plus two embedded operational demos and a private admin. Three visual modes share one token set:

| Mode | Where | Principle |
|---|---|---|
| Editorial marketing | `/`, `/about`, `/services`, `/solutions`, `/portfolio`, `/how-we-work` | Openbrief-style rhythm: numbered sections, hairline rules, large type, few colours |
| Operational app | `/portfolio/*/demo`, `/admin` | Information density first: compact grid, tables, KPIs with period and basis |
| Forms | `/contact`, `/solution-builder` | One question group per step, visible labels, inline errors, nothing hidden behind hover |

## 2. Reference review (spec §09)

What was actually reviewed, and how. The workspace network blocks most design sites, so only the Openbrief reference could be inspected, and only its structure (text and markup), not its rendered styling.

| Reference | Reviewed? | Principle taken | Applied in SQUBECK | Changed for the brand | Reason |
|---|---|---|---|---|---|
| Framer Openbrief — https://ovo-openbrief.framer.website (user-supplied) and the marketplace listing | Structure only, via fetched page text on 9 Dec 2026. Screenshot attempt blocked by network policy. | Section numbering "(01)…(06)", eyebrow labels above headings, hero with two CTAs and a status note, numbered services, "first ninety days" approach, principles list, closing CTA, three-column footer | Home sections (01)–(06), `section_head` macro, hero note about paid pilots, process strip, 90-day outline on How We Work, closing `cta_band` | Removed: stats row (240+, 94%), logo strip "Trusted by…", partner portraits, landscape photo, ratings, "Available Q1" status, insights grid. Replaced the photo with a real demo screenshot. | Spec forbids unverifiable stats, team photos and testimonials; a software studio's evidence is working software |
| Refero Styles, 21st.dev, Dribbble, Framer Pretty, Framer Iris, Recent, Collect UI, Spotted in Prod | Not reviewed (blocked from this workspace) | — | — | — | Recorded as a limitation; to be reviewed in a later pass with browser access. No claims are made about them. |

## 3. Tokens (single source: `frontend/static/css/site.css` `:root`)

Spec tokens, unchanged: Ink `#14212B`, Petrol `#145E63`, Paper `#F7F7F2`, White, Slate `#64748B`, Border `#DCE2E5`, Success `#15803D`, Warning `#B45309`, Danger `#B91C1C`, Information `#1D4ED8`.

Derived tokens (added, with reason):

| Token | Value | Why |
|---|---|---|
| `--text-2` | `#4A5868` | Secondary text. Spec Slate on Paper measures 4.43:1 (fails AA for body text); `--text-2` measures 6.77:1. Slate is kept for non-text marks (chart bars). |
| `--petrol-deep` | `#0E4549` | Hover state for petrol links/buttons |
| `--petrol-tint` | `#E3EEEE` | Selected rows/choices; petrol-deep on tint = 9.0:1 |
| `--paper-2` | `#EFEFE8` | Recessed panels, bar tracks |

Measured contrast (script in QUALITY_GATES.md): ink/paper 15.2, petrol/paper 6.95, white/ink 16.4, warning/white 5.0, danger/white 6.5, footer text/ink 10.7.

Colour is functional only: petrol = primary action and "Functional Demo"; warning = waiting/at risk; danger = exceptions/exits; info = tested. No decorative section colours, gradients, glass or glow.

## 4. Typography

Manrope (variable, display), Public Sans (body/UI), IBM Plex Mono (section numbers, status labels, KPI values with tabular numerals). All self-hosted woff2 (OFL-1.1), `font-display: swap`, system fallbacks. Display sizes use `clamp()`; body 16px/1.6; line length capped at ~60–70ch.

## 5. Layout and components

- Spacing scale 4/8/12/16/24/32/48/64/96. Container 1240px with fluid gutter.
- Editorial grid: 180px label column + content (`.section-head`, `.split`); collapses to one column ≤760px.
- Rows (`.rows`) instead of cards for lists; cards only for project screenshots and app panels. Radius 4–12px by role; shadow only on floating elements (mega menu, hero screenshot, dialog).
- Status badge (`status` macro) everywhere a capability is mentioned.
- Demo shell: dark bar with logo, Back to Portfolio, Independent Demo label + data date, Reset, View case study, Discuss a pilot.

## 6. Motion

Only interaction feedback: hover transitions (200ms), chevron rotation, 300ms chart animation. `prefers-reduced-motion` disables all transitions and chart animation. No parallax, counters or perpetual animation.

## 7. Dashboards (spec §13)

- Work-to-cash is **operational**: queues with actions first, overview KPIs with basis ("median of N invoices, last 90 days").
- Workforce is **analytical**: reporting-date control, filters, drill-down table, history chart.
- Chart choice by purpose: bars for monthly amounts and movement, line for median lag and headcount, horizontal bars for ageing and category comparison. Every chart has a "Show data table" alternative and an `aria-label`.
- KPI colours follow meaning (exceptions red, ageing amber); increases are not automatically green.

## 8. Screenshots

`docs/screenshots/{390,768,1024,1440}/*.png` are produced by `tests/browser/capture.py` from the running app; `docs/screenshots/flows/` by `tests/browser/flows.py`. Portfolio card images in `frontend/static/img/screens/` come from the same run.

## 9. Open design items

- Review the eight blocked references when browsing is available; record findings here.
- Decide whether the logo's lime accent should enter the UI palette (currently logo-only).
- Dark theme: not offered. The spec allows it only if complete on every page.
