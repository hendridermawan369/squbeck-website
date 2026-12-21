# DESIGN

> **Theme v2 (9 Dec 2026, owner direction).** The owner rejected the first, spec-token look as too plain and supplied references: the Openbrief hero (photo panel, serif accent word, lime pill CTA with arrow disc, glass availability card), a clinic/pharmacy back-office dashboard (sidebar with grouped menus, lime KPI cards, bar charts with value labels, receipt cards with action buttons), a micro-interaction set, and a content board with pill navigation. Explicit owner requirements outrank DESIGN.md (spec §04), so v2 replaces the palette below with the **logo palette** and adds the components listed in §10. Sections 3–7 describe v1 and remain valid where not overridden.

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
- Dark theme: offered on the public pages since 21 Dec 2026 (see §13). Demo applications, admin and client portal stay light.

## 10. Theme v2 (current)

| Element | Decision | Reference it follows |
|---|---|---|
| Palette | Logo colours: ink `#0F1E17`, forest `#1E3D2E` / `#2F6B45`, lime `#C6F165` (+ tints `#DDF7A6`, `#F2FAE1`), paper `#F4F3EE`. Lime is a background/accent only, never small text on light backgrounds. | Logo pack README; Openbrief and clinic dashboard both use dark green + lime |
| Type | Manrope / Public Sans kept; **Instrument Serif italic** (OFL) for one accent word in hero headlines | Openbrief "*shape* what's next" |
| Navigation | Floating rounded pill bar; Search button opens a command palette (Ctrl/⌘+K) | Openbrief nav; "Command palette" reference |
| Hero | Rounded photo panel, gradient overlay, chip eyebrow, lime CTA with arrow disc, glass card "Paid pilots for one workflow" with real demo thumbnails instead of partner portraits | Openbrief hero |
| Imagery | `frontend/static/img/photos/hero.jpg`, `fields.jpg` are **original renders** (`scripts/render_landscapes.py`), because no photo library is reachable from the build workspace. Replace them with licensed photographs of the same size (e.g. Unsplash licence permits commercial use) without code changes. Product screenshots stay the main evidence. | Openbrief landscape photo |
| Showcase | Real demo screenshot framed over a landscape, with liquid-tab switcher | Clinic dashboard video framing |
| App shell (all demos) | 264px sidebar with collapsible groups, icons, counts and a role chip; sticky top bar with breadcrumb, bell, data date, Reset, Case study, CTA; lime gradient KPI tiles; 18px-radius cards; receipt-style cards with a primary action | Clinic dashboard ("Klinik" references) |
| Charts | **D3.js v7** (`static/js/charts.js`): grouped bars with value labels and a hover highlight band, bars + line on a right axis, rounded horizontal bars, area trend. Every chart keeps an aria-label and a "Show data table" alternative. Lime bars fall below 3:1 against white, so values are labelled directly on the bars and listed in the table. | d3js.org; clinic revenue charts |
| Micro-interactions | Accordion (one open), liquid tabs, toast stack with undo countdown ring, slide to confirm (Enter/Space on the thumb is the keyboard path), bell ring with badge, command palette, tilt cards. All respect `prefers-reduced-motion`. Not used: pull-to-refresh, pattern unlock, streak, dynamic island, voice record (no matching task on this site). | Interaction reference grid |

## 11. Theme v3 polish (owner feedback, 9 Dec 2026, evening)

