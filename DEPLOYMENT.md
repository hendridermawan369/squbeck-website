# DEPLOYMENT

Target: public site on **Vercel** (Preview deployments for work branches, Production for `main`), inquiries and admin data in **managed PostgreSQL** (Neon via the Vercel Marketplace, or any Postgres with a pooled connection string).

## Status on 13 Dec 2026

| Item | State |
|---|---|
| GitHub repository `hendridermawan369/squbeck-website` (private) | Pushed; GitHub Actions green (pytest + PostgreSQL migrations) |
| Vercel project `squbeck-website` (Hobby), region sin1, Production URL https://squbeck-website.vercel.app | Deployed from `main` (6bbbf87); build applied all migrations to Neon |
| Neon database (Free, via Vercel Marketplace) | Connected; note it is attached to Production **and** Preview — give Preview its own database before using preview branches |
| Checks on the Production URL | `/api/v1/health` = ok / `inquiry_storage: ready`; capture.py on all public pages × 4 widths: 0 console errors, 0 overflow; no runtime errors in Vercel |
| Still open | Admin sign-in and an inquiry round-trip checked by the owner; redeploy persistence check; email provider (EMAIL_PROVIDER=none); preview SECRET_KEY and preview database; custom domain; Pro plan before commercial use |

Deployment-specific URLs (`squbeck-website-<hash>-….vercel.app`) stay behind Vercel Authentication; the production domain is public.

## 1. GitHub (one time)

1. Test locally first. Windows: double-click `RUN_TESTS.bat` (after `START_SERVER.bat` has run once). macOS/Linux: `.venv/bin/python -m pip install -r requirements-dev.txt && .venv/bin/python -m pytest -q`. All tests must pass.
2. Create an empty private repository on github.com, e.g. `squbeck-website` (no README, no licence, no .gitignore).
3. A project extracted from the zip has no git history. In the project folder:
   ```bash
   git init -b main
   git add .
   git status            # must NOT list .env, storage/, *.db or *_DEMO_SQUBECK.xlsx (.gitignore blocks them)
   git commit -m "SQUBECK website"
   git remote add origin https://github.com/<you>/squbeck-website.git
   git push -u origin main
   ```
4. GitHub then runs `.github/workflows/tests.yml` on every push: the full test suite on SQLite, and the migrations (upgrade, downgrade one step, upgrade) plus an app start on PostgreSQL 16. See the **Actions** tab; deploy only on a green check.

## 1b. How changes are released (history on GitHub)

1. Work on a branch (`redesign/...`, `fix/...`), never directly on `main`.
2. Push the branch: Vercel builds a **Preview** deployment for it automatically.
3. Open a pull request into `main`. The description lists what changed and the checks that were run; GitHub Actions runs pytest and the PostgreSQL migration check.
4. Check the Preview URL (release checklist below), then merge. Merging deploys **Production**.
4b. Preview builds skip database migrations (a preview may share the production database) and run without a SECRET_KEY if none is set for Preview. Set a separate Preview database plus `MIGRATE_ON_PREVIEW=1` to test migrations on previews.
5. Tag the merge commit `vYYYY.MM.DD-N` and publish a GitHub Release with the matching CHANGELOG.md entry.

So every update is visible on GitHub in three places: *Pull requests* (what and why), *Releases* (what shipped when) and CHANGELOG.md.

## 2. Vercel project

1. Plan: the site is commercial. Vercel positions **Pro** for professional and business use: USD 20/month per developer seat, including USD 20 of usage credit, then pay-as-you-go. Viewer seats are free. Check Vercel's fair-use terms before using Hobby for anything commercial.
2. Vercel dashboard → Add New → Project → import the GitHub repo. Framework preset: **Other**/FastAPI is detected from `pyproject.toml` (`entrypoint = "backend.main:app"`). Leave build/output settings empty; the build command comes from `[tool.vercel.scripts]`.
3. Git: Production Branch = `main`. Every other branch and every pull request gets a Preview Deployment automatically.

## 3. Database (separate for Preview and Production)

1. Vercel → Storage → Marketplace → **Neon** → create database `squbeck-prod`, connect to the project for the **Production** environment only.
2. Create a second database `squbeck-preview`, connect it to **Preview** only. Preview builds then migrate and write only the preview database.
3. The integration injects `DATABASE_URL` (or `POSTGRES_URL`); the app accepts either and adds the psycopg driver. Prefer the **pooled** connection string.
4. Cost (checked 9 Dec 2026): Neon Free = USD 0 (per project 100 CU-hours/month and 1 GB storage); Launch is usage-based (USD 0.106 per CU-hour plus storage, no monthly minimum). An inquiry site fits comfortably in Free at first.

## 4. Environment variables (Vercel → Settings → Environment Variables)

