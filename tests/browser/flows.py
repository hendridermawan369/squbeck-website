"""End-to-end browser flows against a running deployment.

    python tests/browser/flows.py <base-url> <admin-email> <admin-password-file>

Covers: keyboard navigation, mobile menu, contact submission, the 8-step Solution Builder with
cross-area modules and MCP, admin search/note/status, demo-from-portfolio click-through, matching,
reset, and the 404 page. Prints PASS/FAIL per flow; exit code 1 on any failure.
"""
import sys
import re
import time
import traceback
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

BASE = sys.argv[1].rstrip("/")
ADMIN_EMAIL = sys.argv[2]
ADMIN_PW = Path(sys.argv[3]).read_text().strip()
SHOTS = Path(__file__).resolve().parents[2] / "docs" / "screenshots" / "flows"
SHOTS.mkdir(parents=True, exist_ok=True)
results, refs = [], {}


def flow(name):
    def wrap(fn):
        def run(browser):
            ctx = browser.new_context(viewport={"width": 1366, "height": 900})
            page = ctx.new_page()
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            try:
                fn(page)
                assert not errors, errors
                results.append((name, "PASS", ""))
            except Exception as e:  # noqa: BLE001
                page.screenshot(path=str(SHOTS / f"FAIL-{name}.png"))
                results.append((name, "FAIL", f"{e}\n{traceback.format_exc(limit=2)}"))
            finally:
                ctx.close()
        run.__name__ = name
        return run
    return wrap


@flow("keyboard-navigation")
def keyboard(page):
    page.goto(BASE + "/")
    page.keyboard.press("Tab")
    expect(page.locator(".skip")).to_be_focused()
    page.keyboard.press("Enter")
    for _ in range(3):
        page.keyboard.press("Tab")
    page.goto(BASE + "/")
    btn = page.get_by_role("button", name="Solutions")
    btn.focus()
    page.keyboard.press("Enter")
    expect(page.locator("#mega-solutions")).to_be_visible()
    page.keyboard.press("Escape")
    expect(page.locator("#mega-solutions")).to_be_hidden()
    expect(btn).to_be_focused()


@flow("mobile-menu")
def mobile(page):
    page.set_viewport_size({"width": 390, "height": 844})
    page.goto(BASE + "/")
    page.get_by_role("button", name="Menu").click()
    page.locator("#mobile-nav summary", has_text="Portfolio").click()
    page.locator("#mobile-nav a", has_text="All work").click()
    expect(page).to_have_url(BASE + "/portfolio")


@flow("contact-submit")
def contact(page):
    page.goto(BASE + "/contact")
    page.get_by_role("button", name="Send message").click()
    expect(page.locator(".alert--error")).to_be_visible()
    page.fill("#c-name", "Browser Test")
    page.fill("#c-email", "browser.test@example.com")
    page.fill("#c-company", "Flow Test Ltd")
    page.select_option("#c-topic", label="Engineering Support & Services")
    page.fill("#c-message", "Completed jobs wait about two weeks before invoicing. We want to test a pilot.")
    page.check("input[name=consent]")
    page.get_by_role("button", name="Send message").click()
    ref = page.locator(".confirm .ref")
    expect(ref).to_have_text(__import__("re").compile(r"SQB-\d{4}-[A-Z2-9]{6}"))
    refs["contact"] = ref.inner_text()
    page.screenshot(path=str(SHOTS / "contact-confirmation.png"))


@flow("solution-builder-cross-area-mcp")
def builder(page):
    page.goto(BASE + "/solution-builder?kind=proposal&line=engineering-support-services")
    expect(page.locator("[data-kind-label]")).to_contain_text("request a proposal")
    page.fill("[data-mod-filter]", "cash matching")
    page.locator("label.choice:visible", has_text="Cash Matching & Exceptions").click()
    page.fill("[data-mod-filter]", "work orders")
    page.locator("label.choice:visible", has_text="Work Orders").first.click()
    page.fill("[data-mod-filter]", "")
    expect(page.locator("[data-basket]")).to_contain_text("2 modules from 2 areas")
    page.get_by_role("button", name="Continue").click()
    page.get_by_role("button", name="Continue").click()  # empty step 2 -> error
    expect(page.locator("[data-errors] .alert--error")).to_be_visible()
    page.fill("#company", "Flow Test Engineering")
    page.fill("#country", "Indonesia")
    page.fill("#industry", "Electrical maintenance")
    page.select_option("#company_size", "51-200")
    page.fill("#system_users", "30")
    page.fill("#current_process", "Technicians send photos by WhatsApp, finance invoices from Excel weekly.")
    page.get_by_role("button", name="Continue").click()
    page.locator('[data-step="3"] label.choice', has_text="Excel").first.click()
    page.get_by_role("button", name="Continue").click()
    page.locator('[data-step="4"] label.choice', has_text="Invoice export and payment reconciliation").click()
    for _ in range(2):
        page.get_by_role("button", name="Continue").click()
    page.get_by_role("button", name="Continue").click()  # step 7
    page.select_option("#budget", "Not sure yet")
    page.select_option("#timeline", "Within 3 months")
    page.select_option("#deployment", "Our own cloud account")
    page.locator('[data-step="7"] label.choice', has_text="Server in our environment").click()
    page.locator('[data-step="7"] label.choice', has_text="Claude").click()
    page.locator('[data-step="7"] label.choice', has_text="Write").click()
    page.get_by_role("button", name="Continue").click()
    expect(page.locator("[data-errors]")).to_contain_text("human approval")
    page.fill("#mcp_approval", "Any invoice line change needs Finance approval.")
    page.fill("#b-name", "Builder Flow")
    page.fill("#b-email", "builder.flow@example.com")
    page.check("[data-builder] input[name=consent]")
    page.get_by_role("button", name="Continue").click()
    brief = page.locator("[data-brief]")
    expect(brief).to_contain_text("Cross-area combination")
    expect(brief).to_contain_text("MCP server hosted in the client's environment")
    with page.expect_download() as dl:
        page.get_by_role("button", name="Download PDF").click()
    assert dl.value.suggested_filename.endswith(".pdf")
    page.screenshot(path=str(SHOTS / "builder-review.png"), full_page=True)
    page.get_by_role("button", name="Submit proposal request").click()
    ref = page.locator(".confirm .ref")
    expect(ref).to_be_visible()
    refs["builder"] = ref.inner_text()
    page.screenshot(path=str(SHOTS / "builder-confirmation.png"))


