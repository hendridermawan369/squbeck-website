# AGENTS.md — instructions for coding agents working on SQUBECK

Read first: PRODUCT_REQUIREMENTS.md, ARCHITECTURE.md, DESIGN.md, BUSINESS_RULES.md, DOMAIN_MODULE_MATRIX.md, DEPLOYMENT.md, TASKS.md.

Non-negotiables
- Never invent clients, testimonials, metrics, contacts or capabilities. A module's status changes only when a working route exists; set `evidence` in `backend/content/catalog.py` and run `python scripts/gen_domain_matrix.py`.
- Portfolio = completed work only. Planned things live under Solutions.
- Synthetic data only in public demos. Keep the SENSITIVE column filter in `scripts/build_demo_data.py`.
- No inline `<script>` or `style=""` (strict CSP). Put JS in `frontend/static/js/`, styles in `site.css`.
- Money: compute in Python/SQL; never let AI produce numbers. Tax/payroll/clinical/legal decisions stay with humans.
- Every admin endpoint uses `Depends(current_admin)`; mutations need the CSRF header.
- Schema changes go through Alembic.

Before claiming done
```bash
python -m pytest -q
python tests/browser/capture.py http://127.0.0.1:8000
python tests/browser/flows.py http://127.0.0.1:8000 <admin-email> <password-file>
```
Record results in QUALITY_GATES.md and update TASKS.md / DEVELOPMENT_ROADMAP.md.
