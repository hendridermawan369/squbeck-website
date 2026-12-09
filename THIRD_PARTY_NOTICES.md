# THIRD_PARTY_NOTICES

## Runtime (bundled or installed)

| Component | Version | Licence | Use |
|---|---|---|---|
| FastAPI | 0.166.0 | MIT | web framework |
| Uvicorn | 0.54.0 | BSD-3-Clause | local ASGI server |
| Jinja2 | 3.1.6 | BSD-3-Clause | templates |
| SQLAlchemy | 2.1.10 | MIT | ORM |
| Alembic | 1.20.1 | MIT | migrations |
| psycopg (binary) | 3.3.10 | LGPL-3.0 (dynamic linking, unmodified) | PostgreSQL driver |
| itsdangerous | 2.2.0 | BSD-3-Clause | signed session cookie |
| ReportLab (open source) | 5.0.1 | BSD-style | brief PDF |
| D3.js | 7.9.2 | ISC | charts (`frontend/static/vendor/d3.min.js`, self-hosted); Chart.js was removed in theme v2 |
| Instrument Serif (Fontsource) | 5.3.1 | SIL OFL 1.1 | italic accent words, self-hosted |
| openpyxl | 3.1.5 | MIT | reading .xlsx uploads (runtime since Phase 3) |
| python-multipart | 0.0.32 | Apache-2.0 | file uploads |
| Lucide icons (lucide-static) | 1.89.0 | ISC | 13 icons inlined in `components/icons.html` |
| Manrope (Fontsource variable) | 5.3.2 | SIL OFL 1.1 | display font, self-hosted |
| Public Sans (Fontsource) | 5.3.1 | SIL OFL 1.1 | body font, self-hosted |
| IBM Plex Mono (Fontsource) | 5.3.2 | SIL OFL 1.1 | file kept in `static/fonts`; no longer used by the UI since theme v3 |

## Development only

pytest (MIT), Playwright (Apache-2.0), pandas (BSD-3), NumPy (BSD-3), python-calamine (MIT), Pillow (MIT-CMU), pyflakes (MIT).

## Reference repositories named in the master spec (§02)

Taste Skill (Leonxlnx/taste-skill), Anti-Slop (miqdadbadjuber/anti-slop), Impeccable (pbakaus/impeccable), Humanizer (blader/humanizer), Avoid AI Writing (conorbronsdon/avoid-ai-writing).
**Not cloned, installed or executed.** No code from them is in this repository. Their published principles (as described in the spec) were applied as review checklists in QUALITY_GATES.md. Versions/commits: not applicable.

## Design references

Framer Openbrief was used for structure only (section rhythm, numbering, CTA pattern). No markup, text, images or assets were copied. Other references in DESIGN.md were not accessible.

## Brand assets and data

Landscape images in `frontend/static/img/photos/` are original renders made by `scripts/render_landscapes.py` (no third-party photos). SQUBECK logo files supplied by the owner (`frontend/static/img/logo/`). Demo data derived from owner-supplied synthetic workbooks; no real personal or client data.
