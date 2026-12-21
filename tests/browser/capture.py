"""Browser QA: real screenshots, console/CSP errors and horizontal overflow at four widths.

    python tests/browser/capture.py http://127.0.0.1:8000 [--cards-only] [--admin <email> <password-file>]

With --admin, a test client workspace is created through the API (tests/browser/portal_setup.py) and the Client
Portal and admin SaaS pages are captured and checked too.

Writes docs/screenshots/<width>/<page>.png and frontend/static/img/screens/*.png (portfolio card images),
plus docs/screenshots/report.json. Exit code 1 if any page has console errors or overflow.
"""
import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
BASE = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://127.0.0.1:8000"
CARDS_ONLY = "--cards-only" in sys.argv
ADMIN = (sys.argv[sys.argv.index("--admin") + 1], Path(sys.argv[sys.argv.index("--admin") + 2]).read_text().strip()) if "--admin" in sys.argv else None
AUTH_PAGES = {
    "portal-overview": "/portal", "portal-support": "/portal#support", "portal-dashboard": "/portal#dashboard", "portal-workflow": "/portal#workflow",
    "portal-team": "/portal#team", "portal-keys": "/portal#keys", "portal-subscription": "/portal#subscription",
    "admin-subscriptions": "/admin/subscriptions", "admin-support": "/admin/support", "admin-health": "/admin/health",
}
PAGES = {
    "home": "/", "about": "/about", "services": "/services", "solutions": "/solutions",
    "line-engineering": "/solutions/lines/engineering-support-services", "suite-hris": "/solutions/suites/hris",
    "suite-ac-monitoring": "/solutions/suites/building-ac-monitoring", "suite-field-service": "/solutions/suites/engineering",
    "project-hris": "/portfolio/human-resources-information-system",
    "suite-finance": "/solutions/suites/finance", "capability-workforce360": "/solutions/capabilities/workforce360",
    "portfolio": "/portfolio", "portfolio-events": "/portfolio?category=Events",
    "project-work-to-cash": "/portfolio/work-order-to-cash-reconciliation",
    "demo-work-to-cash": "/portfolio/work-order-to-cash-reconciliation/demo",
    "demo-hris": "/portfolio/human-resources-information-system/demo",
    "demo-hris-payroll": "/portfolio/human-resources-information-system/demo#payroll",
    "demo-hris-leave-audit": "/portfolio/human-resources-information-system/demo#leave-audit",
    "demo-ordering": "/portfolio/distributor-ordering-portal/demo",
    "demo-events": "/portfolio/training-and-events-hub/demo",
    "project-company-website": "/portfolio/squbeck-company-website",
    "demo-timeops": "/portfolio/attendance-and-overtime-engine/demo",
    "demo-timeops-exceptions": "/portfolio/attendance-and-overtime-engine/demo#exceptions",
    "demo-school": "/portfolio/school-fee-collection/demo",
    "demo-school-arrears": "/portfolio/school-fee-collection/demo#arrears",
    "demo-clinic": "/portfolio/clinic-and-pharmacy-operations/demo",
    "demo-clinic-reorder": "/portfolio/clinic-and-pharmacy-operations/demo#reorder",
    "demo-clinic-pharmacy": "/portfolio/clinic-and-pharmacy-operations/demo#pharmacy",
    "demo-hris-overview": "/portfolio/human-resources-information-system/demo#overview",
    "demo-work-to-cash-overview": "/portfolio/work-order-to-cash-reconciliation/demo#overview",
    "demo-ordering-cart": "/portfolio/distributor-ordering-portal/demo#cart",
    "contact-from-project": "/contact?project=human-resources-information-system",
    "demo-finsight": "/portfolio/finance-cash-and-budget-insight/demo",
    "demo-finsight-forecast": "/portfolio/finance-cash-and-budget-insight/demo#forecast",
    "demo-hris-manpower": "/portfolio/human-resources-information-system/demo#manpower",
    "demo-payflow": "/portfolio/payroll-calculation-and-approval/demo",
    "demo-payflow-approval": "/portfolio/payroll-calculation-and-approval/demo#approval",
    "demo-servicetrack": "/portfolio/field-service-sla-tracking/demo",
    "demo-stockiq-plan": "/portfolio/multi-warehouse-inventory-planning/demo#plan",
    "demo-salespulse": "/portfolio/sales-performance-and-pipeline/demo",
    "demo-salespulse-pipeline": "/portfolio/sales-performance-and-pipeline/demo#pipeline",
    "demo-docuflow": "/portfolio/vendor-document-intake-and-approval/demo",
    "demo-docuflow-completeness": "/portfolio/vendor-document-intake-and-approval/demo#completeness",
    "demo-databridge": "/portfolio/databridge-excel-import/demo",
    "demo-erp": "/portfolio/procure-to-pay-and-general-ledger/demo", "demo-erp-match": "/portfolio/procure-to-pay-and-general-ledger/demo#match",
    "demo-erp-journal": "/portfolio/procure-to-pay-and-general-ledger/demo#journal", "demo-erp-close": "/portfolio/procure-to-pay-and-general-ledger/demo#close",
    "demo-studio": "/portfolio/dashboard-report-and-workflow-builder/demo", "demo-studio-report": "/portfolio/dashboard-report-and-workflow-builder/demo#report",
    "demo-studio-workflow": "/portfolio/dashboard-report-and-workflow-builder/demo#workflow",
    "project-client-portal": "/portfolio/client-portal-and-saas-operations", "portal-login": "/portal/login",
    "how-we-work": "/how-we-work", "contact": "/contact", "solution-builder": "/solution-builder",
    "privacy": "/privacy", "terms": "/terms", "admin-login": "/admin/login", "not-found": "/this-page-does-not-exist",
}
WIDTHS = [390, 768, 1024, 1440]
# Structural checks only; they do not prove WCAG conformance (manual review is in docs/audits).
A11Y_JS = """() => {
  const vis = e => !e.closest('details:not([open]) > :not(summary)') && !!(e.offsetWidth || e.offsetHeight || e.getClientRects().length);
  const h1 = [...document.querySelectorAll('h1')].filter(vis).length;
  const imgNoAlt = [...document.querySelectorAll('img')].filter(i => !i.hasAttribute('alt')).length;
  const unlabeled = [...document.querySelectorAll('input:not([type=hidden]), select, textarea')].filter(vis).filter(el =>
    !(el.labels && el.labels.length) && !el.getAttribute('aria-label') && !el.getAttribute('aria-labelledby')).map(e => e.id || e.name);
  const nameless = [...document.querySelectorAll('button, a[href]')].filter(vis).filter(el => !(el.innerText.trim() || el.getAttribute('aria-label') || el.querySelector('img[alt]:not([alt=""])'))).length;
  return { multiple_or_missing_h1: h1 === 1 ? 0 : h1, img_without_alt: imgNoAlt, unlabeled_controls: unlabeled.length ? unlabeled : 0, nameless_controls: nameless };
}"""


