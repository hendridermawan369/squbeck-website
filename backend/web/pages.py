"""Server-rendered public pages (Jinja2). Interactivity is progressive JavaScript on top."""
from __future__ import annotations

import os
import time
from pathlib import Path

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, PlainTextResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates

from ..config import ROOT, settings
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import ClientUser, Organization
from ..portal_auth import RANK
from ..portal_auth import read as portal_read
from ..security import read_session
from ..content import catalog as c
from ..api import acmon
from ..schemas import AI_HOSTS, BUDGETS, CHARTS, COMPANY_SIZES, DASHBOARD_TYPES, DATA_SOURCES, DEPLOYMENTS, FEATURES, REPORT_FORMATS, TIMELINES

templates = Jinja2Templates(directory=str(ROOT / "frontend" / "templates"))
templates.env.globals.update(
    catalog=c, settings=settings, CAP_GROUP_NAME=c.CAP_GROUP_NAME, year=date.today().year, GROUP_NAME=c.GROUP_NAME, suite_status=c.suite_status,
    status_class=lambda s: "status--" + s.lower().replace(" ", "-"), status_label=c.status_label, type_label=c.type_label,
    # cache-busting for /static/css and /static/js (they are cached for a day): a new deploy means new URLs
    asset_v=(os.environ.get("VERCEL_GIT_COMMIT_SHA") or str(int(time.time())))[:8],
)
templates.env.tests["contains"] = lambda seq, item: item in (seq or [])
router = APIRouter(include_in_schema=False)

PAGES = {  # path -> (template, title, description)
    "/": ("pages/home.html", None, "Hendri builds small, tested systems for the work between the spreadsheet and the report. It starts with one workflow that is late today."),
    "/about": ("pages/about.html", "About", "SQUBECK is Hendri's one-person software studio: who builds it, how the work is done, and what the site will not claim."),
    "/services": ("pages/services.html", "Services", "Discovery and paid pilots, custom applications, integration, dashboards, report automation and support."),
    "/solutions": ("pages/solutions.html", "Solutions", f"Four business lines, {len(c.SUITES)} business suites and ten reusable capabilities, each with its real implementation status."),
    "/portfolio": ("pages/portfolio.html", "Portfolio", "Completed work only: independent demo projects with sample data, with working demos where they exist."),
    "/how-we-work": ("pages/how_we_work.html", "How We Work", "From one delayed workflow to a paid pilot, implementation and optional subscription."),
    "/contact": ("pages/contact.html", "Contact", "Describe the workflow you want to fix. You get a reference number and a copy of your message."),
    "/solution-builder": ("pages/builder.html", "Describe Your Project", "Choose modules across any business area, describe your data and reporting, and download a project brief."),
    "/privacy": ("pages/privacy.html", "Privacy Policy", "How SQUBECK handles information submitted through this website."),
    "/terms": ("pages/terms.html", "Terms of Use", "Terms for using the SQUBECK website and its demos."),
}


_OG_DIR = Path(__file__).resolve().parents[2] / "frontend" / "static" / "img" / "og"


def render(request: Request, template: str, status_code: int = 200, **ctx) -> HTMLResponse:
    return templates.TemplateResponse(request, template, {"path": request.url.path, **ctx}, status_code=status_code)


def _page(path: str):
    template, title, desc = PAGES[path]

    def view(request: Request):
        extra = {}
        if path == "/solution-builder":
            extra = {"opts": {"data_sources": DATA_SOURCES, "features": FEATURES, "dashboard_types": DASHBOARD_TYPES, "charts": CHARTS,
                              "formats": REPORT_FORMATS, "sizes": COMPANY_SIZES, "budgets": BUDGETS, "timelines": TIMELINES,
                              "deployments": DEPLOYMENTS, "ai_hosts": AI_HOSTS}}
        if path == "/portfolio":
            cat = request.query_params.get("category")
            cat = c.CATEGORY_ALIASES.get(cat, cat)
            extra = {"active_category": cat if cat in c.PORTFOLIO_CATEGORIES else None}
        if path in ("/contact", "/solution-builder"):
            extra["ctx_project"] = c.PROJECT_BY_SLUG.get(request.query_params.get("project") or "")
            topic = request.query_params.get("topic") or ""
            extra["ctx_topic"] = topic if topic in {x["name"] for x in (*c.BUSINESS_LINES, *c.SERVICES)} else None
        return render(request, template, title=title, description=desc, **extra)
    return view


for _path in PAGES:
    router.add_api_route(_path, _page(_path), methods=["GET"], response_class=HTMLResponse)


@router.get("/solutions/lines/{slug}", response_class=HTMLResponse)
def line_detail(request: Request, slug: str):
    line = c.LINE_BY_SLUG.get(slug) or _404()
    # A line with a headline is known by it (Engineering Support & Services = Building AC Monitoring); keep both in the title.
    title = f"{line['headline']} · {line['name']}" if line.get("headline") else line["name"]
    return render(request, "pages/line_detail.html", title=title, description=line.get("meta") or line["handoff"], line=line,
                  ac_floor=acmon.floor_view(acmon.DEFAULT_TARIFF) if slug == "engineering-support-services" else None)


@router.get("/solutions/suites/{slug}", response_class=HTMLResponse)
def suite_detail(request: Request, slug: str):
    suite = c.SUITE_BY_SLUG.get(slug) or _404()
    return render(request, "pages/suite_detail.html", title=f"{suite['name']} suite", description=suite["summary"], suite=suite,
                  sample=c.SAMPLES.get(suite["sample"]), status=c.suite_status(suite),
                  ac_floor=acmon.floor_view(acmon.DEFAULT_TARIFF) if slug == "building-ac-monitoring" else None)


