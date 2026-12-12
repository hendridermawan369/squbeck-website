"""Phase 7 demo data: a small distributor's September 2026 books for the procure-to-pay and general-ledger demo.

Run after the other four build scripts:
    python scripts/build_demo_data_phase7.py

Synthetic, fixed seeds. Opening balances at 31 August 2026 are derived from the open items generated here (open
receivables, open payables, received-not-invoiced lines, stock on hand), so every control account reconciles to its
subledger on day one. Items and standard costs come from the StockIQ products; payroll comes from PayFlow at run time.
"""
from __future__ import annotations

import sqlite3
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_demo_data import OUT_DB, rng_for, weighted  # noqa: E402
from build_demo_data_phase5 import name, write  # noqa: E402

SEP1, SEP30 = date(2026, 9, 1), date(2026, 9, 30)
VAT = 0.11
DEPARTMENTS = ["Warehouse Jakarta", "Warehouse Surabaya", "Warehouse Medan", "Modern trade", "General trade", "Key accounts"]
CATEGORY_BY_DEPT = {d: ("Stock replenishment" if d.startswith("Warehouse") else "Customer order cover") for d in DEPARTMENTS}
SUPPLIERS = ["Sari Rasa Foods", "Nusantara Snack Industries", "Segar Minuman Nusantara", "Prima Personal Care", "Kencana Noodle Co", "Cahaya Dairy",
             "Bintang Household Products", "Mitra Kemasan", "Lestari Biscuit Factory", "Indah Beverages", "Harum Coffee Roasters", "Sejuk Water Bottlers"]
CUSTOMERS = ["Sinar Mart", "Berkah Minimarket Chain", "Indo Grosir Timur", "Makmur Supermarket", "Toko Sumber Rejeki", "Pasar Swalayan Nusa",
             "Cemerlang Hypermart", "Koperasi Karyawan Maju", "Mega Grosir Medan", "Surya Convenience Stores", "Hotel Pelangi Group", "Kantin Sehat Catering",
             "Andalas Retail", "Bahari Minimarket", "Ceria Kids Store"]

ACCOUNTS = [  # code, name, type (asset, liability, equity, revenue, expense), normal side
    ("1000", "Cash at bank", "asset"), ("1100", "Accounts receivable", "asset"), ("1150", "VAT input", "asset"),
    ("1200", "Inventory (standard cost)", "asset"), ("1300", "Prepaid expenses", "asset"), ("1350", "Employee loans", "asset"),
    ("1500", "Equipment and vehicles", "asset"), ("1510", "Accumulated depreciation", "asset"),
    ("2000", "Accounts payable", "liability"), ("2050", "Goods received not invoiced", "liability"), ("2100", "VAT output", "liability"),
    ("2200", "Net pay payable", "liability"), ("2210", "Withholding tax payable", "liability"), ("2220", "Social security payable", "liability"),
    ("2300", "Accrued expenses", "liability"),
    ("3000", "Share capital", "equity"), ("3100", "Retained earnings", "equity"),
    ("4000", "Sales revenue", "revenue"),
    ("5000", "Cost of goods sold", "expense"), ("5100", "Purchase price variance", "expense"),
    ("6000", "Salaries and wages", "expense"), ("6010", "Employer social security", "expense"), ("6100", "Rent", "expense"),
    ("6200", "Utilities", "expense"), ("6300", "Transport and fuel", "expense"), ("6400", "Depreciation", "expense"),
    ("6500", "Insurance", "expense"), ("6900", "Bank charges and other", "expense"),
]


def d(x: date) -> str:
    return x.isoformat()


def r2(x: float) -> float:
    return round(float(x) + 1e-9, 2)


