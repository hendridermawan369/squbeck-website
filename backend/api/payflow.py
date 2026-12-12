"""PayFlow demo API. The register is recalculated from the policy and holds sent by the browser. Approval is maker-checker:
the server signs the register fingerprint only when maker and checker differ and nothing blocks; payslips and the bank
file are released only for a register whose fingerprint still matches the signed one."""
from __future__ import annotations

import csv
import hashlib
import hmac
import io
from collections import defaultdict
from functools import lru_cache

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field

from ..config import settings
from ..modules import datasets as DS
from ..modules.payflow import engine as P
from . import demos, timeops

router = APIRouter(prefix="/api/v1/demos/payflow", tags=["demos"])


@lru_cache(maxsize=1)
def source():
    master = demos._rows("SELECT * FROM pf_master ORDER BY employee_id")
    prev = {r["employee_id"]: r["net_pay"] for r in demos._rows("SELECT * FROM pf_previous")}
    cards = timeops.run(timeops.RunIn())["cards"]  # TimeOps with default rules: the approved attendance for this cut-off
    return master, prev, cards


class PolicyIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    proration: str = Field("calendar", pattern="^(calendar|working)$")
    ot_divisor: int = Field(173, ge=150, le=200)
    ot_first_hour: float = Field(1.5, ge=1, le=3)
    ot_next_hours: float = Field(2.0, ge=1, le=4)
    ot_rest_day: float = Field(2.0, ge=1, le=4)
    social_pct: float = Field(3.0, ge=0, le=15)
    employer_social_pct: float = Field(6.24, ge=0, le=20)
    tax_free: float = Field(450.0, ge=0, le=5000)
    tax_low_rate: float = Field(5.0, ge=0, le=40)
    tax_low_band: float = Field(600.0, ge=0, le=10000)
    tax_high_rate: float = Field(15.0, ge=0, le=45)
    variance_pct: float = Field(10.0, ge=1, le=100)
    max_loan_pct: float = Field(30.0, ge=5, le=100)


class RunIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    policy: PolicyIn = PolicyIn()
    holds: list[str] = Field(default_factory=list, max_length=200)


class ApproveIn(RunIn):
    maker: str = Field(min_length=2, max_length=60)
    checker: str = Field(min_length=2, max_length=60)
    fingerprint: str = Field(min_length=64, max_length=64)


class ReleaseIn(RunIn):
    token: str = Field(min_length=64, max_length=64)


def compute(body: RunIn) -> dict:
    master, prev, cards = source()
    return P.compute(master, prev, cards, P.Policy(**body.policy.model_dump()), set(body.holds))


def sign(fp: str) -> str:
    return hmac.new(settings.secret_key.encode(), f"payflow:{fp}".encode(), hashlib.sha256).hexdigest()


@router.post("/run")
def run(body: RunIn):
    r = compute(body)
    t = r["totals"]
    dept = defaultdict(float)
    for ln in r["lines"]:
        dept[ln["department"]] += ln["gross"]
    flags = defaultdict(int)
    for ln in r["lines"]:
        for level, text in ln["checks"]:
            flags[text.split(":")[0].split(" — ")[0] if level != "warn" or "Loan" in text else "Net pay change above threshold"] += 1
    tiles = [DS.tile("Net pay", DS.usd(t["net"], 2), f"{t['employees']} employees · September 2026", "lime"),
             DS.tile("Gross pay", DS.usd(t["gross"], 2), f"overtime {DS.usd(t['overtime'], 2)}"),
             DS.tile("Bank file total", DS.usd(t["bank_total"], 2), f"held {DS.usd(t['held_total'], 2)}"),
             DS.tile("Blocking issues", str(r["blocking"]), "must be resolved before approval", "warn" if r["blocking"] else "")]
    charts = [DS.hbars("Gross pay by department (USD)", [{"label": k, "value": round(v)} for k, v in sorted(dept.items(), key=lambda kv: -kv[1])]),
              DS.hbars("Checks raised", [{"label": k, "value": v} for k, v in sorted(flags.items(), key=lambda kv: -kv[1])], "warn")]
    return {**r, "tiles": tiles, "charts": charts, "policy": body.policy.model_dump()}


@router.post("/approve")
def approve(body: ApproveIn):
    r = compute(body)
    if body.maker.strip().lower() == body.checker.strip().lower():
        raise HTTPException(409, "The checker must be a different person from the maker.")
    if body.fingerprint != r["fingerprint"]:
        raise HTTPException(409, "The register changed after it was submitted. Submit it again.")
    if r["blocking"]:
        raise HTTPException(409, f"{r['blocking']} blocking issue(s) remain. Hold the payment or fix the master data first.")
    return {"token": sign(r["fingerprint"]), "fingerprint": r["fingerprint"], "net": r["totals"]["net"], "bank_total": r["totals"]["bank_total"]}