@router.get("/solutions/suites/building-ac-monitoring/prototype", response_class=HTMLResponse)
def ac_prototype(request: Request):
    """One floor of cassette AC units on example readings. Not connected to any building; see backend/api/acmon.py."""
    return render(request, "pages/ac_prototype.html", title="AC monitoring prototype · Building AC Monitoring",
                  description="Run status, electricity use, estimated cost, unusual-pattern alerts and inspection records for one floor "
                              "of cassette AC units, on example readings. Not connected to any building.",
                  suite=c.SUITE_BY_SLUG["building-ac-monitoring"])


@router.get("/solutions/capabilities/{slug}", response_class=HTMLResponse)
def capability_detail(request: Request, slug: str):
    cap = c.CAP_BY_SLUG.get(slug) or _404()
    return render(request, "pages/capability_detail.html", title=cap["name"], description=cap["does"], cap=cap)


@router.get("/portfolio/{slug}", response_class=HTMLResponse)
def project_detail(request: Request, slug: str):
    project = c.PROJECT_BY_SLUG.get(slug) or _404()
    og = f"/static/img/og/og-{slug}.jpg"
    og_image = og if (_OG_DIR / f"og-{slug}.jpg").is_file() else None
    # A project may have its own case-study layout (pages/case_studies/<slug>.html); otherwise the shared one.
    own = ROOT / "frontend" / "templates" / "pages" / "case_studies" / f"{slug}.html"
    tpl = f"pages/case_studies/{slug}.html" if own.is_file() else "pages/project_detail.html"
    return render(request, tpl, title=project["title"], description=project["subtitle"], project=project,
                  og_image=og_image, og_image_alt=f'{project["title"]}: screenshot of the SQUBECK demo')


@router.get("/portfolio/{slug}/demo", response_class=HTMLResponse)
def project_demo(request: Request, slug: str):
    project = c.PROJECT_BY_SLUG.get(slug) or _404()
    if not project["demo"]:
        raise HTTPException(404)
    return render(request, f"demos/{slug}.html", title=f"Demo: {project['title']}", description=project["subtitle"], project=project,
                  noindex=False)


@router.get("/admin/login", response_class=HTMLResponse)
def admin_login(request: Request):
    if read_session(request):
        return RedirectResponse("/admin", status_code=303)
    return render(request, "admin/login.html", title="Admin sign in", description="", noindex=True)


@router.get("/admin", response_class=HTMLResponse)
def admin_home(request: Request):
    # Cheap signature check to keep anonymous visitors out of the shell. Data endpoints
    # still authorise every call against the database.
    if not read_session(request):
        return RedirectResponse("/admin/login", status_code=303)
    return render(request, "admin/inquiries.html", title="Inquiries", description="", noindex=True, admin_tab="inquiries")


ADMIN_PAGES = {"organizations": "Organizations", "reports": "Scheduled reports", "outbox": "Email outbox", "subscriptions": "Subscriptions",
               "support": "Support desk", "health": "Health and backups"}


@router.get("/admin/{tab}", response_class=HTMLResponse)
def admin_tab(request: Request, tab: str):
    if tab not in ADMIN_PAGES:
        raise HTTPException(404)
    if not read_session(request):
        return RedirectResponse("/admin/login", status_code=303)
    return render(request, f"admin/{tab}.html", title=ADMIN_PAGES[tab], description="", noindex=True, admin_tab=tab)


@router.get("/portal/login", response_class=HTMLResponse)
def portal_login(request: Request):
    return render(request, "portal/login.html", title="Client Portal sign in", description="", noindex=True)


@router.get("/portal/invite/{token}", response_class=HTMLResponse)
def portal_invite(request: Request, token: str):
    return render(request, "portal/invite.html", title="Set your password", description="", noindex=True, token=token)


@router.get("/portal", response_class=HTMLResponse)
def portal_home(request: Request, db: Session = Depends(get_db)):
    data = portal_read(request)
    user = db.get(ClientUser, data.get("uid")) if data else None
    if not user or not user.is_active or user.organization_id != data.get("org"):
        return RedirectResponse("/portal/login", status_code=303)
    org = db.get(Organization, user.organization_id)
    return render(request, "portal/app.html", title=f"{org.name} · Client Portal", description="", noindex=True, user=user, org=org,
                  csrf=data.get("csrf", ""), can_edit=RANK[user.role] >= RANK["manager"], is_owner=user.role == "owner")


@router.get("/robots.txt", response_class=PlainTextResponse)
def robots():
    return "User-agent: *\nDisallow: /admin\nDisallow: /portal\nDisallow: /api/\nDisallow: /mcp\nSitemap: " + settings.site_url.rstrip("/") + "/sitemap.xml\n"


@router.get("/sitemap.xml")
def sitemap():
    base = settings.site_url.rstrip("/")
    paths = [p for p in PAGES] + [f"/solutions/lines/{b['slug']}" for b in c.BUSINESS_LINES] + \
        [f"/solutions/suites/{s['slug']}" for s in c.SUITES] + [f"/solutions/capabilities/{x['slug']}" for x in c.CAPABILITIES] + \
        [f"/portfolio/{p['slug']}" for p in c.PROJECTS] + [f"/portfolio/{p['slug']}/demo" for p in c.PROJECTS if p["demo"]]
    body = "".join(f"<url><loc>{base}{p}</loc></url>" for p in paths)
    return Response(f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{body}</urlset>',
                    media_type="application/xml")


def _404():
    raise HTTPException(404)
