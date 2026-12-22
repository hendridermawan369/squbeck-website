"""SQUBECK web application entrypoint (local: uvicorn backend.main:app; Vercel: tool.vercel.entrypoint)."""
from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from .api import acmon, admin, admin_ops, auth, clinic, cron, databridge, demos, docuflow, erp, finsight, hrdesk, hris, inquiries, mcp, payflow, portal, public, reportpilot, saas_admin, salespulse, school, servicetrack, showcase, stockiq, studio, timeops
from .config import ROOT, settings
from .web import pages

log = logging.getLogger("squbeck")

app = FastAPI(title="SQUBECK API", version="1.0.0",
              docs_url="/api/docs" if settings.show_docs else None, redoc_url=None,
              openapi_url="/api/openapi.json" if settings.show_docs else None)

CSP = ("default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; font-src 'self'; "
       "connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'; object-src 'none'")


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    h = response.headers
    h.setdefault("Content-Security-Policy", CSP)
    h.setdefault("X-Content-Type-Options", "nosniff")
    h.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    h.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    h.setdefault("X-Frame-Options", "DENY")
    if not settings.is_dev:
        h.setdefault("Strict-Transport-Security", "max-age=63072000; includeSubDomains")
    if request.url.path.startswith(("/api/v1/admin", "/api/v1/auth", "/admin", "/api/v1/portal", "/portal", "/mcp")):
        h["Cache-Control"] = "no-store"
    if request.url.path.startswith("/api/v1/inquiries") or request.url.path.startswith("/api/v1/briefs"):
        h["Cache-Control"] = "no-store"
    return response


def _wants_html(request: Request) -> bool:
    return not request.url.path.startswith("/api/") and "text/html" in request.headers.get("accept", "text/html")


@app.exception_handler(StarletteHTTPException)
async def http_error(request: Request, exc: StarletteHTTPException):
    if request.url.path.startswith("/admin") and exc.status_code == 401:
        return RedirectResponse("/admin/login")
    if request.url.path.startswith("/portal") and exc.status_code == 401:
        return RedirectResponse("/portal/login")
    if _wants_html(request):
        tpl = "pages/404.html" if exc.status_code == 404 else "pages/error.html"
        return pages.render(request, tpl, status_code=exc.status_code, title="Page not found" if exc.status_code == 404 else "Error",
                            description="", code=exc.status_code, noindex=True)
    return JSONResponse({"detail": exc.detail}, status_code=exc.status_code, headers=getattr(exc, "headers", None))


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    errors = []
    for e in exc.errors():
        loc = ".".join(str(x) for x in e.get("loc", []) if x not in ("body",))
        msg = str(e.get("msg", "Invalid value")).removeprefix("Value error, ")
        errors.append({"field": loc, "message": msg})
    return JSONResponse({"detail": "Please check the highlighted fields.", "errors": errors}, status_code=422)


def record_error(path: str, exc: Exception) -> None:
    """Best effort: store the error for the admin health page. Never raises."""
    from .database import SessionLocal
    from .models import AppEvent
    if SessionLocal is None:
        return
    try:
        with SessionLocal() as db:
            db.add(AppEvent(level="error", kind="unhandled", path=path[:200], detail={"type": type(exc).__name__, "message": str(exc)[:200]}))
            db.commit()
    except Exception:  # noqa: BLE001
        log.exception("Could not record the error event.")


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):
    log.exception("Unhandled error on %s", request.url.path)
    record_error(request.url.path, exc)
    if _wants_html(request):
        return pages.render(request, "pages/error.html", status_code=500, title="Error", description="", code=500, noindex=True)
    return JSONResponse({"detail": "Something went wrong on our side. Nothing was lost; please retry."}, status_code=500)


for r in (acmon.router, mcp.router, erp.router, studio.router, portal.router, saas_admin.router, public.router, inquiries.router, auth.router, admin.router, admin_ops.router, cron.router, timeops.router, school.router, clinic.router, finsight.router, payflow.router, servicetrack.router, stockiq.router, salespulse.router, docuflow.router, demos.router, hrdesk.router, hris.router, showcase.router, databridge.router, reportpilot.router, pages.router):
    app.include_router(r)

app.mount("/static", StaticFiles(directory=str(ROOT / "frontend" / "static")), name="static")


@app.get("/healthz", include_in_schema=False)
def healthz():
    """Uptime probe: 200 when the database answers, 503 otherwise. No details are exposed."""
    from sqlalchemy import text
    from .database import SessionLocal
    if SessionLocal is None:
        return JSONResponse({"status": "no-database"}, status_code=503)
    try:
        with SessionLocal() as db:
            db.execute(text("SELECT 1"))
        return JSONResponse({"status": "ok"}, headers={"Cache-Control": "no-store"})
    except Exception:  # noqa: BLE001
        return JSONResponse({"status": "unavailable"}, status_code=503, headers={"Cache-Control": "no-store"})


@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    return RedirectResponse("/static/img/logo/favicon.ico", status_code=307)