@flow("admin-review")
def admin(page):
    page.goto(BASE + "/admin")
    expect(page).to_have_url(BASE + "/admin/login")
    page.fill("#l-email", ADMIN_EMAIL)
    page.fill("#l-pass", "wrong-password")
    page.get_by_role("button", name="Sign in").click()
    expect(page.locator(".alert--error")).to_contain_text("incorrect")
    page.fill("#l-pass", ADMIN_PW)
    page.get_by_role("button", name="Sign in").click()
    expect(page).to_have_url(BASE + "/admin")
    ref = refs.get("builder")
    assert ref, "builder flow did not produce a reference"
    page.fill("[data-q]", ref)
    page.locator(f'[data-ref="{ref}"]').click()
    expect(page.locator("[data-detail]")).to_contain_text("MCP requirement recorded")
    page.select_option("#ns", "Discovery")
    page.get_by_role("button", name="Update status").click()
    expect(page.locator(f'[data-ref="{ref}"]')).to_contain_text("Discovery")
    page.locator(f'[data-ref="{ref}"]').click()
    page.fill("#note", "Browser test note")
    page.get_by_role("button", name="Save note").click()
    expect(page.locator("[data-detail]")).to_contain_text("Browser test note")
    page.screenshot(path=str(SHOTS / "admin-detail.png"), full_page=True)
    page.get_by_role("button", name="Sign out").click()
    expect(page).to_have_url(BASE + "/admin/login")
    assert page.request.get(BASE + "/api/v1/admin/inquiries").status == 401


@flow("admin-organizations-schedules-outbox")
def admin_ops(page):
    page.goto(BASE + "/admin/login")
    page.fill("#l-email", ADMIN_EMAIL)
    page.fill("#l-pass", ADMIN_PW)
    page.get_by_role("button", name="Sign in").click()
    expect(page).to_have_url(BASE + "/admin")
    page.locator(".admin-tabs a", has_text="Organizations").click()
    expect(page).to_have_url(BASE + "/admin/organizations")
    name = f"Browser Test Client {int(time.time())}"
    page.locator(".add-box summary").click()
    page.fill("#on-name", name)
    page.select_option("#on-cur", "IDR")
    page.fill("#on-mail", "finance@client.test")
    page.get_by_role("button", name="Add organization").click()
    expect(page.locator("[data-org-detail] #oe-name")).to_have_value(name)
    page.fill("#bn-code", "JKT-01"); page.fill("#bn-name", "Jakarta branch"); page.fill("#bn-reg", "DKI Jakarta")
    page.get_by_role("button", name="Add branch").click()
    expect(page.locator("[data-org-detail] table")).to_contain_text("Jakarta branch")
    page.locator(".admin-tabs a", has_text="Reports").click()
    page.locator(".add-box summary").click()
    page.select_option("#sn-org", label=name)
    page.select_option("#sn-src", "leave_audit")
    page.fill("#sn-rec", "hr.manager@client.test")
    page.locator("[data-fmt-opts] input[value=pptx]").check()
    page.get_by_role("button", name="Add schedule").click()
    row = page.locator("[data-schedules] tr", has_text=name)
    expect(row).to_contain_text("PDF, XLSX, PPTX")
    row.get_by_role("button", name="Run now").click()
    expect(page.locator("[data-runs] table")).to_contain_text("Annual leave audit")
    page.locator("[data-approve]").first.click()
    page.fill("#ap-name", "HR Manager")
    page.locator("[data-ap-slide] .thumb").focus()
    page.keyboard.press("Enter")
    expect(page.locator("[data-runs] table")).to_contain_text("Approved · HR Manager")
    with page.expect_download() as dl:
        page.locator("[data-runs] a", has_text="PowerPoint").first.click()
    assert dl.value.suggested_filename.endswith(".pptx") and "DRAFT" not in dl.value.suggested_filename
    page.screenshot(path=str(SHOTS / "admin-reports.png"), full_page=True)
    page.locator(".admin-tabs a", has_text="Email").click()
    expect(page.locator("[data-outbox] table")).to_contain_text("hr.manager@client.test")
    page.get_by_role("button", name="Send a test email to me").click()
    expect(page.locator("[data-ob-msg]")).to_contain_text("Test email")
    page.screenshot(path=str(SHOTS / "admin-outbox.png"), full_page=True)