| Name | Production | Preview | Notes |
|---|---|---|---|
| `SECRET_KEY` | unique 48+ chars | **different** 48+ chars | `python -c "import secrets;print(secrets.token_urlsafe(48))"`. Build fails without it. |
| `DATABASE_URL` | from Neon prod | from Neon preview | set by the integration |
| `ADMIN_EMAIL` | your admin email | test admin email | |
| `ADMIN_PASSWORD_HASH` | hash of a strong password | hash of a different password | `python scripts/hash_password.py` (prompts, never echoes) |
| `SITE_URL` | `https://<your-domain>` | leave empty (falls back to `VERCEL_URL`) | used for canonical links, sitemap, origin check |
| `CONTACT_EMAIL` | optional | optional | shown on the site only when set |
| `WHATSAPP_NUMBER` | optional | optional | international form, digits only (e.g. `6281234567890`); adds the WhatsApp button and contact link only when set |
| `SHOW_API_DOCS` | `false` | `true` | OpenAPI at `/api/docs` |
| `APP_ENV` | not needed | not needed | derived from `VERCEL_ENV` |
| `EMAIL_PROVIDER` | `resend` or `smtp` | `console` or `none` | `none` keeps messages queued in the outbox; `console` only logs them |
| `EMAIL_FROM` | `SQUBECK <no-reply@your-domain>` | same | the domain must be verified with the provider (SPF/DKIM) |
| `RESEND_API_KEY` or `SMTP_HOST`/`SMTP_PORT`/`SMTP_USER`/`SMTP_PASSWORD` | provider credentials | test credentials or none | port 465 uses TLS, other ports STARTTLS |
| `NOTIFY_EMAILS` | who receives new-inquiry emails | optional | can also be set on the SQUBECK organization in `/admin/organizations`; if nobody is set, `ADMIN_EMAIL` receives them |
| `CRON_SECRET` | 32+ random chars | different, or empty to disable | Vercel sends it as `Authorization: Bearer …` to `/api/v1/cron/tick` |
| `NARRATIVE_AI` / `ANTHROPIC_API_KEY` / `NARRATIVE_MODEL` | `false` until tested | `false` | optional AI rewrite of management summaries; every number is checked against the figures. Leave off unless the owner decides to send figures to the model provider |

Never put secrets in `vercel.json`, the repo, or build logs.

## 5. Release checklist (run on the Preview URL, then on the Production URL)

```bash
python tests/browser/flows.py https://<url> <admin-email> <file-with-admin-password>
python tests/browser/capture.py https://<url>
curl -s https://<url>/api/v1/health      # expect "inquiry_storage":"ready"
```
Then trigger **Redeploy** in Vercel and confirm the inquiries from the first run are still listed in `/admin` (persistence check). Record results in QUALITY_GATES.md. Only then call the site live.

## 6. Domain

Vercel → Settings → Domains → add `squbeck.<tld>`; create the DNS records Vercel shows (A/ALIAS for apex, CNAME for `www`). HTTPS certificates are automatic. Set `SITE_URL` to the final domain and redeploy.

## 7. Scheduled jobs and long-running work

`vercel.json` declares one cron: `GET /api/v1/cron/tick` daily at 01:15 UTC (08:15 WIB). Vercel sends `Authorization: Bearer $CRON_SECRET`; without `CRON_SECRET` the route answers 503 and does nothing. Cron jobs run on Production deployments only. Hobby accounts allow daily crons; Pro allows more frequent schedules if ever needed.

One tick (idempotent; a second run in the same period does nothing):
1. generates due ReportPilot schedules (day of month reached and the latest complete month not yet generated) and queues the draft emails with PDF/Excel/PowerPoint attachments (4 MB cap; larger files are left for download);
2. sends queued email (up to 50), retrying failures after 5, 10, 20, 40 minutes, then marking them Failed;
3. deletes public-demo imports, templates and reports older than 24 hours;
4. moves subscriptions through their lifecycle (renewal reminders, past due, suspension after the grace period, trial end) and emails the billing contact;
5. drops monitoring events older than 30 days.

Admins can run the same work from `/admin/reports` → **Run due jobs now**. Each tick takes a few seconds for a handful of schedules, well inside `maxDuration` (30 s). If schedules grow to dozens of organizations, move report generation to a worker (Vercel Queues, or a small worker on Render/Fly/Railway reading the same Postgres) and keep the tick as the trigger.

## 8. Migrations

- Locally: `python -m alembic revision --autogenerate -m "<change>"`, review the file, `python -m alembic upgrade head`.
- On Vercel: `scripts/vercel_build.py` runs `alembic upgrade head` during each build against that environment's database. Write migrations to be backward compatible (add columns nullable first) because the previous deployment keeps serving until the new one is promoted.

## 9. Rollback

- Code: Vercel → Deployments → pick the last good Production deployment → **Instant Rollback** (or `git revert` + push).
- Database: Neon keeps point-in-time history (restore window depends on plan); create a branch at a timestamp before the bad migration and repoint `DATABASE_URL`. For destructive migrations, write a manual `downgrade()` and test it on the preview database first.

## 10. Local development

Windows: double-click `START_SERVER.bat` (creates `.venv`, installs, copies `.env.example` → `.env`, migrates SQLite, starts on http://localhost:8000). macOS/Linux: `./start_server.sh`. To sign in to `/admin` locally, put `ADMIN_EMAIL` and an `ADMIN_PASSWORD_HASH` in `.env`. Or create one from the terminal: `python scripts/create_admin.py you@example.com` (also `--list`, `--disable`, `--enable`); against production, run it with `DATABASE_URL` set to the production database.

## 11. Operations for client workspaces (Phase 7)

- **Monitoring**: point an uptime monitor at `GET /healthz` (200 when the database answers). `/admin/health` shows database latency, email outbox, last cron tick, unhandled errors in 24 h, subscriptions, support targets, tenant exports and the demo store. Alerting from the uptime monitor and Vercel's log drains is the owner's choice of provider; nothing is wired yet.
- **Backups**: enable the managed PostgreSQL provider's point-in-time recovery (Neon keeps history by plan). In addition, export each active workspace monthly from `/admin/health` (signed JSON) and keep the files outside the provider. Test a restore each quarter: it creates `<slug>-restored`, inactive.
- **Support**: tickets arrive in `/admin/support` and by email to `NOTIFY_EMAILS`; first-response targets are business hours per plan. A written process (who answers, hours, escalation) is needed before the first paid workspace.
- **MCP**: the endpoint is `https://<domain>/mcp`. Workspace owners create keys in the portal. Give an AI host the URL and the key as a Bearer token; the host must support Streamable HTTP with JSON responses.

