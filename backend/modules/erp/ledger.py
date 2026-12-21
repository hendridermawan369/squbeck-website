"""ERP core: three-way match, subledger posting to a general ledger, statements, reconciliations and period close.

Pure functions over one month of documents. Inventory is kept at standard cost: a goods receipt debits inventory at
standard and credits goods-received-not-invoiced (GRNI) at the PO price; any difference, and any difference between the
invoice and the PO price, goes to purchase price variance. Every journal must balance to the cent, and every control
account must equal its subledger before the period can be closed.
"""
from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta

from ..builder import workflow as wf

VAT_RATE = 0.11
CTRL = {"ap": "2000", "ar": "1100", "grni": "2050", "inventory": "1200"}
HOLD_KINDS = ("No receipt", "Quantity above receipt", "Price above tolerance")


@dataclass
class Settings:
    as_of: date
    tolerance_pct: float = 2.0
    decisions: dict[str, str] = field(default_factory=dict)  # vendor invoice id -> approve | reject
    pay_window_days: int = 14
    include_payroll: bool = True
    workflow: dict | None = None  # purchase-requisition approval route; default when None


def c2(x: float) -> float:
    return round(x + (1e-9 if x >= 0 else -1e-9), 2)


class Journal:
    def __init__(self) -> None:
        self.entries: list[dict] = []

    def post(self, je_id: str, when: str, source: str, ref: str, memo: str, lines: list[tuple[str, float, float]]) -> None:
        clean = [(a, c2(dr), c2(cr)) for a, dr, cr in lines if c2(dr) or c2(cr)]
        diff = c2(sum(dr - cr for _, dr, cr in clean))
        if abs(diff) >= 0.005:
            raise ValueError(f"Journal {je_id} does not balance by {diff}")
        self.entries.append({"je_id": je_id, "date": when, "source": source, "ref": ref, "memo": memo,
                             "lines": [{"account": a, "debit": dr, "credit": cr} for a, dr, cr in clean]})


def match_invoices(data: dict, s: Settings) -> list[dict]:
    """Three-way match per vendor invoice, oldest first. Accepted invoices consume received quantity."""
    po_line = {(x["po_id"], x["line"]): x for x in data["po_lines"]}
    received: dict = defaultdict(float)
    for g in data["grs"]:
        received[(g["po_id"], g["line"])] += g["quantity"]
    invoiced: dict = defaultdict(float)
    lines_by_inv = defaultdict(list)
    for ln in data["vinv_lines"]:
        lines_by_inv[ln["invoice_id"]].append(ln)
    po_has_receipt = {g["po_id"] for g in data["grs"]}
    out = []
    for inv in sorted(data["vinv"], key=lambda x: (x["invoice_date"], x["invoice_id"])):
        lines, problems, variance, net, at_po = [], [], 0.0, 0.0, 0.0
        for ln in lines_by_inv[inv["invoice_id"]]:
            pl = po_line[(inv["po_id"], ln["line"])]
            avail = received[(inv["po_id"], ln["line"])] - invoiced[(inv["po_id"], ln["line"])]
            pct = (ln["unit_price"] - pl["unit_price"]) / pl["unit_price"] * 100
            issue = None
            if inv["po_id"] not in po_has_receipt:
                issue = "No receipt"
            elif ln["quantity"] > avail + 1e-9:
                issue = "Quantity above receipt"
            elif pct > s.tolerance_pct + 1e-9:
                issue = "Price above tolerance"
            if issue:
                problems.append(issue)
            v = c2(ln["quantity"] * (ln["unit_price"] - pl["unit_price"]))
            variance += v
            net += ln["quantity"] * ln["unit_price"]
            at_po += ln["quantity"] * pl["unit_price"]
            lines.append({"line": ln["line"], "sku": ln["sku"], "quantity": ln["quantity"], "received": max(0, avail), "po_price": pl["unit_price"],
                          "invoice_price": ln["unit_price"], "price_diff_pct": round(pct, 2), "variance": v, "issue": issue})
        hold = next((k for k in HOLD_KINDS if k in problems), None)
        decision = s.decisions.get(inv["invoice_id"])
        if decision == "reject":
            status = "Rejected"
        elif hold == "Price above tolerance" and decision == "approve":
            status = "Variance approved"
        elif hold:
            status = hold
        else:
            status = "Within tolerance" if abs(variance) >= 0.005 else "Matched"
        posted = status in ("Matched", "Within tolerance", "Variance approved")
        if posted:
            for ln in lines:
                invoiced[(inv["po_id"], ln["line"])] += ln["quantity"]
        net, at_po = c2(net), c2(at_po)
        out.append({**inv, "lines": lines, "net": net, "at_po": at_po, "variance": c2(net - at_po), "vat": c2(net * VAT_RATE),
                    "gross": c2(net + c2(net * VAT_RATE)), "status": status, "posted": posted, "hold": hold if not posted and status != "Rejected" else None,
                    "can_approve": hold == "Price above tolerance"})
    return out