@flow("bank-import-to-receipt-matching")
def bank_import(page):
    page.goto(BASE + "/portfolio/databridge-excel-import/demo")
    page.locator("[data-target] [data-t=bank_lines]").click()
    page.set_input_files("[data-file]", str(Path(__file__).resolve().parents[2] / "frontend" / "static" / "samples" / "bank-statement-export.csv"))
    expect(page.locator("[data-map-card]")).to_be_visible()
    expect(page.locator("#m-amount")).to_have_value("Kredit")
    page.get_by_role("button", name="Validate").click()
    expect(page.locator("[data-v-tiles] .tile__value").first).to_have_text("75.0%")
    page.locator("[data-commit] .thumb").focus()
    page.keyboard.press("Enter")
    expect(page.locator(".toast", has_text="Import committed")).to_be_visible()
    page.goto(BASE + "/portfolio/work-order-to-cash-reconciliation/demo#receipts")
    expect(page.locator("[data-lines-sub]")).to_contain_text("imported from your bank file")
    page.locator("[data-lines] button", has_text="Imported").first.click()
    expect(page.locator("[data-candidates] .cand").first).to_be_visible()


@flow("portfolio-to-demo-and-matching")
def demo(page):
    page.goto(BASE + "/portfolio")
    page.locator('a.wk__go[href$="work-order-to-cash-reconciliation/demo"]').click()  # one card shape since v2026.12.21-10
    expect(page).to_have_url(__import__("re").compile(r".*/portfolio/work-order-to-cash-reconciliation/demo(#review)?$"))
    expect(page.locator(".qrow").first).to_be_visible()
    page.locator(".nav-item", has_text="Billing summary").click()
    expect(page.locator(".tile__value").first).not_to_have_text("")
    expect(page.locator("[data-chart=monthly] svg rect").first).to_be_attached()
    page.locator(".nav-item", has_text="Unidentified receipts").click()
    page.locator("[data-line]").first.click()
    thumb = page.locator(".slide-confirm .thumb")
    thumb.focus()
    page.keyboard.press("Enter")  # keyboard path of slide-to-confirm
    expect(page.locator("[data-session]")).to_contain_text("1 receipt match")
    page.locator(".nav-item", has_text="Ready to bill").click()
    page.locator("[data-draft]").first.click()
    expect(page.locator("[data-session]")).to_contain_text("1 invoice draft")
    page.locator(".toast", has_text="Invoice draft created").locator(".undo").click()
    expect(page.locator("[data-session]")).to_contain_text("0 invoice draft")
    page.locator("[data-billing] [data-wo]").first.click()
    expect(page.locator("[data-dialog]")).to_contain_text("Timeline")
    page.keyboard.press("Escape")
    page.get_by_role("button", name="Reset").first.click()
    expect(page.locator("[data-session]")).to_be_hidden()
    page.get_by_role("link", name="Case study").click()
    expect(page).to_have_url(BASE + "/portfolio/work-order-to-cash-reconciliation")
    page.goto(BASE + "/portfolio/human-resources-information-system/demo#overview")
    first = page.locator(".tile__value").first
    expect(first).not_to_have_text("")
    now = first.inner_text()
    page.locator("[data-quick-dates] button", has_text="Dec 2022").click()
    expect(first).not_to_have_text(now)
    page.locator(".nav-item", has_text="Leave balances").click()
    expect(page.locator("[data-leave-tiles] .tile")).to_have_count(4)


@flow("databridge-import-commit-rollback")
def databridge(page):
    page.goto(BASE + "/portfolio/databridge-excel-import/demo")
    page.set_input_files("[data-file]", str(Path(__file__).resolve().parents[2] / "frontend/static/samples/work-orders-export.csv"))
    expect(page.locator("[data-map-card]")).to_be_visible()
    expect(page.locator("#m-work_order_id")).to_have_value("WO No")
    page.get_by_role("button", name="Validate").click()
    expect(page.locator("[data-v-tiles] .tile__value").first).to_have_text("90.0%")
    page.locator("[data-commit] .thumb").focus()
    page.keyboard.press("Enter")
    expect(page.locator(".toast", has_text="Import committed")).to_be_visible()
    page.locator(".nav-item", has_text="Import history").click()
    expect(page.locator("[data-history]")).to_contain_text("Committed")
    page.get_by_role("button", name="Roll back").first.click()
    expect(page.locator("[data-history]")).to_contain_text("Rolled back", timeout=12000)
    page.locator(".nav-item", has_text="Committed records").click()
    expect(page.locator("[data-records]")).to_contain_text("No committed records")


@flow("reportpilot-and-invoice-export")
def reports(page):
    page.goto(BASE + "/portfolio/work-order-to-cash-reconciliation/demo#billing")
    page.locator("[data-draft]").first.click()
    with page.expect_download() as dl:
        page.locator("[data-invoice-export]").click()
    assert dl.value.suggested_filename.endswith(".csv")
    page.locator(".nav-item", has_text="Monthly report").click()
    page.locator("[data-rp-generate]").click()
    expect(page.locator("[data-rp-current]")).to_contain_text("version 1")
    page.fill("[data-rp-rev]", "Finance Manager")
    page.locator("[data-rp-approve] .thumb").focus()
    page.keyboard.press("Enter")
    expect(page.locator("[data-rp-current]")).to_contain_text("Approved by Finance Manager")
    with page.expect_download() as dl:
        page.locator("[data-rp-current] a", has_text="PDF").click()
    assert dl.value.suggested_filename.endswith(".pdf") and "DRAFT" not in dl.value.suggested_filename