def released(body: ReleaseIn) -> dict:
    r = compute(body)
    if not hmac.compare_digest(body.token, sign(r["fingerprint"])):
        raise HTTPException(409, "This register is not approved, or it changed after approval.")
    return r


@router.post("/bank-file.csv")
def bank_file(body: ReleaseIn):
    r = released(body)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["sequence", "employee_id", "beneficiary", "bank", "account", "amount_usd", "reference"])
    n = 0
    for ln in r["lines"]:
        if ln["held"] or not ln["bank_account"]:
            continue
        n += 1
        w.writerow([n, ln["employee_id"], ln["full_name"], ln["bank_name"], ln["bank_account"], f"{ln['net']:.2f}", "SALARY 2026-09"])
    w.writerow(["TOTAL", "", "", "", "", f"{r['totals']['bank_total']:.2f}", f"{n} transfers"])
    return Response(buf.getvalue(), media_type="text/csv", headers={"Content-Disposition": 'attachment; filename="payflow-bank-file-2026-09.csv"'})


@router.post("/payslips.pdf")
def payslips(body: ReleaseIn):
    r = released(body)
    from reportlab.lib.pagesizes import A5, landscape
    from reportlab.lib.units import mm
    from reportlab.pdfgen import canvas
    buf = io.BytesIO()
    W, H = landscape(A5)
    c = canvas.Canvas(buf, pagesize=(W, H))
    c.setTitle("PayFlow payslips September 2026")
    for ln in r["lines"]:
        c.setFillColorRGB(0.18, 0.42, 0.27); c.rect(0, H - 18 * mm, W, 18 * mm, fill=1, stroke=0)
        c.setFillColorRGB(1, 1, 1); c.setFont("Helvetica-Bold", 13); c.drawString(12 * mm, H - 11 * mm, "Payslip · September 2026")
        c.setFont("Helvetica", 8); c.drawRightString(W - 12 * mm, H - 11 * mm, "Synthetic demo data · SQUBECK PayFlow")
        c.setFillColorRGB(0.06, 0.12, 0.09); c.setFont("Helvetica-Bold", 11)
        c.drawString(12 * mm, H - 28 * mm, f"{ln['full_name']} ({ln['employee_id']})")
        c.setFont("Helvetica", 9)
        c.drawString(12 * mm, H - 34 * mm, f"{ln['department']} · {ln['site']} · grade {ln['grade']} · paid days factor {ln['days_factor']:.2%}")
        y = H - 46 * mm
        rows = [("Base pay", ln["base"]), ("Transport allowance", ln["transport"]), ("Shift allowance", ln["shift"]),
                ("Meal allowance", ln["meal"]), (f"Overtime ({ln['ot_hours']:g} h)", ln["overtime"])]
        ded = [("Social security", ln["social"]), ("Income tax (withholding)", ln["tax"]), ("Loan installment", ln["loan"])]
        c.setFont("Helvetica-Bold", 9); c.drawString(12 * mm, y, "Earnings"); c.drawString(W / 2 + 4 * mm, y, "Deductions"); y -= 6 * mm
        c.setFont("Helvetica", 9)
        for i in range(max(len(rows), len(ded))):
            if i < len(rows):
                c.drawString(12 * mm, y, rows[i][0]); c.drawRightString(W / 2 - 6 * mm, y, f"{rows[i][1]:,.2f}")
            if i < len(ded):
                c.drawString(W / 2 + 4 * mm, y, ded[i][0]); c.drawRightString(W - 12 * mm, y, f"{ded[i][1]:,.2f}")
            y -= 5.5 * mm
        c.line(12 * mm, y + 2 * mm, W - 12 * mm, y + 2 * mm); y -= 4 * mm
        c.setFont("Helvetica-Bold", 10); c.drawString(12 * mm, y, f"Gross  USD {ln['gross']:,.2f}")
        c.drawRightString(W - 12 * mm, y, f"Net pay  USD {ln['net']:,.2f}")
        c.setFont("Helvetica", 8)
        c.drawString(12 * mm, 12 * mm, "Paid to " + (f"{ln['bank_name']} {ln['bank_account']}" if ln["bank_account"] and not ln["held"] else "— payment held, pay outside the bank file"))
        c.drawRightString(W - 12 * mm, 12 * mm, f"Approved register {r['fingerprint'][:12]}")
        c.showPage()
    c.save()
    return Response(buf.getvalue(), media_type="application/pdf", headers={"Content-Disposition": 'attachment; filename="payflow-payslips-2026-09.pdf"'})


@router.get("/policy")
def policy():
    return {"policy": PolicyIn().model_dump(), "period": P.PERIOD}