def settle(page):
    page.wait_for_load_state("networkidle")
    page.evaluate("document.querySelectorAll('.reveal').forEach(e => { e.classList.add('is-in'); e.style.transitionDelay = '0ms'; })")
    page.wait_for_timeout(800)
    page.wait_for_timeout(500)


def sign_in(page):
    """Admin and portal sessions in this browser context (cookies are shared by page.request)."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import portal_setup
    info = portal_setup.setup(BASE, *ADMIN)
    page.request.post(BASE + "/api/v1/auth/login", data={"email": ADMIN[0], "password": ADMIN[1]})
    page.request.post(BASE + "/api/v1/portal/auth/login", data={"workspace": info["workspace"], "email": info["email"], "password": info["password"]})
    return info


def gallery_p7(page, out):
    def shot(slug, key):
        (out / slug).mkdir(exist_ok=True)
        page.wait_for_timeout(900)
        page.screenshot(path=str(out / slug / f"{key}.png"))
    def view(slug, v):
        page.goto(f"{BASE}/portfolio/{slug}/demo#{v}")
        settle(page)
        page.wait_for_selector(f"#v-{v}:not([hidden])")
    e = "procure-to-pay-and-general-ledger"
    page.goto("about:blank")
    view(e, "requisitions"); page.wait_for_selector("[data-rq-table] table"); shot(e, "requisitions")
    view(e, "match"); page.wait_for_selector("[data-mt-table] table"); shot(e, "match")
    view(e, "statements"); page.wait_for_selector("[data-st-pnl] .quote-line"); shot(e, "statements")
    view(e, "close"); page.wait_for_selector("[data-cl-checks] table"); page.evaluate("window.scrollTo(0, 520)"); shot(e, "close")
    st = "dashboard-report-and-workflow-builder"
    view(st, "dashboard"); page.wait_for_selector("[data-dash] .widget svg"); page.wait_for_timeout(1200); shot(st, "dashboard")
    page.get_by_role("button", name="Add widget").click(); page.select_option("#wf-g1", "region"); page.click("[data-wpreview]"); page.wait_for_selector("[data-wprev] svg"); shot(st, "widget")
    page.click("[data-wdlg-close]")
    view(st, "report"); page.wait_for_selector("[data-rb-table] table"); page.wait_for_selector("[data-rb-sub] table"); shot(st, "report")
    view(st, "workflow"); page.wait_for_selector("[data-wf-stepstats] table"); shot(st, "workflow")
    if not ADMIN:
        return
    cp = "client-portal-and-saas-operations"
    (out / cp).mkdir(exist_ok=True)
    page.goto(BASE + "/portal#overview"); settle(page); page.wait_for_selector("[data-ov-tiles] .tile"); shot(cp, "portal")
    page.screenshot(path=str(out / f"{cp}.png"))
    page.goto(BASE + "/portal#support"); settle(page); page.wait_for_selector("[data-tk]"); page.locator("[data-tk]", has_text="SUP-00001").click()
    page.wait_for_selector("[data-tk-msgs] .msg"); shot(cp, "support")
    page.goto(BASE + "/admin/subscriptions"); settle(page); page.locator("[data-t]", has_text="Northwind").click(); page.wait_for_selector("[data-tenant] h3"); shot(cp, "subscriptions")
    page.goto(BASE + "/admin/health"); settle(page); page.wait_for_selector("[data-hc-checks] .health-card"); shot(cp, "health")


def gallery(page, out):
    """Screens for case-study galleries, taken from the running demos."""
    def shot(slug, key):
        (out / slug).mkdir(exist_ok=True)
        page.wait_for_timeout(900)
        page.screenshot(path=str(out / slug / f"{key}.png"))
    def view(slug, v):
        page.goto(f"{BASE}/portfolio/{slug}/demo#{v}")
        settle(page)
        page.wait_for_selector(f"#v-{v}:not([hidden])")
    s = "work-order-to-cash-reconciliation"
    view(s, "review"); page.wait_for_selector(".qrow"); page.locator(".qrow").first.click(); page.wait_for_selector(".chain"); shot(s, "review")
    view(s, "overview"); page.wait_for_selector(".tile__value"); shot(s, "overview")
    view(s, "billing"); page.wait_for_selector(".bill"); shot(s, "billing")
    view(s, "receipts"); page.locator("[data-line]").first.click(); page.wait_for_selector(".cand"); shot(s, "receipts")
    view(s, "exceptions"); page.wait_for_selector("[data-exceptions] table"); shot(s, "exceptions")
    view(s, "reports"); page.wait_for_selector("[data-rp-period] option", state="attached"); page.select_option("[data-rp-period]", index=1)
    page.click("[data-rp-generate]"); page.wait_for_selector("[data-rp-current] .tile"); shot(s, "reports")
    w = "human-resources-information-system"
    view(w, "desk"); page.wait_for_selector(".inbox__item"); page.locator(".inbox__item").nth(3).click(); page.wait_for_selector(".checks"); shot(w, "desk")
    view(w, "overview"); page.wait_for_selector("#v-overview .tile__value"); shot(w, "overview")
    for v in ("organization", "attendance", "payroll", "recruitment"):
        view(w, v); page.wait_for_selector(f"#v-{v} [data-ds-table] table"); shot(w, v)
    view(w, "leave-audit"); page.wait_for_selector("#v-leave-audit [data-rp-period] option", state="attached")
    page.click("#v-leave-audit [data-rp-generate]"); page.wait_for_selector("#v-leave-audit [data-rp-current] .tile"); shot(w, "leave-audit")
    o = "distributor-ordering-portal"
    view(o, "catalog"); page.wait_for_selector(".prod"); shot(o, "catalog")
    page.locator("[data-add]").nth(0).click(); page.locator("[data-add]").nth(1).click()
    view(o, "cart"); page.wait_for_selector("[data-quote] .quote-total"); shot(o, "cart")
    view(o, "orders"); page.wait_for_selector("[data-orders] table"); shot(o, "orders")
    e = "training-and-events-hub"
    view(e, "upcoming"); page.wait_for_selector(".ev"); shot(e, "upcoming")
    view(e, "past"); page.wait_for_selector("[data-ev-chart] svg"); shot(e, "past")
    view(e, "upcoming"); page.wait_for_selector("[data-reg]"); page.locator("[data-reg]", has_text="Register").first.click(); page.fill("#ev-name", "Sample Attendee"); page.fill("#ev-dept", "Finance")
    page.locator("[data-ev-form] button[type=submit]").click(); page.wait_for_timeout(400)
    code = page.evaluate("JSON.parse(sessionStorage.getItem('sqb-events')).regs[0].code")
    view(e, "checkin"); page.fill("[data-ci-code]", code); page.locator("[data-ci-form] button[type=submit]").click(); page.wait_for_selector("[data-ci-result] .alert--ok"); shot(e, "checkin")
    tm = "attendance-and-overtime-engine"
    view(tm, "overview"); page.wait_for_selector("[data-to-tiles] .tile__value"); shot(tm, "overview")
    view(tm, "exceptions"); page.wait_for_selector("[data-ex-table] table"); shot(tm, "exceptions")
    view(tm, "timecard"); page.wait_for_selector("[data-tc-table] table"); shot(tm, "timecard")
    view(tm, "rules"); page.wait_for_selector("[data-shifts] table"); shot(tm, "rules")
    sc = "school-fee-collection"
    view(sc, "overview"); page.wait_for_selector("[data-sc-chart0] svg"); shot(sc, "overview")
    view(sc, "unidentified"); page.wait_for_selector("[data-pay]"); page.locator("[data-pay]").first.click(); page.wait_for_selector("[data-un-cands] .cand"); shot(sc, "unidentified")
    view(sc, "arrears"); page.wait_for_selector("[data-ar-table] table"); shot(sc, "arrears")
    view(sc, "students"); page.wait_for_selector("#v-students [data-ds-table] table"); shot(sc, "students")
    cl = "clinic-and-pharmacy-operations"
    view(cl, "desk"); page.wait_for_selector(".appt"); page.locator(".appt:not([disabled])").first.click(); shot(cl, "desk")
    view(cl, "pharmacy"); page.wait_for_selector(".shelf__item"); shot(cl, "pharmacy")
    for v in ("appointments", "billing", "stock"):
        view(cl, v); page.wait_for_selector(f"#v-{v} [data-ds-table] table"); shot(cl, v)
    view(cl, "reorder"); page.wait_for_selector("[data-re-table] table"); shot(cl, "reorder")
    fs = "finance-cash-and-budget-insight"
    view(fs, "overview"); page.wait_for_selector("[data-fs-chart0] svg"); shot(fs, "overview")
    view(fs, "forecast"); page.wait_for_selector("[data-fc-table] table"); shot(fs, "forecast")
    for v in ("budget", "receivables"):
        view(fs, v); page.wait_for_selector(f"#v-{v} [data-ds-table] table"); shot(fs, v)
    pf = "payroll-calculation-and-approval"
    view(pf, "register"); page.wait_for_selector("[data-rg-table] table"); shot(pf, "register")
    view(pf, "checks"); page.wait_for_selector("[data-ck-table] table"); shot(pf, "checks")
    view(pf, "approval"); page.wait_for_selector("[data-recon] .quote-line"); shot(pf, "approval")
    view(pf, "policy"); page.wait_for_selector("[data-policy] input[name=ot_divisor]"); shot(pf, "policy")
    sv = "field-service-sla-tracking"
    view(sv, "queue"); page.wait_for_selector("[data-st-queue] table"); shot(sv, "queue")
    view(sv, "dispatch"); page.wait_for_selector("[data-tk]"); page.locator("[data-tk]").first.click(); page.wait_for_selector("[data-dp-cands] .cand"); shot(sv, "dispatch")
    view(sv, "performance"); page.wait_for_selector("[data-pf-table] table"); shot(sv, "performance")
    view(sv, "calendar"); shot(sv, "calendar")
    sq = "multi-warehouse-inventory-planning"
    view(sq, "overview"); page.wait_for_selector("[data-si-chart0] svg"); shot(sq, "overview")
    view(sq, "classes"); page.wait_for_selector("[data-matrix] table"); shot(sq, "classes")
    view(sq, "plan"); page.wait_for_selector("[data-pl-table] table"); shot(sq, "plan")
    view(sq, "counts"); page.wait_for_selector("#v-counts [data-ds-table] table"); shot(sq, "counts")
    sp = "sales-performance-and-pipeline"
    view(sp, "overview"); page.wait_for_selector("[data-sp-chart0] svg"); shot(sp, "overview")
    view(sp, "pipeline"); page.wait_for_selector("[data-pi-stale] table"); shot(sp, "pipeline")
    for v in ("reps", "customers"):
        view(sp, v); page.wait_for_selector(f"#v-{v} [data-ds-table] table"); shot(sp, v)
    dfl = "vendor-document-intake-and-approval"
    view(dfl, "intake"); page.wait_for_selector("[data-in-table] table"); shot(dfl, "intake")
    view(dfl, "completeness"); page.wait_for_selector("[data-co-table] table"); shot(dfl, "completeness")
    view(dfl, "approvals"); page.wait_for_selector("[data-ap-table] table"); shot(dfl, "approvals")
    view(dfl, "expiry"); page.wait_for_selector("#v-expiry [data-ds-table] table"); shot(dfl, "expiry")
    c = "squbeck-company-website"
    for key, path in (("home", "/"), ("solutions", "/solutions"), ("builder", "/solution-builder"), ("admin", "/admin/login")):
        page.goto(BASE + path); settle(page); shot(c, key)
    d = "databridge-excel-import"
    view(d, "import"); shot(d, "upload")
    page.click("[data-target] button[data-t=employees]")
    page.set_input_files("[data-file]", str(ROOT / "frontend" / "static" / "samples" / "employees-hr-export.xlsx"))
    page.wait_for_selector("[data-map-card]:not([hidden])"); page.evaluate("document.querySelector('[data-map-card]').scrollIntoView({block:'start'}); window.scrollBy(0,-80)"); shot(d, "mapping")
    page.click("[data-validate]"); page.wait_for_selector("[data-results]:not([hidden]) .tile__value")
    page.evaluate("document.querySelector('[data-v-tiles]').scrollIntoView({block:'start'}); window.scrollBy(0,-80)"); shot(d, "validation")
    page.locator("[data-commit] .thumb").focus(); page.keyboard.press("Enter"); page.wait_for_timeout(800)
    view(d, "history"); page.wait_for_selector("[data-history] table"); shot(d, "history")


def main():
    report = {"base": BASE, "pages": {}}
    failed = False
    with sync_playwright() as p:
        browser = p.chromium.launch()
        # Portfolio card images come from the running demos (1440x900 viewport, top of page).
        ctx = browser.new_context(viewport={"width": 1440, "height": 900}, device_scale_factor=1)
        page = ctx.new_page()
        out = ROOT / "frontend" / "static" / "img" / "screens"
        out.mkdir(parents=True, exist_ok=True)
        # The four flagships are captured mid-task (an item opened) so the card shows the job, not an empty screen.
        flagship_js = {
            "work-order-to-cash": "document.querySelector('[data-qwo]').click()",
            "hris": "[...document.querySelectorAll('[data-req-id]')].find(b => b.querySelector('.flag--fail'))?.click()",
            "distributor-ordering-portal": "document.querySelectorAll('[data-add]')[1].click(); document.querySelectorAll('[data-add]')[4].click()",
            "clinic-and-pharmacy-operations": "const a = document.querySelectorAll('.appt:not([disabled])'); a[0].click(); document.querySelector('[data-do=checkin]').click(); a[1].click()",
        }
        for name, path, sel in [("work-order-to-cash", "/portfolio/work-order-to-cash-reconciliation/demo", ".qrow"),
                                ("hris", "/portfolio/human-resources-information-system/demo", ".inbox__item"),
                                ("distributor-ordering-portal", "/portfolio/distributor-ordering-portal/demo", ".prod"),
                                ("training-and-events-hub", "/portfolio/training-and-events-hub/demo", ".ev"),
                                ("squbeck-company-website", "/", "h1"),
                                ("attendance-and-overtime-engine", "/portfolio/attendance-and-overtime-engine/demo", "[data-to-tiles] .tile__value"),
                                ("school-fee-collection", "/portfolio/school-fee-collection/demo", "[data-sc-chart0] svg"),
                                ("clinic-and-pharmacy-operations", "/portfolio/clinic-and-pharmacy-operations/demo", ".appt"),
                                ("finance-cash-and-budget-insight", "/portfolio/finance-cash-and-budget-insight/demo", "[data-fs-chart0] svg"),
                                ("payroll-calculation-and-approval", "/portfolio/payroll-calculation-and-approval/demo", "[data-rg-table] table"),
                                ("field-service-sla-tracking", "/portfolio/field-service-sla-tracking/demo", "[data-st-queue] table"),
                                ("multi-warehouse-inventory-planning", "/portfolio/multi-warehouse-inventory-planning/demo", "[data-si-chart0] svg"),
                                ("sales-performance-and-pipeline", "/portfolio/sales-performance-and-pipeline/demo", "[data-sp-chart0] svg"),
                                ("vendor-document-intake-and-approval", "/portfolio/vendor-document-intake-and-approval/demo", "[data-in-table] table"),
                                ("procure-to-pay-and-general-ledger", "/portfolio/procure-to-pay-and-general-ledger/demo", "[data-rq-table] table"),
                                ("dashboard-report-and-workflow-builder", "/portfolio/dashboard-report-and-workflow-builder/demo", "[data-dash] .widget svg")]:
            page.goto(BASE + path)
            page.evaluate("sessionStorage.clear()")
            page.reload()
            settle(page)
            page.wait_for_selector(sel)
            page.wait_for_timeout(1200)
            if name in flagship_js:
                page.evaluate("() => { " + flagship_js[name] + " }")
                page.wait_for_timeout(1500)
                page.evaluate("document.querySelectorAll('.toast').forEach(t => t.remove())")
            page.screenshot(path=str(out / f"{name}.png"))
        page.goto(BASE + "/portfolio/databridge-excel-import/demo")
        settle(page)
        page.set_input_files("[data-file]", str(ROOT / "frontend" / "static" / "samples" / "work-orders-export.csv"))
        page.wait_for_selector("[data-map-card]:not([hidden])")
        page.click("[data-validate]")
        page.wait_for_selector("[data-results]:not([hidden]) .tile__value")
        page.wait_for_timeout(900)
        page.evaluate("document.querySelector('[data-v-tiles]').scrollIntoView({block: 'start'}); window.scrollBy(0, -80)")
        page.wait_for_timeout(500)
        page.screenshot(path=str(out / "databridge-import.png"))
        if ADMIN:
            sign_in(page)
        gallery_p7(page, out)
        gallery(page, out)
        ctx.close()
        if CARDS_ONLY:
            browser.close()
            return 0
        for width in WIDTHS:
            ctx = browser.new_context(viewport={"width": width, "height": 900})
            page = ctx.new_page()
            errors = []
            page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda e: errors.append(str(e)))
            folder = ROOT / "docs" / "screenshots" / str(width)
            folder.mkdir(parents=True, exist_ok=True)
            pages = dict(PAGES)
            if ADMIN:
                sign_in(page)
                pages.update(AUTH_PAGES)
            for name, path in pages.items():
                errors.clear()
                if "#" in path:
                    page.goto("about:blank")
                resp = page.goto(BASE + path)
                settle(page)
                overflow = page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
                a11y = page.evaluate(A11Y_JS)
                page.screenshot(path=str(folder / f"{name}.png"), full_page=width in (390, 1440))
                errs = [e for e in errors if "404" not in e or name != "not-found"]
                entry = report["pages"].setdefault(name, {})
                entry[str(width)] = {"status": resp.status, "overflow_px": overflow, "console_errors": errs, "a11y": a11y}
                if errs or overflow > 1 or any(a11y.values()):
                    failed = True
                    print(f"[{width}] {name}: overflow={overflow}px errors={errs[:3]} a11y={a11y}")
            ctx.close()
        browser.close()
    (ROOT / "docs" / "screenshots" / "report.json").write_text(json.dumps(report, indent=2))
    print("FAILED" if failed else "OK: no console errors, no horizontal overflow")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
