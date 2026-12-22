"""Interactive regression tests for the phone menu and the demo sidebar drawer, in a real Chromium.

These tap, swipe, press keys and use the browser's Back button; they do not only take pictures or measure overflow.
Widths: 360, 390, 412 and 768 px with touch, plus a 1440 px desktop.

They need Chromium from Playwright (`python -m playwright install chromium`). Without it they are skipped, unless
REQUIRE_BROWSER=1 is set (the CI browser job sets it, so a missing browser fails there instead of passing quietly).
"""

import os
import socket
import threading
import time

import pytest

sync_api = pytest.importorskip("playwright.sync_api")

PHONES = [(360, 740), (390, 844), (412, 915), (768, 1024)]
DESKTOP = (1440, 900)
HRIS = "/portfolio/human-resources-information-system/demo"


# ------------------------------------------------------------------ server and browser (shared with test_ordering_flow.py)

@pytest.fixture(scope="session")
def base_url():
    import uvicorn

    from backend.database import Base, SessionLocal, engine
    from backend.main import app
    from backend.tenancy import ensure_organizations, reset_cache
    Base.metadata.create_all(engine)
    reset_cache()
    with SessionLocal() as db:
        ensure_organizations(db)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    t = threading.Thread(target=server.run, daemon=True)
    t.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.1)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    t.join(timeout=10)


@pytest.fixture(scope="session")
def browser():
    pw = sync_api.sync_playwright().start()
    try:
        b = pw.chromium.launch()
    except Exception as e:  # noqa: BLE001
        pw.stop()
        if os.environ.get("REQUIRE_BROWSER") == "1":
            raise
        pytest.skip(f"Chromium is not installed here: {str(e).splitlines()[0]}")
    yield b
    b.close()
    pw.stop()



def open_page(browser, base_url, path, size, touch=True):
    ctx = browser.new_context(viewport={"width": size[0], "height": size[1]}, has_touch=touch, is_mobile=touch and size[0] < 700,
                              device_scale_factor=2 if touch else 1)
    page = ctx.new_page()
    page.errors = []
    page.on("pageerror", lambda e: page.errors.append(str(e)))
    page.goto(base_url + path, wait_until="networkidle")
    return ctx, page


def swipe(page, x, y, dy, scroller=None):
    """Scroll by real input at (x, y); positive dy shows content further down.

    First a touch scroll gesture. Headless Chromium on Linux may not turn a synthesized touch gesture into a scroll, so
    when nothing moved, the same spot gets mouse-wheel input instead. Both are input events the page receives at that
    point, so a scroller that is covered, inert or locked does not move either way.
    """
    pos = (lambda: js(page, f"document.querySelector({scroller!r}).scrollTop")) if scroller else (lambda: js(page, "scrollY"))
    before = pos()
    cdp = page.context.new_cdp_session(page)
    cdp.send("Input.synthesizeScrollGesture", {"x": x, "y": y, "yDistance": -dy, "gestureSourceType": "touch", "speed": 1600})
    page.wait_for_timeout(250)
    if pos() == before:
        page.mouse.move(x, y)
        page.mouse.wheel(0, dy)
        page.wait_for_timeout(400)