def build(con) -> None:
    g = rng_for("erp-p7")
    items = [dict(sku=s, name=n, std_cost=float(c)) for s, n, c in
             con.execute("SELECT sku, name, std_cost FROM si_products ORDER BY std_cost DESC LIMIT 40").fetchall()]
    item = {i["sku"]: i for i in items}
    suppliers = []
    for i, nm in enumerate(SUPPLIERS[:12]):
        suppliers.append(dict(supplier_id=f"SUP-{i + 1:03d}", supplier_name=nm, terms_days=int(weighted(g, [(30, 5), (45, 3), (60, 2)])),
                              lead_days=int(g.integers(3, 9)), bank_change_pending=1 if nm in ("Mitra Kemasan", "Cahaya Dairy") else 0))
    customers = []
    for i, nm in enumerate(CUSTOMERS):
        customers.append(dict(customer_id=f"CUS-{i + 1:03d}", customer_name=nm, terms_days=int(weighted(g, [(14, 2), (30, 6), (45, 2)])),
                              credit_limit=float(weighted(g, [(150_000, 3), (250_000, 4), (400_000, 3)]))))

    # ---------------------------------------------------------------- opening stock (qty at standard cost)
    stock = {i["sku"]: int(g.integers(1_500, 4_200)) for i in items}

    # ---------------------------------------------------------------- opening payables and receivables
    open_ap = []
    for k in range(18):
        s = suppliers[int(g.integers(len(suppliers)))]
        bd = date(2026, 7, 20) + timedelta(days=int(g.integers(0, 42)))
        open_ap.append(dict(bill_id=f"AP-AUG-{k + 1:03d}", supplier_id=s["supplier_id"], bill_date=d(bd),
                            due_date=d(bd + timedelta(days=s["terms_days"])), amount=r2(g.uniform(4_000, 48_000))))
    open_ar = []
    for k in range(30):
        c = customers[int(g.integers(len(customers)))]
        idt = date(2026, 7, 25) + timedelta(days=int(g.integers(0, 37)))
        open_ar.append(dict(invoice_id=f"SI-AUG-{k + 1:03d}", customer_id=c["customer_id"], invoice_date=d(idt),
                            due_date=d(idt + timedelta(days=c["terms_days"])), amount=r2(g.uniform(6_000, 52_000))))

    # ---------------------------------------------------------------- requisitions, purchase orders, receipts, invoices
    prs, pos, po_lines, grs, invs, inv_lines = [], [], [], [], [], []
    po_no, inv_no, gr_no = [0], [0], [0]

    def new_po(pr_id, sup, po_date, target):
        po_no[0] += 1
        po_id = f"PO-{po_no[0]:04d}"
        lines, total = [], 0.0
        for ln in range(int(g.integers(1, 5))):
            it = items[int(g.integers(len(items)))]
            if any(x["sku"] == it["sku"] for x in lines):
                continue
            price = r2(it["std_cost"] * g.uniform(0.96, 1.04))
            qty = max(5, int(round(target / max(1, 1 + ln) / max(price, 1) / (1.3 if ln else 1))))
            lines.append(dict(po_id=po_id, line=len(lines) + 1, sku=it["sku"], quantity=qty, unit_price=price))
            total += qty * price
        pos.append(dict(po_id=po_id, pr_id=pr_id, supplier_id=sup["supplier_id"], po_date=d(po_date)))
        po_lines.extend(lines)
        return po_id, lines

    def receive(po_id, lines, when, share=1.0):
        out = []
        for ln in lines:
            q = ln["quantity"] if share >= 1 else max(1, int(ln["quantity"] * share))
            gr_no[0] += 1
            out.append(dict(gr_id=f"GR-{gr_no[0]:04d}", po_id=po_id, line=ln["line"], sku=ln["sku"], quantity=q, gr_date=d(when)))
            stock[ln["sku"]] += q if when <= SEP30 else 0
        grs.extend(out)
        return out

    def invoice(po_id, sup, lines, when, qty_of, price_of, ref_kind=""):
        inv_no[0] += 1
        inv_id = f"VI-{inv_no[0]:04d}"
        invs.append(dict(invoice_id=inv_id, supplier_id=sup["supplier_id"], po_id=po_id,
                         supplier_ref=f"{sup['supplier_name'].split()[0][:3].upper()}/{int(g.integers(1000, 9999))}",
                         invoice_date=d(when), due_date=d(when + timedelta(days=sup["terms_days"])), note=ref_kind))
        for ln in lines:
            inv_lines.append(dict(invoice_id=inv_id, line=ln["line"], sku=ln["sku"], quantity=qty_of(ln), unit_price=price_of(ln)))
        return inv_id

    # August POs: received in August (opening GRNI), invoiced in early September exactly as ordered.
    aug_received = []
    for k in range(9):
        sup = suppliers[int(g.integers(len(suppliers)))]
        pdt = date(2026, 8, 6) + timedelta(days=int(g.integers(0, 14)))
        po_id, lines = new_po(None, sup, pdt, float(g.uniform(5_000, 22_000)))
        gdt = min(date(2026, 8, 31), pdt + timedelta(days=sup["lead_days"]))
        for ln in lines:  # August receipts are already in opening stock
            gr_no[0] += 1
            grs.append(dict(gr_id=f"GR-{gr_no[0]:04d}", po_id=po_id, line=ln["line"], sku=ln["sku"], quantity=ln["quantity"], gr_date=d(gdt)))
        aug_received.append((po_id, sup, lines))
    for po_id, sup, lines in aug_received:
        invoice(po_id, sup, lines, SEP1 + timedelta(days=int(g.integers(0, 12))), lambda ln: ln["quantity"], lambda ln: ln["unit_price"])

    # September requisitions → approval → PO → receipt → invoice, with realistic exceptions.
    first, last = [name(g).split()[0] for _ in range(40)], [name(g).split()[1] for _ in range(40)]
    plan = ["ok"] * 44 + ["tol"] * 6 + ["price"] * 4 + ["qty"] * 3 + ["noreceipt"] * 2 + ["notinv"] * 8 + ["notrecv"] * 5
    g.shuffle(plan)
    pi = 0
    for k in range(78):
        dept = DEPARTMENTS[int(g.integers(len(DEPARTMENTS)))]
        prd = SEP1 + timedelta(days=int(g.integers(0, 26)))
        amount = r2(float(weighted(g, [(g.uniform(600, 2_000), 3), (g.uniform(2_000, 10_000), 5), (g.uniform(10_000, 34_000), 3)])))
        over = 1 if g.random() < 0.12 else 0
        status = "Rejected" if over and g.random() < 0.5 else ("Pending approval" if prd > date(2026, 9, 24) or g.random() < 0.06 else "Approved")
        pr_id = f"PR-{k + 1:04d}"
        prs.append(dict(pr_id=pr_id, pr_date=d(prd), department=dept, requester=f"{first[k % 40]} {last[(k * 7) % 40]}", category=CATEGORY_BY_DEPT[dept],
                        amount=amount, budget_status="Over budget" if over else "Within budget", status=status))
        if status != "Approved":
            continue
        sup = suppliers[int(g.integers(len(suppliers)))]
        pdt = prd + timedelta(days=int(g.integers(1, 3)))
        po_id, lines = new_po(pr_id, sup, pdt, amount)
        kind = plan[pi % len(plan)]
        pi += 1
        gdt = pdt + timedelta(days=sup["lead_days"])
        if kind == "noreceipt":
            invoice(po_id, sup, lines, min(SEP30, pdt + timedelta(days=3)), lambda ln: ln["quantity"], lambda ln: ln["unit_price"], "Invoice before goods")
            continue
        if kind == "notrecv" or gdt > SEP30:
            continue
        received = receive(po_id, lines, gdt, share=float(g.uniform(0.55, 0.85)) if kind == "qty" else 1.0)
        rq = {x["line"]: x["quantity"] for x in received}
        idt = gdt + timedelta(days=int(g.integers(1, 7)))
        if kind == "notinv" or idt > SEP30:
            continue
        if kind == "ok":
            invoice(po_id, sup, lines, idt, lambda ln: rq[ln["line"]], lambda ln: ln["unit_price"])
        elif kind == "tol":
            bump = float(g.uniform(1.004, 1.018))
            invoice(po_id, sup, lines, idt, lambda ln: rq[ln["line"]], lambda ln: r2(ln["unit_price"] * bump))
        elif kind == "price":
            bump = float(g.uniform(1.03, 1.075))
            invoice(po_id, sup, lines, idt, lambda ln: rq[ln["line"]], lambda ln: r2(ln["unit_price"] * bump), "Price above PO")
        elif kind == "qty":
            invoice(po_id, sup, lines, idt, lambda ln: ln["quantity"], lambda ln: ln["unit_price"], "Billed full order")

    # ---------------------------------------------------------------- sales invoices and stock issues (standard cost)
    sales, sales_lines = [], []
    avail = dict(stock)  # running availability (opening + all Sept receipts, conservative)
    for k in range(168):
        c = customers[int(g.integers(len(customers)))]
        sdt = SEP1 + timedelta(days=int(g.integers(0, 30)))
        si_id = f"SI-{k + 1:04d}"
        lines = []
        for ln in range(int(g.integers(1, 4))):
            it = items[int(g.integers(len(items)))]
            qty = int(g.integers(25, 150))
            if avail[it["sku"]] - qty < 200 or any(x["sku"] == it["sku"] for x in lines):
                continue
            avail[it["sku"]] -= qty
            lines.append(dict(invoice_id=si_id, line=len(lines) + 1, sku=it["sku"], quantity=qty, unit_price=r2(it["std_cost"] * g.uniform(1.31, 1.50))))
        if not lines:
            continue
        sales.append(dict(invoice_id=si_id, customer_id=c["customer_id"], invoice_date=d(sdt), due_date=d(sdt + timedelta(days=c["terms_days"]))))
        sales_lines.extend(lines)

    # opening stock = current running stock minus September receipts already added
    sep_received = {}
    for x in grs:
        if x["gr_date"] >= d(SEP1):
            sep_received[x["sku"]] = sep_received.get(x["sku"], 0) + x["quantity"]
    open_stock = [dict(sku=s, quantity=stock[s] - sep_received.get(s, 0), std_cost=item[s]["std_cost"]) for s in stock]

    # ---------------------------------------------------------------- payments and receipts
    payments = []
    for b in open_ap:
        due = date.fromisoformat(b["due_date"])
        if due <= date(2026, 9, 28) and g.random() < 0.9:
            payments.append(dict(payment_id=f"PAY-{len(payments) + 1:04d}", payment_date=d(max(SEP1, due)), bill_id=b["bill_id"], amount=b["amount"]))
    receipts = []
    for inv in open_ar:
        due = date.fromisoformat(inv["due_date"])
        pd_ = due + timedelta(days=int(g.integers(-3, 18)))
        if pd_ <= SEP30 and g.random() < 0.88:
            amt = inv["amount"] if g.random() > 0.08 else r2(inv["amount"] * 0.6)
            receipts.append(dict(receipt_id=f"RC-{len(receipts) + 1:04d}", receipt_date=d(max(SEP1, pd_)), invoice_id=inv["invoice_id"], amount=amt))
    totals = {}
    for ln in sales_lines:
        totals[ln["invoice_id"]] = totals.get(ln["invoice_id"], 0) + ln["quantity"] * ln["unit_price"]
    for s in sales:
        due = date.fromisoformat(s["due_date"])
        if due <= date(2026, 9, 29) and g.random() < 0.75:
            net = r2(totals[s["invoice_id"]])
            gross = r2(net + r2(net * VAT))
            receipts.append(dict(receipt_id=f"RC-{len(receipts) + 1:04d}", receipt_date=d(due + timedelta(days=int(g.integers(0, 2)))), invoice_id=s["invoice_id"], amount=gross))

    # ---------------------------------------------------------------- opening balances
    loans = con.execute("SELECT COALESCE(SUM(l.outstanding), 0) FROM hr_loans l JOIN pf_master m USING(employee_id) WHERE l.status = 'Active'").fetchone()[0]
    ob = {
        "1000": 1_450_000.00, "1100": r2(sum(x["amount"] for x in open_ar)), "1200": r2(sum(x["quantity"] * x["std_cost"] for x in open_stock)),
        "1300": 54_000.00, "1350": r2(max(loans, 25_000)), "1500": 2_400_000.00, "1510": -640_000.00,
        "2000": -r2(sum(x["amount"] for x in open_ap)), "2100": -38_500.00, "2210": -21_300.00, "2220": -18_900.00, "2300": -35_000.00,
        "3000": -2_500_000.00,
    }
    # GRNI: August receipts valued at PO price, not yet invoiced at 31 August
    price = {(x["po_id"], x["line"]): x["unit_price"] for x in po_lines}
    aug_ids = {p for p, _, _ in aug_received}
    ob["2050"] = -r2(sum(x["quantity"] * price[(x["po_id"], x["line"])] for x in grs if x["po_id"] in aug_ids))
    ob["3100"] = -r2(sum(ob.values()))
    opening = [dict(account=a, balance=ob.get(a, 0.0)) for a, _, _ in ACCOUNTS]

    # ---------------------------------------------------------------- manual journals (September)
    manual = []

    def mj(je, when, memo, lines):
        assert abs(sum(x[1] - x[2] for x in lines)) < 0.005, je
        for acc, dr, cr in lines:
            manual.append(dict(je_id=je, je_date=d(when), memo=memo, account=acc, debit=dr, credit=cr))
    mj("MJ-001", date(2026, 9, 1), "September warehouse rent", [("6100", 45_000, 0), ("1000", 0, 45_000)])
    mj("MJ-002", date(2026, 9, 10), "August withholding tax paid", [("2210", 21_300, 0), ("1000", 0, 21_300)])
    mj("MJ-003", date(2026, 9, 10), "August social security paid", [("2220", 18_900, 0), ("1000", 0, 18_900)])
    mj("MJ-004", date(2026, 9, 15), "August VAT paid", [("2100", 38_500, 0), ("1000", 0, 38_500)])
    mj("MJ-005", date(2026, 9, 18), "Electricity and water, September", [("6200", 12_380.40, 0), ("1000", 0, 12_380.40)])
    mj("MJ-006", date(2026, 9, 30), "Fleet fuel accrual, September", [("6300", 8_640, 0), ("2300", 0, 8_640)])
    mj("MJ-007", date(2026, 9, 30), "Depreciation, September", [("6400", 40_000, 0), ("1510", 0, 40_000)])
    mj("MJ-008", date(2026, 9, 30), "Insurance prepayment released", [("6500", 4_500, 0), ("1300", 0, 4_500)])
    mj("MJ-009", date(2026, 9, 30), "Bank charges, September", [("6900", 612.75, 0), ("1000", 0, 612.75)])

    write(con, "erp_accounts", [dict(account=a, account_name=n, account_type=t) for a, n, t in ACCOUNTS], ["account", "account_name", "account_type"])
    write(con, "erp_opening", opening, ["account", "balance"])
    write(con, "erp_items", items, ["sku", "name", "std_cost"])
    write(con, "erp_open_stock", open_stock, ["sku", "quantity", "std_cost"])
    write(con, "erp_suppliers", suppliers, ["supplier_id", "supplier_name", "terms_days", "lead_days", "bank_change_pending"])
    write(con, "erp_customers", customers, ["customer_id", "customer_name", "terms_days", "credit_limit"])
    write(con, "erp_open_ap", open_ap, ["bill_id", "supplier_id", "bill_date", "due_date", "amount"])
    write(con, "erp_open_ar", open_ar, ["invoice_id", "customer_id", "invoice_date", "due_date", "amount"])
    write(con, "erp_requisitions", prs, ["pr_id", "pr_date", "department", "requester", "category", "amount", "budget_status", "status"])
    write(con, "erp_po", pos, ["po_id", "pr_id", "supplier_id", "po_date"])
    write(con, "erp_po_lines", po_lines, ["po_id", "line", "sku", "quantity", "unit_price"])
    write(con, "erp_receipts_goods", grs, ["gr_id", "po_id", "line", "sku", "quantity", "gr_date"])
    write(con, "erp_vendor_invoices", invs, ["invoice_id", "supplier_id", "po_id", "supplier_ref", "invoice_date", "due_date", "note"])
    write(con, "erp_vendor_invoice_lines", inv_lines, ["invoice_id", "line", "sku", "quantity", "unit_price"])
    write(con, "erp_sales", sales, ["invoice_id", "customer_id", "invoice_date", "due_date"])
    write(con, "erp_sales_lines", sales_lines, ["invoice_id", "line", "sku", "quantity", "unit_price"])
    write(con, "erp_payments", payments, ["payment_id", "payment_date", "bill_id", "amount"])
    write(con, "erp_cash_receipts", receipts, ["receipt_id", "receipt_date", "invoice_id", "amount"])
    write(con, "erp_manual", manual, ["je_id", "je_date", "memo", "account", "debit", "credit"])
    print(f"erp: {len(prs)} requisitions, {len(pos)} POs, {len(grs)} receipt lines, {len(invs)} vendor invoices, {len(sales)} sales invoices, "
          f"{len(payments)} payments, {len(receipts)} receipts")


def main() -> None:
    con = sqlite3.connect(OUT_DB)
    build(con)
    con.commit()
    con.execute("VACUUM")
    con.close()


if __name__ == "__main__":
    main()
