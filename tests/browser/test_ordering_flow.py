"""Distributor ordering on a phone, end to end in Chromium: reorder a usual product, add cases from the catalogue,
use the bottom cart bar, pass the server checks and place the order. Skipped without Chromium, like test_mobile_menus.py."""
import pytest

from test_mobile_menus import hit, js, no_side_scroll, open_page, tap

DEMO = "/portfolio/distributor-ordering-portal/demo"


@pytest.mark.parametrize("size", [(360, 740), (412, 915)], ids=["360px", "412px"])
def test_phone_order_from_usual_products_to_confirmation(browser, base_url, size):
    ctx, page = open_page(browser, base_url, DEMO, size)
    w, h = size
    try:
        page.wait_for_selector("[data-usual-list] [data-add-usual]")
        no_side_scroll(page)
        text = page.locator("body").inner_text()
        assert "Rp " in text and "USD" not in text, "prices should be in rupiah only"
        labels = js(page, "[...document.querySelectorAll('[data-dist] option')].map(o => o.textContent)")
        assert len(labels) == len(set(labels)) == 6, labels
        assert page.is_hidden("[data-cart-bar]")

        # one tap on a usual product adds a whole case; the bar at the bottom shows it
        usual_sku = js(page, "document.querySelector('[data-usual-list] [data-add-usual]:not([disabled])').dataset.addUsual")
        tap(page, "[data-usual-list] [data-add-usual]:not([disabled])")
        page.wait_for_selector("[data-cart-bar]:not([hidden])")
        bar = page.locator("[data-cart-bar]").bounding_box()
        assert bar["y"] + bar["height"] <= h and bar["x"] >= 0 and bar["x"] + bar["width"] <= w, f"cart bar off screen: {bar}"
        assert "1 product" in page.inner_text("[data-cart-bar-text]")

        # a different product from the catalogue: two cases
        other = f".prod:has(button[data-add]:not([disabled]):not([data-add={usual_sku!r}]))"
        card = page.locator(other).first
        card.scroll_into_view_if_needed()
        tap(page, f"{other} >> nth=0 >> [data-step='1']")
        tap(page, f"{other} >> nth=0 >> button[data-add]")
        for _ in range(40):  # polled from here: the page's strict CSP refuses Playwright's string predicates
            if page.inner_text("[data-cart-bar-text]").startswith("2 products"):
                break
            page.wait_for_timeout(100)
        assert page.inner_text("[data-cart-bar-text]").startswith("2 products")
        assert not page.is_visible(".prod__err:not(:empty)")

        # the bar opens the review, and the "added" toast never covers it; the server checks pass and the order is placed
        assert js(page, """(() => { const b = document.querySelector('[data-bar-go]').getBoundingClientRect();
            const top = document.elementFromPoint(b.left + b.width / 2, b.top + b.height / 2); return !!top && !!top.closest('[data-bar-go]'); })()"""), "something covers Review order"
        tap(page, "[data-bar-go]")
        page.wait_for_selector(".rule-list")
        rules = page.inner_text(".rule-list")
        assert rules.count("✓") == 3, rules
        assert "Rp " in page.inner_text("[data-quote]")
        # the slide-to-place control also takes Enter, which is how a keyboard or switch user confirms
        page.focus(".slide-confirm .thumb")
        page.keyboard.press("Enter")
        page.wait_for_selector(".confirm-card")
        assert "cases" in page.inner_text(".confirm-card")
        assert page.is_hidden("[data-cart-bar]"), "cart bar should go once the order is placed"
        assert page.is_visible("[data-show-orders]")
        # the next step can be tapped at once: no toast is left on screen, and nothing sits over the confirmation's buttons
        assert page.locator(".toasts .toast").count() == 0, "a toast is still on screen after the order is placed"
        # a phone's sticky header and store bar cover the top of the screen, so bring the buttons to the middle
        js(page, "document.querySelector('.confirm-card [data-show-orders]').scrollIntoView({ block: 'center', behavior: 'instant' })")
        page.wait_for_timeout(100)
        for sel in (".confirm-card [data-show-orders]", ".confirm-card [data-back-shop]"):
            on_top = js(page, f"""(() => {{ const r = document.querySelector({sel!r}).getBoundingClientRect();
                const t = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
                return {{ y: Math.round(r.top), h: Math.round(r.height), vh: innerHeight, top: t ? t.tagName + '.' + t.className : null }}; }})()""")
            assert hit(page, sel), f"something covers {sel} right after the order is placed: {on_top}"
        tap(page, ".confirm-card [data-show-orders]")
        page.wait_for_selector("#v-orders:not([hidden])")
        page.wait_for_selector(".order-card")
        assert "placed in this tab" in page.inner_text(".order-card")
        no_side_scroll(page)
        assert not page.errors, page.errors
    finally:
        ctx.close()


def test_typed_part_cases_become_whole_cases(browser, base_url):
    ctx, page = open_page(browser, base_url, DEMO, (390, 844))
    try:
        page.wait_for_selector("[data-usual-list] [data-add-usual]")
        tap(page, "[data-usual-list] [data-add-usual]:not([disabled])")
        tap(page, "[data-bar-go]")
        page.wait_for_selector(".rule-list")
        sku = js(page, "document.querySelector('[data-cqty]').dataset.cqty")
        # a buyer who types a fraction of a case is rounded to whole cases before the server sees it
        page.fill("[data-cqty]", "1.5")
        page.dispatch_event("[data-cqty]", "change")
        page.wait_for_timeout(500)
        units = js(page, f"JSON.parse(sessionStorage.getItem('sqb-ordering-idr')).cart[{sku!r}]")
        case = js(page, f"fetch('/api/v1/demos/ordering/catalog?q={sku}').then(r => r.json()).then(d => d.items[0].case_size)")
        assert units % case == 0, (units, case)
        assert not page.errors, page.errors
    finally:
        ctx.close()