def run(data: dict, s: Settings) -> dict:
    std = {i["sku"]: i["std_cost"] for i in data["items"]}
    names = {a["account"]: a["account_name"] for a in data["accounts"]}
    atype = {a["account"]: a["account_type"] for a in data["accounts"]}
    po_line = {(x["po_id"], x["line"]): x for x in data["po_lines"]}
    sup = {x["supplier_id"]: x for x in data["suppliers"]}
    cus = {x["customer_id"]: x for x in data["customers"]}
    first = s.as_of.replace(day=1).isoformat()
    j = Journal()

    # goods receipts in the period
    for g in data["grs"]:
        if g["gr_date"] < first:
            continue
        pl = po_line[(g["po_id"], g["line"])]
        at_std, at_po = c2(g["quantity"] * std[g["sku"]]), c2(g["quantity"] * pl["unit_price"])
        j.post(g["gr_id"], g["gr_date"], "Goods receipt", g["po_id"], f"{g['quantity']:g} × {g['sku']} received",
               [("1200", at_std, 0), ("5100", max(0, at_po - at_std), max(0, at_std - at_po)), ("2050", 0, at_po)])

    matched = match_invoices(data, s)
    for inv in matched:
        if not inv["posted"]:
            continue
        v = inv["variance"]
        j.post(inv["invoice_id"], inv["invoice_date"], "Vendor invoice", inv["po_id"], f"{sup[inv['supplier_id']]['supplier_name']} {inv['supplier_ref']}",
               [("2050", inv["at_po"], 0), ("5100", max(0, v), max(0, -v)), ("1150", inv["vat"], 0), ("2000", 0, inv["gross"])])

    ap_bill = {b["bill_id"]: b for b in data["open_ap"]}
    paid: dict = defaultdict(float)
    for p in data["payments"]:
        paid[p["bill_id"]] += p["amount"]
        j.post(p["payment_id"], p["payment_date"], "Payment", p["bill_id"], f"Payment to {sup[ap_bill[p['bill_id']]['supplier_id']]['supplier_name']}",
               [("2000", p["amount"], 0), ("1000", 0, p["amount"])])

    sl = defaultdict(list)
    for ln in data["sales_lines"]:
        sl[ln["invoice_id"]].append(ln)
    sold: dict = defaultdict(float)
    sales_out = []
    for si in data["sales"]:
        net = c2(sum(ln["quantity"] * ln["unit_price"] for ln in sl[si["invoice_id"]]))
        vat = c2(net * VAT_RATE)
        cogs = c2(sum(ln["quantity"] * std[ln["sku"]] for ln in sl[si["invoice_id"]]))
        for ln in sl[si["invoice_id"]]:
            sold[ln["sku"]] += ln["quantity"]
        j.post(si["invoice_id"], si["invoice_date"], "Sales invoice", si["customer_id"], cus[si["customer_id"]]["customer_name"],
               [("1100", net + vat, 0), ("4000", 0, net), ("2100", 0, vat)])
        j.post(si["invoice_id"] + "-C", si["invoice_date"], "Stock issue", si["invoice_id"], "Cost of goods shipped at standard", [("5000", cogs, 0), ("1200", 0, cogs)])
        sales_out.append({**si, "gross": c2(net + vat), "net": net, "cogs": cogs})

    ar_inv = {x["invoice_id"]: {**x, "gross": x["amount"]} for x in data["open_ar"]}
    ar_inv.update({x["invoice_id"]: x for x in sales_out})
    collected: dict = defaultdict(float)
    for r in data["receipts"]:
        collected[r["invoice_id"]] += r["amount"]
        j.post(r["receipt_id"], r["receipt_date"], "Customer receipt", r["invoice_id"], f"Receipt from {cus[ar_inv[r['invoice_id']]['customer_id']]['customer_name']}",
               [("1000", r["amount"], 0), ("1100", 0, r["amount"])])

    payroll = data.get("payroll")
    if s.include_payroll and payroll:
        t = payroll
        gross, social, tax, loan, er = c2(t["gross"]), c2(t["social"]), c2(t["tax"]), c2(t["loan"]), c2(t["employer_social"])
        net = c2(gross - social - tax - loan)
        when = s.as_of.replace(day=25).isoformat()
        j.post("PR-" + s.as_of.strftime("%Y%m"), when, "Payroll", "Payroll register", f"{t['employees']} employees, {s.as_of:%B %Y}",
               [("6000", gross, 0), ("6010", er, 0), ("2220", 0, social + er), ("2210", 0, tax), ("1350", 0, loan), ("2200", 0, net)])
        j.post("PP-" + s.as_of.strftime("%Y%m"), when, "Payroll payment", "Bank file", "Net pay transferred (held payments stay payable)",
               [("2200", c2(t["bank_total"]), 0), ("1000", 0, c2(t["bank_total"]))])

    mj = defaultdict(list)
    for m in data["manual"]:
        mj[(m["je_id"], m["je_date"], m["memo"])].append((m["account"], m["debit"], m["credit"]))
    for (je, when, memo), lines in sorted(mj.items(), key=lambda kv: (kv[0][1], kv[0][0])):
        j.post(je, when, "Manual journal", je, memo, lines)

    # ------------------------------------------------------------------ balances
    opening = {o["account"]: o["balance"] for o in data["opening"]}
    dr, cr = defaultdict(float), defaultdict(float)
    for e in j.entries:
        for ln in e["lines"]:
            dr[ln["account"]] += ln["debit"]
            cr[ln["account"]] += ln["credit"]
    tb = []
    for a in data["accounts"]:
        code = a["account"]
        close = c2(opening.get(code, 0) + dr[code] - cr[code])
        tb.append({"account": code, "name": a["account_name"], "type": a["account_type"], "opening": c2(opening.get(code, 0)),
                   "debit": c2(dr[code]), "credit": c2(cr[code]), "closing": close})
    bal = {r["account"]: r["closing"] for r in tb}
    tot_dr, tot_cr = c2(sum(dr.values())), c2(sum(cr.values()))

    revenue = [{"account": a, "name": names[a], "amount": -bal[a]} for a in bal if atype[a] == "revenue"]
    expenses = [{"account": a, "name": names[a], "amount": bal[a]} for a in bal if atype[a] == "expense"]
    rev, exp = c2(sum(x["amount"] for x in revenue)), c2(sum(x["amount"] for x in expenses))
    profit = c2(rev - exp)
    gross_margin = c2(rev - bal.get("5000", 0) - bal.get("5100", 0))
    assets = [{"account": a, "name": names[a], "amount": bal[a]} for a in bal if atype[a] == "asset"]
    liabilities = [{"account": a, "name": names[a], "amount": -bal[a]} for a in bal if atype[a] == "liability"]
    equity = [{"account": a, "name": names[a], "amount": -bal[a]} for a in bal if atype[a] == "equity"] + \
        [{"account": "", "name": f"Profit for {s.as_of:%B %Y}", "amount": profit}]
    A, L, E = (c2(sum(x["amount"] for x in grp)) for grp in (assets, liabilities, equity))

    # ------------------------------------------------------------------ subledgers
    def bucket(days: int) -> str:
        return "Current" if days <= 0 else "1–30" if days <= 30 else "31–60" if days <= 60 else "61–90" if days <= 90 else "Over 90"

    ap_items = []
    for b in data["open_ap"]:
        open_amt = c2(b["amount"] - paid[b["bill_id"]])
        if open_amt > 0.004:
            ap_items.append({"ref": b["bill_id"], "supplier_id": b["supplier_id"], "date": b["bill_date"], "due_date": b["due_date"], "amount": open_amt})
    for inv in matched:
        if inv["posted"]:
            ap_items.append({"ref": inv["invoice_id"], "supplier_id": inv["supplier_id"], "date": inv["invoice_date"], "due_date": inv["due_date"], "amount": inv["gross"]})
    for x in ap_items:
        x["supplier"] = sup[x["supplier_id"]]["supplier_name"]
        x["days_overdue"] = (s.as_of - date.fromisoformat(x["due_date"])).days
        x["bucket"] = bucket(x["days_overdue"])
    ar_items = []
    for ref, x in ar_inv.items():
        open_amt = c2(x["gross"] - collected[ref])
        if open_amt > 0.004:
            days = (s.as_of - date.fromisoformat(x["due_date"])).days
            ar_items.append({"ref": ref, "customer": cus[x["customer_id"]]["customer_name"], "date": x["invoice_date"], "due_date": x["due_date"],
                             "amount": open_amt, "days_overdue": days, "bucket": bucket(days), "partial": collected[ref] > 0})
    invoiced_qty: dict = defaultdict(float)
    for inv in matched:
        if inv["posted"]:
            for ln in inv["lines"]:
                invoiced_qty[(inv["po_id"], ln["line"])] += ln["quantity"]
    received: dict = defaultdict(float)
    first_gr: dict = {}
    for g in data["grs"]:
        k = (g["po_id"], g["line"])
        received[k] += g["quantity"]
        first_gr[k] = min(first_gr.get(k, g["gr_date"]), g["gr_date"])
    po_sup = {p["po_id"]: p["supplier_id"] for p in data["po"]}
    grni_items = []
    for k, q in received.items():
        open_q = q - invoiced_qty[k]
        if open_q > 1e-9:
            pl = po_line[k]
            grni_items.append({"po_id": k[0], "line": k[1], "sku": pl["sku"], "supplier": sup[po_sup[k[0]]]["supplier_name"], "quantity": open_q,
                               "value": c2(open_q * pl["unit_price"]), "received": first_gr[k], "age_days": (s.as_of - date.fromisoformat(first_gr[k])).days})
    sep_rcv: dict = defaultdict(float)
    for g in data["grs"]:
        if g["gr_date"] >= first:
            sep_rcv[g["sku"]] += g["quantity"]
    stock_items = []
    for o in data["open_stock"]:
        q = o["quantity"] + sep_rcv[o["sku"]] - sold[o["sku"]]
        stock_items.append({"sku": o["sku"], "quantity": q, "std_cost": o["std_cost"], "value": c2(q * o["std_cost"])})
    subledger = {"ap": c2(sum(x["amount"] for x in ap_items)), "ar": c2(sum(x["amount"] for x in ar_items)),
                 "grni": c2(sum(x["value"] for x in grni_items)), "inventory": c2(sum(x["value"] for x in stock_items))}
    gl_view = {"ap": -bal["2000"], "ar": bal["1100"], "grni": -bal["2050"], "inventory": bal["1200"]}
    recon = [{"key": k, "name": {"ap": "Accounts payable", "ar": "Accounts receivable", "grni": "Goods received not invoiced", "inventory": "Inventory at standard"}[k],
              "account": CTRL[k], "subledger": subledger[k], "ledger": c2(gl_view[k]), "difference": c2(subledger[k] - gl_view[k]),
              "ok": abs(subledger[k] - gl_view[k]) < 0.01} for k in CTRL]

    # ------------------------------------------------------------------ payment proposal (vendor payment workflow)
    pay_defn = wf.validate(wf.DEFAULTS["vendor_payment"])
    horizon = s.as_of + timedelta(days=s.pay_window_days)
    proposal, excluded = defaultdict(lambda: {"amount": 0.0, "items": 0}), []
    for x in sorted(ap_items, key=lambda r: r["due_date"]):
        if date.fromisoformat(x["due_date"]) > horizon:
            continue
        sp = sup[x["supplier_id"]]
        if sp["bank_change_pending"]:
            excluded.append({**x, "reason": "Bank details changed; call-back verification pending"})
            continue
        p = proposal[x["supplier_id"]]
        p["amount"] += x["amount"]
        p["items"] += 1
        p["earliest_due"] = min(p.get("earliest_due", x["due_date"]), x["due_date"])
    pay_rows = []
    for sid, p in proposal.items():
        amt = c2(p["amount"])
        rec = {"amount": amt, "bank_changed": False, "days_to_due": (date.fromisoformat(p["earliest_due"]) - s.as_of).days}
        pay_rows.append({"supplier": sup[sid]["supplier_name"], "items": p["items"], "amount": amt, "earliest_due": p["earliest_due"],
                         "approvers": [r["role"] for r in wf.route(pay_defn, rec)]})
    pay_rows.sort(key=lambda r: r["earliest_due"])

    # ------------------------------------------------------------------ requisitions → PO → receipt → invoice
    pr_defn = wf.validate(s.workflow) if s.workflow else wf.validate(wf.DEFAULTS["purchase_requisition"])
    po_by_pr = {p["pr_id"]: p for p in data["po"] if p["pr_id"]}
    ordered: dict = defaultdict(float)
    for pl in data["po_lines"]:
        ordered[pl["po_id"]] += pl["quantity"]
    rcv_po: dict = defaultdict(float)
    for k, q in received.items():
        rcv_po[k[0]] += q
    inv_by_po = defaultdict(list)
    for inv in matched:
        inv_by_po[inv["po_id"]].append(inv)
    pipeline = []
    for pr in sorted(data["requisitions"], key=lambda r: r["pr_id"]):
        rt = wf.route(pr_defn, pr)
        po = po_by_pr.get(pr["pr_id"])
        rcv = "–" if not po else "Not received" if not rcv_po[po["po_id"]] else "Received" if rcv_po[po["po_id"]] >= ordered[po["po_id"]] else "Partly received"
        invs = inv_by_po.get(po["po_id"], []) if po else []
        ist = "–" if not po else "Not invoiced" if not invs else ", ".join(sorted({i["status"] for i in invs}))
        pipeline.append({**pr, "route": [r["role"] for r in rt], "route_hours": sum(r["sla_hours"] for r in rt), "po_id": po["po_id"] if po else None,
                         "supplier": sup[po["supplier_id"]]["supplier_name"] if po else None, "receipt": rcv, "invoice": ist})

    # ------------------------------------------------------------------ close
    held = [m for m in matched if m["hold"]]
    unbalanced = [e["je_id"] for e in j.entries if abs(sum(x["debit"] - x["credit"] for x in e["lines"])) >= 0.005]
    old_grni = [x for x in grni_items if x["age_days"] > 30]
    checks = [
        {"check": "Every journal balances", "ok": not unbalanced, "blocking": True, "detail": f"{len(j.entries)} journals checked"},
        {"check": "Trial balance: debits equal credits", "ok": abs(tot_dr - tot_cr) < 0.01, "blocking": True, "detail": f"USD {tot_dr:,.2f} each side"},
        {"check": "Balance sheet balances", "ok": abs(A - L - E) < 0.01, "blocking": True, "detail": f"Assets {A:,.2f} = liabilities and equity {L + E:,.2f}"},
        *[{"check": f"{r['name']} subledger equals account {r['account']}", "ok": r["ok"], "blocking": True,
           "detail": f"Difference USD {r['difference']:,.2f}"} for r in recon],
        {"check": "No vendor invoice left on hold", "ok": not held, "blocking": True,
         "detail": f"{len(held)} invoice(s) need a decision: approve a price variance or reject" if held else "All invoices posted or rejected"},
        {"check": f"Payroll for {s.as_of:%B} posted", "ok": bool(s.include_payroll and payroll), "blocking": True,
         "detail": "Posted from the payroll register" if s.include_payroll and payroll else "Payroll journal not included"},
        {"check": "Receipts not invoiced within 30 days", "ok": not old_grni, "blocking": False,
         "detail": f"{len(old_grni)} line(s), USD {sum(x['value'] for x in old_grni):,.2f}: chase supplier invoices" if old_grni else "None"},
    ]
    can_close = all(c["ok"] for c in checks if c["blocking"])
    fp = hashlib.sha256(json.dumps({"tol": s.tolerance_pct, "dec": dict(sorted(s.decisions.items())), "pay": s.include_payroll,
                                    "wf": pr_defn}, sort_keys=True).encode()).hexdigest()

    cash = bal["1000"]
    counts = defaultdict(int)
    for m in matched:
        counts[m["status"]] += 1
    return {
        "period": s.as_of.strftime("%Y-%m"), "journal": j.entries, "trial_balance": tb, "totals": {"debit": tot_dr, "credit": tot_cr},
        "pnl": {"revenue": revenue, "expenses": expenses, "total_revenue": rev, "total_expenses": exp, "profit": profit, "gross_margin": gross_margin},
        "balance_sheet": {"assets": assets, "liabilities": liabilities, "equity": equity, "total_assets": A, "total_liabilities": L, "total_equity": E},
        "match": matched, "match_counts": dict(counts), "ap_items": ap_items, "ar_items": ar_items, "grni_items": grni_items, "stock_items": stock_items,
        "recon": recon, "payment_proposal": {"rows": pay_rows, "excluded": excluded, "total": c2(sum(r["amount"] for r in pay_rows)), "cash": cash,
                                             "window_days": s.pay_window_days},
        "pipeline": pipeline, "workflow": pr_defn, "checks": checks, "can_close": can_close, "fingerprint": fp,
        "kpis": {"revenue": rev, "gross_margin": gross_margin, "profit": profit, "cash": cash, "ap_open": subledger["ap"], "ar_open": subledger["ar"],
                 "held": len(held), "held_value": c2(sum(m["gross"] for m in held)), "ar_overdue": c2(sum(x["amount"] for x in ar_items if x["days_overdue"] > 0))},
    }