@flow("hris-modules-profile-and-leave-audit")
def hris(page):
    page.goto(BASE + "/portfolio/human-resources-information-system/demo")
    expect(page.locator(".sidebar")).to_contain_text("Human Resources Information System")
    page.locator(".nav-item", has_text="Payroll register").click()
    expect(page.locator("#v-payroll [data-ds-table] table")).to_be_visible()
    page.select_option("#payroll-dep", index=2)
    expect(page.locator("#v-payroll .pager")).not_to_contain_text("4,048 records")
    page.locator("#v-payroll [data-emp]").first.click()
    expect(page.locator("[data-profile]")).to_contain_text("Leave history (5 years)")
    page.keyboard.press("Escape")
    for name in ("Attendance", "Overtime", "Leave requests", "Claims", "Loans", "Performance", "Training", "Career movements", "Vacancies & pipeline", "Organization"):
        page.locator(".nav-item", has_text=name).first.click()
        expect(page.locator(".view:not([hidden]) [data-ds-table] table")).to_be_visible()
    page.locator(".nav-item", has_text="Leave audit report").click()
    page.locator("#v-leave-audit [data-rp-generate]").click()
    expect(page.locator("#v-leave-audit [data-rp-current]")).to_contain_text("Findings")
    page.fill("#v-leave-audit [data-rp-rev]", "HR Manager")
    page.locator("#v-leave-audit [data-rp-approve] .thumb").focus()
    page.keyboard.press("Enter")
    expect(page.locator("#v-leave-audit [data-rp-current]")).to_contain_text("Approved by HR Manager")
    with page.expect_download() as dl:
        page.locator("#v-leave-audit [data-rp-current] a", has_text="Excel").click()
    assert dl.value.suggested_filename.endswith(".xlsx")


@flow("distributor-storefront-order-rules")
def ordering(page):
    page.goto(BASE + "/portfolio/distributor-ordering-portal/demo")
    page.locator(".cat", has_text="Personal Care").click()
    page.locator("[data-type][value='Toothpaste']").check()
    expect(page.locator("[data-od-result]")).to_contain_text("Toothpaste")
    first = page.locator(".prod").first
    first.locator("[data-qty]").fill("5")  # not a full case: refused in the browser before the server sees it
    first.locator("[data-add]").click()
    expect(first.locator(".prod__err")).to_contain_text("full cases")
    first.locator("[data-qty]").fill("0")
    first.locator("[data-step='1']").click()
    first.locator("[data-add]").click()
    expect(page.locator("[data-mini-cart]")).to_contain_text("Toothpaste")
    expect(page.locator("[data-disc]")).to_contain_text("Credit left after this order")
    page.locator("[data-go-cart]").click()
    expect(page.locator("[data-quote]")).to_contain_text("Total")
    # break the case multiple: the server must refuse
    sku = page.locator("[data-remove]").first.get_attribute("data-remove")
    page.evaluate("(s) => { const st = JSON.parse(sessionStorage.getItem('sqb-ordering')); st.cart[s] += 1; sessionStorage.setItem('sqb-ordering', JSON.stringify(st)); }", sku)
    page.reload()
    expect(page.locator("[data-quote] .alert--error")).to_contain_text("multiples")
    page.evaluate("(s) => { const st = JSON.parse(sessionStorage.getItem('sqb-ordering')); st.cart[s] -= 1; sessionStorage.setItem('sqb-ordering', JSON.stringify(st)); }", sku)
    page.reload()
    page.locator("[data-place] .thumb").focus()
    page.keyboard.press("Enter")
    expect(page.locator(".confirm-card")).to_contain_text("placed")
    page.locator("[data-show-orders]").click()
    expect(page.locator("[data-orders]")).to_contain_text("placed in this tab")


@flow("hris-desk-verify-approve-audit")
def hr_desk(page):
    page.goto(BASE + "/portfolio/human-resources-information-system/demo")
    expect(page.locator(".inbox__item").first).to_be_visible()
    failed = page.locator(".inbox__item", has=page.locator(".flag--fail")).first
    failed.click()
    page.locator("[data-act=verify]").click()  # blocked without an override reason
    expect(page.locator("[data-act-err]")).to_contain_text("override")
    page.fill("[data-note]", "Receipt was seen at the desk.")
    page.locator("[data-act=return]").click()
    expect(page.locator("[data-req]")).to_contain_text("Returned to employee")
    clean = page.locator(".inbox__item", has=page.locator(".flag--ok")).first
    clean.click()
    page.locator("[data-act=verify]").click()
    expect(page.locator(".req__steps .now")).to_have_text("Verified")
    page.locator("[data-switch-role='HR manager']").click()
    page.locator("[data-act=approve]").click()
    expect(page.locator(".audit")).to_contain_text("Approved")
    expect(page.locator(".audit")).to_contain_text("HR manager")
    expect(page.locator("[data-desk-guide]")).to_have_class(__import__("re").compile("is-done"))
    page.locator("[data-new-req]").click()
    page.select_option("[data-nr-emp]", index=0)  # zero leave days left
    page.locator("[data-new-form] button[type=submit]").click()
    expect(page.locator(".checks .c-fail")).to_contain_text("Annual leave balance")
    page.get_by_role("button", name="Reset").first.click()
    expect(page.locator("[data-req] .req__empty")).to_be_visible()
    expect(page.locator(".inbox__item.is-moved")).to_have_count(0)


