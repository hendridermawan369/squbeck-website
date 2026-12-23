"""Phone screenshots for a before/after review of the menus, the Solutions pages and a demo's first screen.

    python tests/browser/mobile_shots.py <base-url> <out-dir>

Uses only selectors that exist before and after the phone-menu change, so the same script can photograph main and a
branch. Pictures only; the behaviour is tested in tests/browser/test_mobile_menus.py.
"""
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE, OUT = sys.argv[1].rstrip("/"), Path(sys.argv[2])
OUT.mkdir(parents=True, exist_ok=True)
SIZES = [(360, 740), (412, 915)]
HRIS = "/portfolio/human-resources-information-system/demo"
SHOTS = [
    ("solutions", "/solutions", None),
    ("solutions-status", "/solutions", "#suites"),
    ("suite-hris", "/solutions/suites/hris", None),
    ("suite-hris-modules", "/solutions/suites/hris", "#mods"),
    ("line-engineering", "/solutions/lines/engineering-support-services", None),
    ("menu-open", "/solutions", "menu"),
    ("menu-solutions-open", "/solutions", "menu+solutions"),
    ("hris-demo", HRIS, None),
    ("hris-drawer", HRIS, "drawer"),
    ("hris-drawer-scrolled", HRIS, "drawer+end"),
    ("ac-suite", "/solutions/suites/building-ac-monitoring", None),
    ("ac-prototype", "/solutions/suites/building-ac-monitoring/prototype", None),
    ("ac-prototype-alert", "/solutions/suites/building-ac-monitoring/prototype#AC-708", "wait"),
    ("ordering-demo", "/portfolio/distributor-ordering-portal/demo", None),
]

with sync_playwright() as pw:
    browser = pw.chromium.launch()
    for w, h in SIZES:
        for name, path, what in SHOTS:
            ctx = browser.new_context(viewport={"width": w, "height": h}, device_scale_factor=2, is_mobile=True, has_touch=True)
            page = ctx.new_page()
            page.goto(BASE + path, wait_until="networkidle")
            page.wait_for_timeout(400)
            if what and what.startswith("#"):
                page.locator(what).scroll_into_view_if_needed()
                page.evaluate(f"document.querySelector('{what}').scrollIntoView({{block: 'start'}})")
                page.wait_for_timeout(300)
            elif what == "wait":
                page.wait_for_timeout(600)
            elif what and what.startswith("menu"):
                page.tap("[data-mobile-toggle]")
                if "solutions" in what:
                    page.tap("#mobile-nav summary")
                page.wait_for_timeout(400)
            elif what and what.startswith("drawer"):
                page.tap("[data-app-toggle]")
                page.wait_for_timeout(450)
                if "end" in what:
                    page.evaluate("(n => n.scrollTop = n.scrollHeight)(document.querySelector('.sidebar nav'))")
                    page.wait_for_timeout(200)
            page.screenshot(path=str(OUT / f"{w}-{name}.png"))
            ctx.close()
    # Desktop first screens for the engineering redesign, alongside the phone comparisons.
    for name, path in [
        ("line-engineering", "/solutions/lines/engineering-support-services"),
        ("ac-suite", "/solutions/suites/building-ac-monitoring"),
        ("ac-prototype", "/solutions/suites/building-ac-monitoring/prototype"),
    ]:
        ctx = browser.new_context(viewport={"width": 1366, "height": 900}, device_scale_factor=1)
        page = ctx.new_page()
        page.goto(BASE + path, wait_until="networkidle")
        page.screenshot(path=str(OUT / f"1366-{name}.png"))
        ctx.close()
    browser.close()
print(f"wrote {len(SIZES) * len(SHOTS) + 3} pictures to {OUT}")