def tap(page, selector):
    """A finger tap at the centre of the element, without Playwright's scroll-into-view (that moves a sticky header's page)."""
    box = page.locator(selector).first.bounding_box()
    assert box, f"{selector} is not on screen"
    page.touchscreen.tap(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    page.wait_for_timeout(120)


def scroll_info(page, selector, x, y):
    return js(page, f"""(() => {{ const n = document.querySelector({selector!r}); const at = document.elementFromPoint({x}, {y});
        return {{ top: n.scrollTop, sh: n.scrollHeight, ch: n.clientHeight, oy: getComputedStyle(n).overflowY,
                 at: at ? at.tagName + '.' + at.className : null, inside: !!at && n.contains(at) }}; }})()""")


def js(page, expr):
    return page.evaluate(expr)


def no_side_scroll(page):
    over = js(page, "document.documentElement.scrollWidth - innerWidth")
    assert over <= 1, f"page is {over}px wider than the screen"


def hit(page, selector):
    """True when a tap at the centre of `selector` lands on that element (nothing covers it)."""
    return js(page, f"""(() => {{ const el = document.querySelector({selector!r}); const r = el.getBoundingClientRect();
        const top = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2); return !!top && (top === el || el.contains(top)); }})()""")


def page_scrolls(page, x, y):
    before = js(page, "scrollY")
    swipe(page, x, y, 400)
    after = js(page, "scrollY")
    js(page, f"scrollTo(0, {before})")
    return after > before


# ------------------------------------------------------------------ public site: phone menu

def menu_state(page):
    return js(page, """(() => ({ open: document.querySelector('[data-mobile-toggle]').getAttribute('aria-expanded') === 'true',
        visible: !document.querySelector('#mobile-nav').hidden, locked: document.documentElement.classList.contains('menu-open'),
        scrim: !!document.querySelector('[data-menu-scrim]') && !document.querySelector('[data-menu-scrim]').hidden,
        inert: document.querySelector('#main').inert }))()""")


def assert_closed(page):
    s = menu_state(page)
    assert s == {"open": False, "visible": False, "locked": False, "scrim": False, "inert": False}, s


@pytest.mark.parametrize("size", PHONES, ids=lambda s: f"{s[0]}px")
def test_phone_menu_opens_scrolls_and_always_lets_go(browser, base_url, size):
    ctx, page = open_page(browser, base_url, "/solutions", size)
    w, h = size
    try:
        toggle = "[data-mobile-toggle]"
        assert page.is_visible(toggle)
        no_side_scroll(page)
        js(page, "scrollTo(0, 700)")
        page.wait_for_timeout(150)
        y0, main_top = js(page, "scrollY"), js(page, "document.querySelector('#main').getBoundingClientRect().top")
        main_width = js(page, "document.querySelector('#main').getBoundingClientRect().width")

        # open: panel under the header, inside the screen, nothing behind it moves
        tap(page, toggle)
        s = menu_state(page)
        assert s["open"] and s["visible"] and s["locked"] and s["scrim"] and s["inert"], s
        assert js(page, "scrollY") == y0
        assert js(page, "document.querySelector('#main').getBoundingClientRect().top") == main_top, "opening the menu moved the page"
        assert js(page, "document.querySelector('#main').getBoundingClientRect().width") == main_width, "opening the menu changed the page width"
        nav, panel = page.locator("[data-nav]").bounding_box(), page.locator("#mobile-nav").bounding_box()
        assert panel["y"] >= nav["y"] + nav["height"], "menu overlaps the sticky header"
        assert panel["x"] >= 0 and panel["x"] + panel["width"] <= w and panel["y"] + panel["height"] <= h, f"menu clipped: {panel}"
        assert hit(page, toggle), "the close button is covered"
        no_side_scroll(page)

        # the menu scrolls by itself; the page behind does not
        tap(page, "#mobile-nav summary")
        page.wait_for_timeout(300)
        assert js(page, "(m => m.scrollHeight > m.clientHeight)(document.querySelector('#mobile-nav'))"), "open group should need scrolling"
        panel = page.locator("#mobile-nav").bounding_box()
        sx, sy = w / 2, panel["y"] + panel["height"] / 2
        swipe(page, sx, sy, 500, "#mobile-nav")
        info = scroll_info(page, "#mobile-nav", sx, sy)
        assert info["top"] > 0, f"menu did not scroll: {info}"
        assert js(page, "scrollY") == y0, "page behind the menu scrolled"

        # tap outside the panel (the backdrop below or beside it) closes it and frees the page
        page.touchscreen.tap(3, h - 4)  # the backdrop shows in the gutter beside and below the panel
        page.wait_for_timeout(120)
        assert_closed(page)
        assert js(page, "scrollY") == y0
        assert page_scrolls(page, w / 2, h / 2), "page does not scroll after closing the menu"

        # repeated taps leave a consistent state
        for _ in range(5):
            tap(page, toggle)
        assert menu_state(page)["open"]
        tap(page, toggle)
        assert_closed(page)

        # Escape closes and returns focus to the toggle
        tap(page, toggle)
        page.keyboard.press("Escape")
        assert_closed(page)
        assert js(page, "document.activeElement.matches('[data-mobile-toggle]')")

        # choosing a route closes the menu; Back returns to a page that is not locked
        tap(page, toggle)
        with page.expect_navigation():
            tap(page, "#mobile-nav a.mobile-nav__link[href='/services']")
        assert page.url.endswith("/services")
        assert_closed(page)
        page.go_back(wait_until="load")
        assert page.url.endswith("/solutions")
        page.wait_for_timeout(200)
        assert_closed(page)
        assert page_scrolls(page, w / 2, h / 2), "page is locked after Back"
        assert hit(page, toggle)

        # reopening after Back works again
        tap(page, toggle)
        assert menu_state(page)["open"]
        tap(page, toggle)
        assert_closed(page)
        assert not page.errors, page.errors
    finally:
        ctx.close()


def test_menu_closes_when_the_screen_becomes_desktop_wide(browser, base_url):
    ctx, page = open_page(browser, base_url, "/", PHONES[3])
    try:
        tap(page, "[data-mobile-toggle]")
        assert menu_state(page)["open"]
        page.set_viewport_size({"width": 1300, "height": 900})
        page.wait_for_timeout(200)
        assert_closed(page)
    finally:
        ctx.close()


def test_desktop_menus_still_work(browser, base_url):
    ctx, page = open_page(browser, base_url, "/solutions", DESKTOP, touch=False)
    try:
        assert not page.is_visible("[data-mobile-toggle]")
        no_side_scroll(page)
        page.click("[aria-controls='mega-solutions']")
        assert page.is_visible("#mega-solutions")
        page.keyboard.press("Escape")
        assert not page.is_visible("#mega-solutions")
        assert not js(page, "document.documentElement.classList.contains('menu-open')")
        assert not page.errors, page.errors
    finally:
        ctx.close()


# ------------------------------------------------------------------ demos: sidebar drawer

def drawer_state(page):
    return js(page, """(() => ({ open: document.querySelector('[data-app]').classList.contains('nav-open'),
        expanded: document.querySelector('[data-app-toggle]').getAttribute('aria-expanded') === 'true',
        scrim: !document.querySelector('[data-app-scrim]').hidden, locked: document.documentElement.classList.contains('app-nav-open'),
        mainInert: document.querySelector('.app-main').inert }))()""")


def assert_drawer_closed(page):
    s = drawer_state(page)
    assert s == {"open": False, "expanded": False, "scrim": False, "locked": False, "mainInert": False}, s


def open_drawer(page):
    tap(page, "[data-app-toggle]")
    page.wait_for_timeout(350)
    s = drawer_state(page)
    assert s["open"] and s["expanded"] and s["scrim"] and s["locked"] and s["mainInert"], s


@pytest.mark.parametrize("size", PHONES, ids=lambda s: f"{s[0]}px")
def test_demo_drawer_reaches_every_item_and_lets_go(browser, base_url, size):
    ctx, page = open_page(browser, base_url, HRIS, size)
    w, h = size
    try:
        page.wait_for_selector("[data-app-toggle]", state="visible")
        no_side_scroll(page)
        open_drawer(page)
        side = page.locator(".sidebar").bounding_box()
        assert side["x"] >= -1 and side["x"] + side["width"] <= w and side["height"] <= h + 1, f"drawer does not fit: {side}"
        card = page.locator(".sidebar__user").bounding_box()
        assert card["y"] + card["height"] <= h + 1, "role card is cut off at the bottom"

        # the list scrolls on its own until the last item sits fully above the role card; the page does not move
        y0 = js(page, "scrollY")
        nav = page.locator(".sidebar nav").bounding_box()
        for _ in range(12):
            last = page.locator(".sidebar nav .nav-item").last.bounding_box()
            if last["y"] + last["height"] <= card["y"]:
                break
            swipe(page, nav["x"] + nav["width"] / 2, nav["y"] + nav["height"] * 0.7, 500, ".sidebar nav")
        last = page.locator(".sidebar nav .nav-item").last.bounding_box()
        info = scroll_info(page, ".sidebar nav", nav["x"] + nav["width"] / 2, nav["y"] + nav["height"] * 0.7)
        assert last["y"] >= nav["y"] - 1 and last["y"] + last["height"] <= card["y"] + 1, f"last menu item is hidden behind the role card: {info}"
        assert js(page, "scrollY") == y0, "page behind the drawer scrolled"
        assert not hit(page, "#app-content"), "content is tappable through the open drawer"

        # choosing an item closes the drawer and opens that view; the page scrolls and can be tapped
        view = page.locator(".sidebar nav .nav-item").last.get_attribute("data-view")
        tap(page, ".sidebar nav .nav-item >> nth=-1")
        page.wait_for_timeout(350)
        assert_drawer_closed(page)
        assert page.is_visible(f"#v-{view}")
        assert page_scrolls(page, w / 2, h * 0.6) or js(page, "document.documentElement.scrollHeight <= innerHeight")

        # backdrop tap, the close button and Escape all close it
        open_drawer(page)
        page.touchscreen.tap(w - 6, h / 2)
        page.wait_for_timeout(350)
        assert_drawer_closed(page)
        open_drawer(page)
        tap(page, "[data-app-close]")
        page.wait_for_timeout(350)
        assert_drawer_closed(page)
        open_drawer(page)
        page.keyboard.press("Escape")
        page.wait_for_timeout(350)
        assert_drawer_closed(page)

        # leave and come back with Back: nothing stays locked
        open_drawer(page)
        page.goto(base_url + "/portfolio", wait_until="load")
        page.go_back(wait_until="load")
        page.wait_for_timeout(300)
        assert_drawer_closed(page)
        open_drawer(page)
        page.keyboard.press("Escape")
        assert not page.errors, page.errors
    finally:
        ctx.close()


@pytest.mark.parametrize("size", [PHONES[0], DESKTOP], ids=["360px", "1440px"])
def test_demo_shows_one_plain_sample_data_note(browser, base_url, size):
    ctx, page = open_page(browser, base_url, HRIS, size, touch=size[0] < 700)
    try:
        text = page.locator("body").inner_text()
        assert text.count("Demo with sample data") == 1
        assert "synthetic" not in text.lower()
        assert "example records, not real people" in text
        note = page.locator("[data-demo-notice]").bounding_box()
        assert note["x"] >= 0 and note["x"] + note["width"] <= size[0], f"note is clipped: {note}"
        assert not page.errors, page.errors
    finally:
        ctx.close()