@flow("clinic-front-desk-visit-claim-and-pharmacy")
def clinic_desk(page):
    page.goto(BASE + "/portfolio/clinic-and-pharmacy-operations/demo")
    insured = page.locator(".appt:not([disabled])", has=page.locator(".pk--insurer, .pk--tpa")).first
    insured.click()
    page.locator("[data-do=checkin]").click()
    expect(page.locator("[data-waiting]")).not_to_contain_text("Nobody waiting")
    page.locator("[data-do=start]").click()
    page.locator("[data-do=complete]").click()
    expect(page.locator("[data-visit] .bill-lines")).to_be_visible()
    expect(page.locator("[data-do=claim]")).to_be_disabled()
    for box in page.locator("[data-doc]").all():
        box.check()
    page.locator("[data-do=claim]").click()
    expect(page.locator("[data-visit]")).to_contain_text("sent")
    expect(page.locator("[data-fd-count]")).to_contain_text("1")
    page.locator(".tabnav .nav-item", has_text="Pharmacy").click()
    expect(page.locator(".shelf__item").first).to_be_visible()
    page.locator("[data-po]").first.check()
    page.locator("[data-pr]").click()
    expect(page.locator("[data-po-foot]")).to_contain_text("waiting for the buyer")
    page.locator("[data-pick]").first.click()
    expect(page.locator("[data-fe-result]")).to_contain_text("Pick", timeout=8000)


@flow("work-to-cash-guided-review")
def wtc_review(page):
    page.goto(BASE + "/portfolio/work-order-to-cash-reconciliation/demo")
    page.locator(".qrow").first.click()
    expect(page.locator(".chain")).to_contain_text("Not invoiced")
    page.locator("[data-rv-draft]").click()
    expect(page.locator("[data-trace]")).to_contain_text("Invoice draft created")
    page.locator("[data-q-tabs] button", has_text="Payment exceptions").click()
    expect(page.locator(".queue__cols")).to_contain_text("Difference")
    page.locator(".qrow").first.click()
    expect(page.locator(".suggest")).to_be_visible()
    page.locator("[data-rv-decide]").click()
    expect(page.locator("[data-tour]")).to_have_class(__import__("re").compile("is-done"))
    page.locator(".nav-item", has_text="Payment exceptions").click()
    expect(page.locator("[data-decide]").first).to_be_attached()


@flow("events-register-and-check-in")
def events(page):
    page.goto(BASE + "/portfolio/training-and-events-hub/demo")
    page.locator("[data-reg]", has_text="Register").first.click()
    page.fill("#ev-name", "Browser Test")
    page.locator("[data-ev-form] button[type=submit]").click()
    page.locator(".nav-item", has_text="Registrations").click()
    code = page.locator(".ticket").first.inner_text()
    page.locator(".nav-item", has_text="Check-in desk").click()
    page.fill("[data-ci-code]", code)
    page.keyboard.press("Enter")
    expect(page.locator("[data-ci-result]")).to_contain_text("checked in")
    page.fill("[data-ci-code]", code)
    page.keyboard.press("Enter")
    expect(page.locator("[data-ci-result]")).to_contain_text("already checked in")
    page.fill("[data-ci-code]", "EV-000-NOPE")
    page.keyboard.press("Enter")
    expect(page.locator("[data-ci-result]")).to_contain_text("not found")


@flow("timeops-rules-corrections-export")
def timeops_flow(page):
    page.goto(BASE + "/portfolio/attendance-and-overtime-engine/demo")
    expect(page.locator("[data-to-tiles] .tile__value").first).to_contain_text("%")
    expect(page.locator('[data-count="exceptions"]')).not_to_have_text("")
    open_before = int(page.locator('[data-count="exceptions"]').inner_text())
    page.locator(".nav-item", has_text="Exceptions").click()
    page.select_option("[data-ex-type]", "Absent without record")
    page.locator("[data-ex-table] [data-act=mark_leave]").first.click()
    expect(page.locator('[data-count="exceptions"]')).to_have_text(str(open_before - 1))
    page.select_option("[data-ex-type]", "Overtime without approval")
    page.locator("[data-ex-table] [data-act=approve_ot]").first.click()
    page.locator("[data-fix-form] button[type=submit]").click()
    expect(page.locator('[data-count="exceptions"]')).to_have_text(str(open_before - 2))
    expect(page.locator("[data-corr-list] table tbody tr")).to_have_count(2)
    page.locator(".nav-item", has_text="Shift rules").click()
    page.locator("[data-rules-form] input[name=require_ot_approval]").uncheck()
    page.locator("[data-rules-form] button[type=submit]").click()
    expect(page.locator("[data-rules-form] [data-msg]")).to_contain_text("Recalculated")
    assert int(page.locator('[data-count="exceptions"]').inner_text()) < open_before - 2
    page.locator(".nav-item", has_text="Payroll input").click()
    with page.expect_download() as dl:
        page.locator("[data-export]").click()
    assert dl.value.suggested_filename.endswith(".csv")


@flow("school-assign-payment-and-reminder")
def school_flow(page):
    page.goto(BASE + "/portfolio/school-fee-collection/demo#unidentified")
    page.wait_for_selector("[data-pay]")
    first = int(page.locator('[data-count="unidentified"]').inner_text())
    page.locator("[data-pay]").first.click()
    page.locator("[data-un-cands] [data-assign]").first.click()
    expect(page.locator('[data-count="unidentified"]')).to_have_text(str(first - 1))
    page.locator(".nav-item", has_text="Arrears").click()
    page.fill("[data-ar-days]", "45")
    expect(page.locator("[data-ar-table] table")).to_contain_text("Meeting with the finance office")
    page.locator("[data-remind]").first.click()
    expect(page.locator("[data-rem-text]")).to_have_value(re.compile("Dear"))
    page.locator("[data-lang=id]").click()
    expect(page.locator("[data-rem-text]")).to_have_value(re.compile("Yth."))
    page.locator("[data-rem-sent]").click()
    page.locator(".nav-item", has_text="Reminder log").click()
    expect(page.locator("[data-rem-log] table")).to_contain_text("Bahasa Indonesia")
    page.locator(".nav-item", has_text="Students").click()
    page.locator("#v-students [data-ref]").first.click()
    expect(page.locator("[data-st-body]")).to_contain_text("Invoices")


