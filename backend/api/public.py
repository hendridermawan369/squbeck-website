from __future__ import annotations

from fastapi import APIRouter, HTTPException

from ..config import settings
from ..content import catalog as c

router = APIRouter(prefix="/api/v1", tags=["catalog"])


@router.get("/health")
def health():
    return {"status": "ok", "env": settings.env, "inquiry_storage": "ready" if settings.storage_ready else "not configured"}


@router.get("/solutions")
def solutions():
    return {
        "statuses": c.STATUSES,
        "business_lines": [{k: b[k] for k in ("slug", "name", "scope", "status", "status_note")} for b in c.BUSINESS_LINES],
        "suites": [{"slug": s["slug"], "name": s["name"], "group": s["group"], "group_name": c.GROUP_NAME[s["group"]],
                    "summary": s["summary"], "status": c.suite_status(s)} for s in c.SUITES],
        "capabilities": [{k: x[k] for k in ("slug", "name", "tagline", "group", "status", "status_note")} for x in c.CAPABILITIES],
        "layers": c.LAYERS,
    }


@router.get("/solutions/suites/{slug}")
def suite(slug: str):
    s = c.SUITE_BY_SLUG.get(slug)
    if not s:
        raise HTTPException(404, "Suite not found.")
    return {**{k: v for k, v in s.items() if k != "module_groups"},
            "module_groups": [{"name": g, "modules": mods} for g, mods in s["module_groups"]], "status": c.suite_status(s)}


@router.get("/modules")
def modules():
    return {"groups": c.GROUPS, "modules": c.module_catalog(), "business_lines": [{"slug": b["slug"], "name": b["name"], "status": b["status"],
            "suites": b["suites"], "capabilities": b["capabilities"]} for b in c.BUSINESS_LINES]}


@router.get("/services")
def services():
    return {"services": c.SERVICES}


@router.get("/projects")
def projects(category: str | None = None):
    items = [p for p in c.PROJECTS if not category or category in p["categories"]]
    return {"categories": c.PORTFOLIO_CATEGORIES, "projects": items}
