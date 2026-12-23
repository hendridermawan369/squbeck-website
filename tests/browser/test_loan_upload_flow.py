"""HRIS Loan Upload & Report in Chromium on a phone and a desktop: check the example file, see ready and rejected rows,
add the ready loans to this tab's report. Skipped without Chromium, like test_mobile_menus.py."""
import pytest

from test_mobile_menus import js, no_side_scroll, open_page, tap

PAGE = "/portfolio/human-resources-information-system/demo#loans"


def press(page, selector, touch):
    page.locator(selector).first.evaluate("el => el.scrollIntoView({ block: 'center', behavior: 'instant' })")
    page.wait_for_timeout(50)
    tap(page, selector) if touch else page.click(selector)


def wait_text(page, selector, text, tries=50):
    for _ in range(tries):  # polled from here: the page's strict CSP refuses Playwright's string predicates
        if text in page.inner_text(selector):
            return
        page.wait_for_timeout(100)
    raise AssertionError(f"{text!r} never appeared in {selector}: {page.inner_text(selector)[:300]}")


@pytest.mark.parametrize("size", [(360, 740), (1440, 900)], ids=["360px", "1440px"])
def test_example_file_is_checked_and_ready_rows_join_the_report(browser, base_url, size):
    touch = size[0] < 1000
    ctx, page = open_page(browser, base_url, PAGE, size, touch=touch)
    try:
        page.wait_for_selector("#v-loans:not([hidden]) [data-loan-upload]")
        wait_text(page, "[data-loan-report]", "All types")
        assert "Uploaded in this tab" in page.inner_text("[data-loan-report]")
        press(page, "[data-loan-example]", touch)
        wait_text(page, "[data-loan-result]", "5 of 8 row(s) ready")
        result = page.inner_text("[data-loan-result]")
        assert result.count("Rejected") >= 3 and "N2" in result and "N4" in result and "U2" in result
        no_side_scroll(page)
        press(page, "[data-loan-add]", touch)
        wait_text(page, "[data-loan-report]", "Uploaded loans stay in this browser tab")
        total = page.locator("[data-loan-report] tr.is-total").inner_text()
        assert "5 · USD 9,900.00" in total, total
        assert js(page, "JSON.parse(sessionStorage.getItem('sqb-hr-loan-uploads')).length") == 5
        assert page.is_visible("[data-loan-clear]")
        # adding the same file again adds nothing twice
        assert page.locator("[data-loan-add]").count() == 0
        press(page, "[data-loan-clear]", touch)
        wait_text(page, "[data-loan-report]", "All types")
        assert js(page, "JSON.parse(sessionStorage.getItem('sqb-hr-loan-uploads')).length") == 0
        no_side_scroll(page)
        assert not page.errors, page.errors
    finally:
        ctx.close()