@flow("pharmacy-fefo-and-reorder")
def pharmacy_flow(page):
    page.goto(BASE + "/portfolio/clinic-and-pharmacy-operations/demo#dispense")
    page.fill("#fe-qty", "100000")
    page.get_by_role("button", name="Pick lots").click()
    expect(page.locator("[data-fe-result] .alert--warn")).to_contain_text("short")
    page.locator(".nav-item", has_text="Reorder").first.click()
    expect(page.locator("[data-re-table] table")).to_contain_text("Order now")
    v1 = page.locator("[data-re-tiles] .tile__value").nth(3).inner_text()
    page.fill("#re-safety", "30")
    page.locator("[data-re-form] button[type=submit]").click()
    expect(page.locator("[data-re-tiles] .tile__value").nth(3)).not_to_have_text(v1)
    page.locator(".nav-item", has_text="Claims & billing").click()
    expect(page.locator("#v-billing [data-ds-table] table")).to_contain_text("BIL-")


@flow("finsight-forecast-scenario")
def finsight_flow(page):
    page.goto(BASE + "/portfolio/finance-cash-and-budget-insight/demo#forecast")
    expect(page.locator("[data-fc-table] table tbody tr")).to_have_count(13)
    page.locator("#fc-delay").fill("45")
    page.locator("#fc-min").fill("3000000")
    expect(page.locator("[data-fc-tiles] .tile__value").nth(3)).not_to_have_text("0")
    page.locator(".nav-item", has_text="Budget vs actual").click()
    page.select_option("#budget-st", "Over budget")
    expect(page.locator("#v-budget [data-ds-table] table")).to_contain_text("Over budget")


@flow("payflow-hold-maker-checker-release")
def payflow_flow(page):
    page.goto(BASE + "/portfolio/payroll-calculation-and-approval/demo#checks")
    page.wait_for_selector("[data-hold]")
    for _ in range(page.locator("[data-hold]").count()):
        page.locator("[data-hold]", has_text="Hold payment").first.click()
        page.wait_for_timeout(400)
    expect(page.locator('[data-count="checks"]')).to_have_text("")
    page.locator(".nav-item", has_text="Approval & release").click()
    page.get_by_role("button", name="Submit for approval").click()
    page.fill("#ap-checker", "Rina Wulandari, Payroll officer")
    page.locator("[data-approve-slot] .thumb").focus()
    page.keyboard.press("Enter")
    expect(page.locator("[data-approve-msg]")).to_contain_text("different person")
    page.get_by_role("button", name="Submit for approval").click()
    page.fill("#ap-checker", "Budi Santoso, Finance manager")
    page.locator("[data-approve-slot] .thumb").focus()
    page.keyboard.press("Enter")
    expect(page.locator("[data-approve-msg]")).to_contain_text("Approved by")
    with page.expect_download() as dl:
        page.locator("[data-bank]").click()
    assert dl.value.suggested_filename.endswith(".csv")
    page.locator(".nav-item", has_text="Pay policy").click()
    page.fill("#po-o1", "1.6")
    page.locator("[data-policy] button[type=submit]").click()
    expect(page.locator("[data-pf-state]")).to_have_text("Changed after submission")


@flow("servicetrack-dispatch-and-calendar")
def servicetrack_flow(page):
    page.goto(BASE + "/portfolio/field-service-sla-tracking/demo#dispatch")
    page.wait_for_selector("[data-tk]")
    n = int(page.locator('[data-count="dispatch"]').inner_text())
    page.locator("[data-tk]").first.click()
    page.locator("[data-dp-cands] [data-assign]").first.click()
    expect(page.locator('[data-count="dispatch"]')).to_have_text(str(n - 1))
    page.locator(".nav-item", has_text="SLA calendar").click()
    page.locator("[data-cal] input[name=pauses_stop_clock]").uncheck()
    page.locator("[data-cal] button[type=submit]").click()
    expect(page.locator("[data-cal] [data-msg]")).to_contain_text("recalculated")
    page.locator(".nav-item", has_text="SLA performance").click()
    expect(page.locator("[data-pf-table] table")).to_contain_text("TKT-")


@flow("stockiq-plan-and-salespulse-forecast")
def stock_sales_flow(page):
    page.goto(BASE + "/portfolio/multi-warehouse-inventory-planning/demo#plan")
    expect(page.locator("[data-pl-transfers] table")).to_be_visible()
    before = page.locator("[data-pl-tiles] .tile__value").first.inner_text()
    page.select_option("#pl-sl", "99")
    page.locator("[data-plan-form] button[type=submit]").click()
    expect(page.locator("[data-pl-tiles] .tile__value").first).not_to_have_text(before)
    page.goto(BASE + "/portfolio/sales-performance-and-pipeline/demo#pipeline")
    expect(page.locator("[data-pi-stale] table")).to_be_visible()
    f = page.locator("[data-pi-tiles] .tile__value").first.inner_text()
    page.fill("#pb-q", "60")
    expect(page.locator("[data-pi-tiles] .tile__value").first).not_to_have_text(f)