| Feedback | Change |
|---|---|
| "Font yang kaku" (monospace labels) | IBM Plex Mono removed from the UI. `--font-mono` now maps to Public Sans with tabular figures; eyebrows became sentence-case pills; status badges are soft pills; section numbers use Manrope. |
| "Ctrl K" on the Search button | Removed. The shortcut still works and is listed inside the palette footer. |
| Square shapes (inputs, tables, candidates) | Inputs 14px radius with a lime focus ring and custom chevron; tables, definition lists, module groups, rows, pipeline steps and candidate cards are rounded cards. |
| No transitions | Hero entrance (image settles, text staggers), page-head entrance, scroll reveal (IntersectionObserver, only for content below the fold so nothing above it flickers), header shadow on scroll, mega menu / popover / dialog drop-in, accordion height animation, app view fade, staggered tiles and cards, table row fade, button press. All disabled under `prefers-reduced-motion`. Cross-document View Transitions were tried and dropped: they abort on fast redirects and log errors. |
| Empty areas, need assets | Page heads now pair the text with a photo panel and glass card (About, Services, Solutions, How We Work, Contact, Portfolio, Builder) using four original landscape renders; 37 Lucide icons for suites, capabilities and business lines; flow chips on business-line cards; case studies gained galleries of 4–5 real screenshots per demo with a lightbox. |

## 12. Pass 4 (owner feedback, 10 Dec 2026)
- Fonts unchanged (Manrope headings, Public Sans text).
- HRIS sidebar groups follow the module structure of established HRIS products (Core HR, Time Management, Payroll, Claims & Loans, Talent, Recruitment, Reports). Every module view uses one pattern: filters → four KPI tiles → two D3 charts → paged table; employee IDs open a profile dialog.
- Reports have two formats: portrait monthly management report, landscape audit register with coloured finding codes.
- Ordering: product cards with category-tinted icon tiles, quantity stepper, slide-to-place. Events: date badge cards with seat fill bars, ticket cards, check-in desk.


## Editorial layer (Dec 2026)

Public pages move to an editorial layout, page by page (About, Services and Portfolio first; Home, How We Work and Contact next).
- Grid: `.ed-grid`, 12 columns. Section label in columns 1–3, content in 4–12; full-width media in 1–12. One column below 1000px.
- Type: page title `clamp(2.6rem, 6.2vw, 5.4rem)`; section title `clamp(1.9rem, 3.6vw, 3rem)`; statement `clamp(1.55rem, 2.9vw, 2.45rem)`; body 1.0625rem/1.65, max 64ch; lede max 46ch.
- Rhythm: `--ed-space` between sections (120px desktop, 56px mobile); a 1px rule at the top of each section on the content edge; the closing call to action has a 2px ink rule instead of a dark card.
- Pictures: real screenshots of the demos; stock photos are not used on these pages. No founder photo is shown because none has been provided.
- Motion may move content but never hides it (no opacity in `rise` or `.reveal`).
- Demo applications keep their own job-specific layouts (`apps.css`).

## 13. Mobile header and dark theme (owner feedback, 21 Dec 2026)

| Feedback | Change |
|---|---|
| Huge chevrons under Solutions and Portfolio in the phone menu | The `summary` icons had no size; now 18px and they rotate when a group opens. One group open at a time. |
| Phone menu looked like a raw link list | Groups with small labels (Business lines, Business suites, Reusable capabilities, Browse by category), chips for the long suite and capability lists, 54px top-level rows, CTAs at the bottom. The page behind does not scroll while the menu is open. |
| "↑↓ move · Enter open · Esc close" in search on a phone | Hidden on touch screens and below 761px. A Cancel button closes search there. The input no longer draws a second bordered box inside the search row. |
| Day and night mode like other sites | `static/css/dark.css` + `static/js/theme-init.js`. Sun/moon button in the header. Order: the visitor's saved choice, then the device setting, then light. The theme is set in `<head>` before paint, so there is no flash; no inline script (CSP). |
| Look professional on phones | Header on phones: logo, then search, theme and menu as round 40px buttons; hamburger that turns into a close mark. |

Dark tokens remap the shared ones: `--white` is the surface, `--ink` the text, so components follow without their own rules. Text on lime uses `--on-lime` and text on photographs stays `#fff`. Contrast: text 15.9:1, secondary text 8.6:1, links 11:1 on the dark page colour.
