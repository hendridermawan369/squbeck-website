"""ERP core demo API: procure-to-pay, receivables, general ledger and period close for one distributor, September 2026.

Read-only demo store; decisions (approve/reject held invoices), the price tolerance, the payment window and an optional
requisition approval route come from the browser. Closing returns a signature over the exact state that passed the
checks, like PayFlow's approval; nothing is stored.
"""
from __future__ import annotations

import hashlib
import hmac
from collections import defaultdict
from functools import lru_cache

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from ..config import settings
from ..modules import narrative
from ..modules.builder import workflow as wf
from ..modules.erp import ledger as L
from . import demos, payflow

router = APIRouter(prefix="/api/v1/demos/erp", tags=["demos"])
SOURCES = ["Goods receipt", "Vendor invoice", "Payment", "Sales invoice", "Stock issue", "Customer receipt", "Payroll", "Payroll payment", "Manual journal"]


@lru_cache(maxsize=1)
def data() -> dict:
    q = demos._rows
    pf = payflow.compute(payflow.RunIn())["totals"]
    return {
        "accounts": q("SELECT * FROM erp_accounts"), "opening": q("SELECT * FROM erp_opening"), "items": q("SELECT * FROM erp_items"),
        "open_stock": q("SELECT * FROM erp_open_stock"), "suppliers": q("SELECT * FROM erp_suppliers"), "customers": q("SELECT * FROM erp_customers"),
        "open_ap": q("SELECT * FROM erp_open_ap"), "open_ar": q("SELECT * FROM erp_open_ar"), "requisitions": q("SELECT * FROM erp_requisitions"),
        "po": q("SELECT * FROM erp_po"), "po_lines": q("SELECT * FROM erp_po_lines"), "grs": q("SELECT * FROM erp_receipts_goods ORDER BY gr_date, gr_id"),
        "vinv": q("SELECT * FROM erp_vendor_invoices"), "vinv_lines": q("SELECT * FROM erp_vendor_invoice_lines"), "sales": q("SELECT * FROM erp_sales ORDER BY invoice_date, invoice_id"),
        "sales_lines": q("SELECT * FROM erp_sales_lines"), "payments": q("SELECT * FROM erp_payments ORDER BY payment_date"),
        "receipts": q("SELECT * FROM erp_cash_receipts ORDER BY receipt_date"), "manual": q("SELECT * FROM erp_manual"), "payroll": pf,
    }


class StateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tolerance_pct: float = Field(2.0, ge=0, le=10)
    decisions: dict[str, str] = Field(default_factory=dict)
    pay_window_days: int = Field(14, ge=0, le=60)
    include_payroll: bool = True
    workflow: dict | None = None


def compute(body: StateIn) -> dict:
    bad = [k for k, v in body.decisions.items() if v not in ("approve", "reject")]
    if bad or len(body.decisions) > 200:
        raise HTTPException(422, "Each decision must be 'approve' or 'reject'.")
    if body.workflow is not None:
        try:
            wf.validate(body.workflow)
        except wf.WorkflowError as e:
            raise HTTPException(422, "The saved approval route is not valid: " + e.errors[0])
        if body.workflow.get("document") != "purchase_requisition":
            raise HTTPException(422, "The approval route must be for purchase requisitions.")
    r = L.run(data(), L.Settings(as_of=demos.as_of(), tolerance_pct=body.tolerance_pct, decisions=body.decisions,
                                  pay_window_days=body.pay_window_days, include_payroll=body.include_payroll, workflow=body.workflow))
    approved_bad = [k for k, v in body.decisions.items() if v == "approve" and not any(m["invoice_id"] == k and m["can_approve"] for m in r["match"])]
    if approved_bad:
        raise HTTPException(422, f"Only a price variance can be approved; {approved_bad[0]} needs a receipt or a rejection.")
    return r


def facts(r: dict) -> list[dict]:
    k = r["kpis"]
    exp = {x["account"]: x["amount"] for x in r["pnl"]["expenses"]}
    return [
        narrative.fact("revenue", "Revenue", k["revenue"], unit="usd", weight=3),
        narrative.fact("gross_margin", "Gross margin", k["gross_margin"], unit="usd", weight=3,
                       note=f"{k['gross_margin'] / k['revenue'] * 100:.1f}% of revenue" if k["revenue"] else ""),
        narrative.fact("profit", "Profit for the month", k["profit"], unit="usd", weight=3, good="up"),
        narrative.fact("ppv", "Purchase price variance", exp.get("5100", 0), unit="usd", weight=2, good="down"),
        narrative.fact("payroll", "Payroll cost incl. employer social security", exp.get("6000", 0) + exp.get("6010", 0), unit="usd", weight=2),
        narrative.fact("ar_overdue", "Overdue receivables", k["ar_overdue"], unit="usd", weight=2, good="down"),
        narrative.fact("cash", "Cash at month end", k["cash"], unit="usd", weight=2),
        narrative.fact("held", "Vendor invoices on hold", k["held"], unit="count", weight=1, good="down"),
    ]