@flow("docuflow-verify-and-approve")
def docuflow_flow(page):
    page.goto(BASE + "/portfolio/vendor-document-intake-and-approval/demo")
    page.wait_for_selector("[data-ok]")
    n = int(page.locator('[data-count="intake"]').inner_text())
    page.locator("[data-ok]").first.click()
    expect(page.locator('[data-count="intake"]')).to_have_text(str(n - 1))
    page.fill("[data-in-names]", "NPWP_PT Sinar Teknik Mandiri.pdf")
    page.get_by_role("button", name="Classify these names").click()
    expect(page.locator("[data-in-table] table")).to_contain_text("Your files (name only)")
    page.locator(".nav-item", has_text="Approvals & SLA").click()
    page.locator("[data-approve]").first.click()
    expect(page.locator("[data-ap-msg]")).to_contain_text("incomplete")
    page.locator("[data-return]").first.click()
    expect(page.locator("[data-ap-table] table")).to_contain_text("Returned to vendor")


@flow("erp-match-decisions-and-close")
def erp_flow(page):
    page.goto(BASE + "/portfolio/procure-to-pay-and-general-ledger/demo#match")
    page.wait_for_selector("[data-dec]")
    assert page.locator('[data-count="match"]').inner_text() == "8"
    for _ in range(20):
        if page.locator('[data-count="match"]').inner_text() == "":
            break
        approve = page.locator('[data-dec="approve"]')
        (approve.first if approve.count() else page.locator('[data-dec="reject"]').first).click()
        page.wait_for_timeout(400)
    expect(page.locator('[data-count="match"]')).to_have_text("")
    page.locator(".nav-item", has_text="Close September").click()
    expect(page.locator("[data-cl-checks] table")).not_to_contain_text("Blocked")
    page.locator("[data-cl-slot] .thumb").focus()
    page.keyboard.press("Enter")
    expect(page.locator("[data-cl-msg]")).to_contain_text("Closed by")
    expect(page.locator("[data-erp-state]")).to_have_text("September 2026 · closed")
    page.locator("[data-cl-payroll]").uncheck()
    expect(page.locator("[data-cl-msg]")).to_contain_text("Not ready")
    page.locator(".nav-item", has_text="Journal").click()
    page.select_option("#jn-src", "Vendor invoice")
    expect(page.locator("[data-jn-table] table")).to_contain_text("Vendor invoice")


@flow("studio-widget-report-workflow-to-erp")
def studio_flow(page):
    page.goto(BASE + "/portfolio/dashboard-report-and-workflow-builder/demo")
    page.wait_for_selector("[data-dash] .widget")
    n = page.locator("[data-dash] .widget").count()
    page.get_by_role("button", name="Add widget").click()
    page.fill("#wf-title", "Tickets by skill")
    page.select_option("#wf-src", "service_tickets")
    page.select_option("#wf-agg", "count")
    page.select_option("#wf-g1", "skill")
    page.select_option("#wf-type", "hbar")
    page.locator("[data-wform] button[type=submit]").click()
    expect(page.locator("[data-dash] .widget")).to_have_count(n + 1)
    page.locator('[data-save="dashboard"]').click()
    page.get_by_role("button", name="Summarise").click()
    expect(page.locator("[data-summary-body]")).to_contain_text("Tickets by skill")
    page.locator(".nav-item", has_text="Report builder").click()
    page.wait_for_selector("[data-rb-table] table")
    with page.expect_download() as dl:
        page.locator("[data-rb-xlsx]").click()
    assert dl.value.suggested_filename.endswith(".xlsx")
    page.locator(".nav-item", has_text="Workflow builder").click()
    page.wait_for_selector("[data-wf-stepstats] table")
    page.locator(".wf-step").nth(2).locator("[data-c=value]").fill("5000")
    page.fill("#wf-name", "Director above 5k")
    page.locator("[data-wf-form] button[type=submit]").click()
    expect(page.locator("[data-wf-stepstats] table")).to_contain_text("5,000")
    page.locator('[data-save="workflow"]').click()
    page.goto(BASE + "/portfolio/procure-to-pay-and-general-ledger/demo")
    page.wait_for_selector("[data-rq-table] table")
    page.select_option("#rq-route", label="Director above 5k (saved in Studio)")
    expect(page.locator("[data-rq-table] table")).to_contain_text("Finance mgr → Director")
    page.fill("#rq-q", "PR-0001")
    expect(page.locator("[data-rq-table] table")).to_contain_text("Director")


def admin_login(page):
    page.goto(BASE + "/admin/login")
    page.fill("#l-email", ADMIN_EMAIL)
    page.fill("#l-pass", ADMIN_PW)
    page.get_by_role("button", name="Sign in").click()
    page.wait_for_url(BASE + "/admin")


