"""AC monitoring prototype on a phone and a desktop, in Chromium: pick a unit with an alert, read the reading and rule,
record an inspection, change the tariff. Skipped without Chromium, like test_mobile_menus.py."""
import pytest

from test_mobile_menus import js, no_side_scroll, open_page, tap

PAGE = "/solutions/suites/building-ac-monitoring/prototype"


def press(page, selector, touch):
    """Tap on a phone or tablet, click on a desktop. The control is first brought to the middle of the screen at once:
    the site scrolls smoothly, and a click that has to scroll first sees a moving target."""
    page.locator(selector).first.evaluate("el => el.scrollIntoView({ block: 'center', behavior: 'instant' })")
    page.wait_for_timeout(50)
    tap(page, selector) if touch else page.click(selector)


@pytest.mark.parametrize("size", [(360, 740), (768, 1024), (1440, 900)], ids=["360px", "768px", "1440px"])
def test_alert_inspection_and_tariff(browser, base_url, size):
    touch = size[0] < 1000
    ctx, page = open_page(browser, base_url, PAGE, size, touch=touch)
    try:
        page.wait_for_selector("[data-ac-unit='AC-708']")
        no_side_scroll(page)
        cost_before = page.inner_text("[data-ac-tiles] .ac-tile:nth-child(3) strong")
        assert cost_before.startswith("Rp ")
        # AC-705 has missing intervals, so the floor's kWh and cost say they are recorded, partial totals
        tiles = page.inner_text("[data-ac-tiles]")
        assert "Electricity recorded today" in tiles and "Estimated cost, recorded use" in tiles
        assert "missing on AC-705, not counted" in tiles and "missing intervals excluded" in tiles

        # first screen: a short visible note, the limits behind a named disclosure, and the first figures without scrolling
        assert page.is_visible("text=Example readings, not a live building")
        assert not page.is_visible("text=controller, meter, gateway or PLC")
        first = page.locator("[data-ac-tiles] .ac-tile").first.bounding_box()
        assert first["y"] + first["height"] <= size[1], f"the first figure is below the first screen: {first}"
        press(page, "[data-ac-disclosure] summary", touch)
        assert page.is_visible("text=controller, meter, gateway or PLC")
        press(page, "[data-ac-disclosure] summary", touch)

        # the engineer's case queue opens the unit evidence in the same workspace
        assert page.locator("[data-ac-case]").count() == 5
        press(page, "[data-ac-case='AC-708']", touch)
        page.wait_for_selector(".ac-assessment")
        assessment = page.inner_text(".ac-assessment")
        assert "ENGINEER REVIEW" in assessment and "Next check" in assessment
        assert "not a confirmed fault" in assessment
        no_side_scroll(page)

        # tile, filter and badges agree on "Not enough data"
        tile = int(page.inner_text("[data-ac-tiles] .ac-tile:nth-child(5) strong"))
        assert tile == page.locator("[data-ac-units] [data-ac-gap]").count() == 2
        press(page, "[data-ac-show='insufficient']", touch)
        listed = page.locator("[data-ac-units] [data-ac-unit]")
        for _ in range(30):  # polled from here: the page's strict CSP refuses Playwright's string predicates
            if listed.count() == tile:
                break
            page.wait_for_timeout(100)
        assert listed.count() == tile and page.locator("[data-ac-units] [data-ac-gap]").count() == tile
        assert sorted(page.locator("[data-ac-units] [data-ac-gap]").all_inner_texts()) == ["Check not run", "Missing readings"]
        press(page, "[data-ac-show='all']", touch)
        for _ in range(30):
            if listed.count() == 12:
                break
            page.wait_for_timeout(100)
        assert listed.count() == 12

        press(page, "[data-ac-unit='AC-708']", touch)
        page.wait_for_selector(".ac-alert")
        detail = page.inner_text("[data-ac-detail]")
        assert "Reading:" in detail and "Possible causes, not confirmed" in detail and "Recommended check" in detail
        assert detail.count("Reading:") == 2  # R2 and R4
        # both charts carry a numbered y-axis with its unit, labels big enough to read, and a text summary
        axes = js(page, "[...document.querySelectorAll('[data-ac-detail] .ac-chart__axis')].map(t => t.textContent)")  # SVG text has no innerText
        assert "kW" in axes and "°C" in axes and {"0", "16", "32"} <= set(axes), axes
        smallest = js(page, "Math.min(...[...document.querySelectorAll('[data-ac-detail] .ac-chart__axis')].map(t => t.getBoundingClientRect().height))")
        assert smallest >= 9, f"chart labels render {smallest}px tall"
        assert page.inner_text("[data-ac-summary='kw']").startswith("Peak ")
        assert "averaged" in page.inner_text("[data-ac-summary='temp']")
        no_side_scroll(page)

        page.locator(".ac-alert").first.locator("summary").click()
        form = page.locator(".ac-alert").first.locator("form")
        form.locator("input[name=technician]").fill("Dewi")
        form.locator("textarea[name=found]").fill("Filter clogged; cleaned it")
        form.locator("select[name=outcome]").select_option("Fixed")
        form.locator("button[type=submit]").click()
        page.wait_for_selector(".ac-record")
        assert "Inspection: Fixed" in page.inner_text(".ac-record")
        assert "Inspection recorded" in page.inner_text("[data-ac-case='AC-708']")

        # a unit without enough readings says so instead of raising alerts
        press(page, "[data-ac-unit='AC-705']", touch)
        page.wait_for_selector(".ac-insufficient")
        assert "No alert today" in page.inner_text("[data-ac-detail]")

        page.fill("[data-ac-tariff]", "2900")
        page.click("[data-ac-tariff-form] button[type=submit]")
        for _ in range(40):  # polled from here: the page's strict CSP refuses Playwright's string predicates
            if page.inner_text("[data-ac-tiles] .ac-tile:nth-child(3) strong") != cost_before:
                break
            page.wait_for_timeout(100)
        assert "Rp 2.900" in page.inner_text("[data-ac-tiles]")
        assert not page.errors, page.errors
    finally:
        ctx.close()

def test_late_readings_do_not_replace_the_selected_case(browser, base_url):
    ctx, page = open_page(browser, base_url, PAGE, (1440, 900), touch=False)
    earlier_url = "**/api/v1/demos/ac/units/AC-708/readings"
    pending = []
    page.route(earlier_url, lambda route: pending.append(route))
    try:
        with page.expect_request(earlier_url):
            press(page, "[data-ac-case='AC-708']", touch=False)
        press(page, "[data-ac-case='AC-711']", touch=False)
        page.wait_for_selector(".ac-detail__head h2:has-text('AC-711')")

        # The first unit responds only after the second unit is already displayed.
        assert len(pending) == 1
        with page.expect_response(earlier_url) as earlier:
            pending[0].continue_()
        assert earlier.value.finished() is None
        # Give the client a paint after it reads the response body.
        js(page, "new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(() => resolve())))")

        assert page.url.endswith("#AC-711")
        assert page.locator("[data-ac-case][aria-current='true']").get_attribute("data-ac-case") == "AC-711"
        assert page.locator(".ac-detail__head h2").inner_text().startswith("AC-711")
        assert page.locator("[data-ac-detail] [data-ac-inspect]").first.get_attribute("data-unit") == "AC-711"
        assert not page.errors, page.errors
    finally:
        ctx.close()