@router.post("/run")
def run(body: StateIn):
    r = compute(body)
    tb_view = [x for x in r["trial_balance"] if x["opening"] or x["debit"] or x["credit"]]
    by_source = defaultdict(lambda: [0, 0.0])
    for e in r["journal"]:
        by_source[e["source"]][0] += 1
        by_source[e["source"]][1] += sum(x["debit"] for x in e["lines"])
    out = {k: r[k] for k in ("period", "totals", "pnl", "balance_sheet", "match_counts", "recon", "payment_proposal", "pipeline", "workflow",
                             "checks", "can_close", "fingerprint", "kpis")}
    out["match"] = [{k: m[k] for k in ("invoice_id", "supplier_id", "po_id", "supplier_ref", "invoice_date", "due_date", "note", "net", "variance",
                                       "gross", "status", "posted", "hold", "can_approve", "lines")} for m in r["match"]]
    sup = {s["supplier_id"]: s["supplier_name"] for s in data()["suppliers"]}
    for m in out["match"]:
        m["supplier"] = sup[m["supplier_id"]]
    out["trial_balance"] = tb_view
    out["journal_sources"] = [{"source": s, "entries": by_source[s][0], "amount": round(by_source[s][1], 2)} for s in SOURCES if s in by_source]
    out["ap_items"], out["ar_items"] = r["ap_items"], r["ar_items"]
    out["grni_items"] = sorted(r["grni_items"], key=lambda x: -x["age_days"])
    out["narrative"] = narrative.write(facts(r), title=f"{demos.as_of():%B %Y} management commentary")
    return out


class JournalIn(StateIn):
    source: str | None = Field(None, max_length=40)
    account: str | None = Field(None, pattern=r"^\d{4}$")
    q: str | None = Field(None, max_length=60)
    page: int = Field(1, ge=1, le=500)
    size: int = Field(25, ge=5, le=100)


@router.post("/journal")
def journal(body: JournalIn):
    r = compute(StateIn(**body.model_dump(include=set(StateIn.model_fields))))
    rows = r["journal"]
    if body.source:
        rows = [e for e in rows if e["source"] == body.source]
    if body.account:
        rows = [e for e in rows if any(x["account"] == body.account for x in e["lines"])]
    if body.q:
        ql = body.q.lower()
        rows = [e for e in rows if ql in (e["je_id"] + " " + e["ref"] + " " + e["memo"]).lower()]
    rows = sorted(rows, key=lambda e: (e["date"], e["je_id"]))
    names = {a["account"]: a["account_name"] for a in data()["accounts"]}
    start = (body.page - 1) * body.size
    return {"total": len(rows), "page": body.page, "size": body.size, "sources": SOURCES, "accounts": [{"account": k, "name": v} for k, v in names.items()],
            "items": [{**e, "lines": [{**x, "name": names[x["account"]]} for x in e["lines"]]} for e in rows[start:start + body.size]]}


class CloseIn(StateIn):
    approver: str = Field(min_length=2, max_length=60)
    fingerprint: str = Field(min_length=64, max_length=64)


@router.post("/close")
def close(body: CloseIn):
    r = compute(StateIn(**body.model_dump(include=set(StateIn.model_fields))))
    if r["fingerprint"] != body.fingerprint:
        raise HTTPException(409, "The books changed after the checks ran. Run the checks again before closing.")
    if not r["can_close"]:
        failed = [c["check"] for c in r["checks"] if c["blocking"] and not c["ok"]]
        raise HTTPException(409, "The period cannot be closed: " + "; ".join(failed) + ".")
    sig = hmac.new(settings.secret_key.encode(), f"erp-close:{r['period']}:{r['fingerprint']}".encode(), hashlib.sha256).hexdigest()
    return {"period": r["period"], "closed_by": body.approver, "signature": sig, "profit": r["kpis"]["profit"],
            "narrative": narrative.write(facts(r), title=f"{demos.as_of():%B %Y} management commentary")}


@router.get("/workflow-schema")
def workflow_schema():
    return wf.public_schema()