@flow("saas-provision-support-backup")
def saas_flow(page):
    admin_login(page)
    page.goto(BASE + "/admin/subscriptions")
    page.locator("[data-prov-box] summary").click()
    slug = f"flow-{int(time.time())}"
    page.fill("#pv-name", "Flow Test Trading")
    page.fill("#pv-slug", slug)
    page.fill("#pv-owner", "Fiona Flow")
    page.fill("#pv-email", f"fiona@{slug}.example")
    page.locator("[data-prov] button[type=submit]").click()
    expect(page.locator("[data-prov-msg]")).to_contain_text("provisioned")
    link = re.search(r"https?://\S+/portal/invite/\S+", page.locator("[data-prov-msg]").inner_text()).group(0)
    expect(page.locator("[data-tenant]")).to_contain_text("Trial")
    page.get_by_role("button", name="Activate").click()
    expect(page.locator("[data-tenant] dl")).to_contain_text("Active")
    page.fill("#sa-reason", "Flow test")
    page.get_by_role("button", name="Suspend").click()
    expect(page.locator("[data-tenant] dl")).to_contain_text("Suspended")
    page.get_by_role("button", name="Reinstate").click()
    expect(page.locator("[data-tenant] dl")).to_contain_text("Active")
    # owner accepts the invitation and raises a ticket in the portal
    portal = page.context.new_page()
    portal.goto(BASE + "/portal/invite/" + link.rsplit("/", 1)[-1])
    portal.fill("#iv-pass", "flow-password-2026")
    portal.locator("[data-invite-form] button").click()
    portal.get_by_role("link", name="Sign in").click()
    portal.fill("#pl-email", f"fiona@{slug}.example")
    portal.fill("#pl-pass", "flow-password-2026")
    portal.locator("[data-portal-login] button").click()
    portal.wait_for_selector("[data-portal]")
    portal.goto(BASE + "/portal#support")
    portal.fill("#tk-subject", f"Flow ticket {slug}")
    portal.fill("#tk-body", "Created by the browser flow test.")
    portal.locator("[data-tk-form] button[type=submit]").click()
    expect(portal.locator("[data-tk-msg]")).to_contain_text("sent")
    page.goto(BASE + "/admin/support")
    page.locator("[data-tid]", has_text=f"Flow ticket {slug}").click()
    page.fill("#sp-body", "Answered by the flow test.")
    page.locator("[data-sp-reply] button[type=submit]").click()
    expect(page.locator("[data-sp-detail] .thread")).to_contain_text("Answered by the flow test.")
    portal.reload()
    portal.wait_for_selector("[data-tk]")
    portal.locator("[data-tk]", has_text="SUP-00001").click()
    expect(portal.locator("[data-tk-msgs]")).to_contain_text("Answered by the flow test.")
    portal.goto(BASE + "/portal#dashboard")
    portal.wait_for_selector("[data-dash] .widget")
    portal.locator('[data-save="dashboard"]').click()
    expect(portal.locator('[data-saved="dashboard"]')).to_contain_text("Operations overview")
    # export and restore
    page.goto(BASE + "/admin/health")
    page.wait_for_selector("[data-hc-checks] .health-card")
    row = page.locator("[data-bk-orgs] li", has_text=slug)
    with page.expect_download() as dl:
        row.locator("[data-export]").click()
    path = dl.value.path()
    page.set_input_files("#bk-file", path)
    page.locator("[data-bk-restore] button").click()
    expect(page.locator("[data-bk-msg]")).to_contain_text(f"{slug}-restored")


@flow("portal-roles-and-mcp-key")
def portal_flow(page):
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import portal_setup
    info = portal_setup.setup(BASE, ADMIN_EMAIL, ADMIN_PW)
    page.goto(BASE + "/portal/login")
    page.fill("#pl-ws", info["workspace"])
    page.fill("#pl-email", info["email"])
    page.fill("#pl-pass", info["password"])
    page.locator("[data-portal-login] button").click()
    page.wait_for_selector("[data-portal]")
    expect(page.locator("[data-ov-tiles]")).to_contain_text("Seats")
    page.locator(".nav-item", has_text="API & MCP").click()
    kname = f"Flow key {int(time.time())}"
    page.fill("#ky-name", kname)
    page.locator("[data-ky-form] button[type=submit]").click()
    key = page.locator("[data-ky-msg] .secret-box").inner_text().strip()
    r = page.request.post(BASE + "/mcp", data={"jsonrpc": "2.0", "id": 1, "method": "tools/list"}, headers={"Authorization": f"Bearer {key}"})
    assert r.status == 200 and "query_data" in r.text()
    page.locator("[data-ky-table] tr", has_text=kname).get_by_role("button", name="Revoke").click()
    expect(page.locator("[data-ky-table] tr", has_text=kname)).to_contain_text("Revoked")
    r = page.request.post(BASE + "/mcp", data={"jsonrpc": "2.0", "id": 2, "method": "ping"}, headers={"Authorization": f"Bearer {key}"})
    assert r.status == 401
    page.locator(".nav-item", has_text="Monthly reports").click()
    expect(page.locator("[data-rm-table]")).to_contain_text("Human resources")
    page.locator("[data-signout]").click()
    page.wait_for_url(BASE + "/portal/login")
    assert page.goto(BASE + "/portal").url.endswith("/portal/login")


@flow("command-palette")
def cmdk(page):
    page.goto(BASE + "/")
    page.keyboard.press("Control+k")
    expect(page.locator(".cmdk input")).to_be_focused()
    page.keyboard.type("pharmacy suite")
    page.keyboard.press("Enter")
    expect(page).to_have_url(BASE + "/solutions/suites/pharmacy")


@flow("not-found")
def notfound(page):
    r = page.goto(BASE + "/definitely-missing")
    assert r.status == 404
    expect(page.locator("h1")).to_have_text("This page does not exist")


if __name__ == "__main__":
    t0 = time.time()
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for f in (keyboard, mobile, contact, builder, admin, admin_ops, bank_import, demo, databridge, reports, hris, hr_desk, clinic_desk, wtc_review, ordering, events, timeops_flow, school_flow, pharmacy_flow, finsight_flow, payflow_flow, servicetrack_flow, stock_sales_flow, docuflow_flow, erp_flow, studio_flow, saas_flow, portal_flow, cmdk, notfound):
            f(browser)
        browser.close()
    for name, status, detail in results:
        print(f"{status}  {name}" + (f"\n      {detail}" if detail else ""))
    print(f"references: {refs}  ({time.time() - t0:.0f}s)")
    sys.exit(0 if all(s == "PASS" for _, s, _ in results) else 1)
