"""School fee-to-payment demo: invoices per student, virtual-account payments allocated oldest-first, unidentified payments,
arrears and guardian reminders. Read-only store; payment assignments made by the reviewer come from the browser session."""
from __future__ import annotations

from collections import defaultdict
from datetime import date
from functools import lru_cache

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from ..modules import datasets as DS
from . import demos

router = APIRouter(prefix="/api/v1/demos/school", tags=["demos"])
STAGES = [(1, 14, "Friendly reminder"), (15, 44, "Second reminder"), (45, 10_000, "Meeting with the finance office")]


@lru_cache(maxsize=1)
def store() -> tuple[dict, list, list]:
    students = {s["student_id"]: s for s in demos._rows("SELECT * FROM ed_students")}
    return students, demos._rows("SELECT * FROM ed_invoices ORDER BY due_date, issued_date, invoice_id"), demos._rows("SELECT * FROM ed_payments ORDER BY paid_date, payment_id")


def as_of() -> date:
    return demos.as_of()


def allocate(assign: dict[str, str] | None = None) -> dict:
    """Oldest-first allocation of each student's payments to their invoices. Returns invoices with paid/balance/status,
    per-student balances and the payments that still have no student."""
    students, invoices, payments = store()
    assign = assign or {}
    pays = defaultdict(list)
    unidentified = []
    for p in payments:
        sid = p["student_id"] or assign.get(p["payment_id"])
        if sid in students:
            pays[sid].append(p)
        else:
            unidentified.append(p)
    inv_by = defaultdict(list)
    for i in invoices:
        inv_by[i["student_id"]].append(dict(i, paid=0.0))
    today = as_of()
    out_inv, per_student = [], {}
    for sid, s in students.items():
        invs = inv_by.get(sid, [])
        credit = 0.0
        for p in sorted(pays.get(sid, []), key=lambda x: x["paid_date"]):
            left = p["amount"]
            for i in invs:
                if left <= 0:
                    break
                need = round(i["amount"] - i["paid"], 2)
                if need <= 0:
                    continue
                take = min(need, left)
                i["paid"] = round(i["paid"] + take, 2)
                left = round(left - take, 2)
                if i["paid"] >= i["amount"]:
                    i["settled_date"] = p["paid_date"]
            credit += left
        overdue = 0.0
        oldest = None
        for i in invs:
            i["balance"] = round(i["amount"] - i["paid"], 2)
            due = date.fromisoformat(i["due_date"])
            if i["balance"] <= 0.005:
                i["status"] = "Paid" if (i.get("settled_date") or "") <= i["due_date"] else "Paid late"
            elif due >= today:
                i["status"] = "Not yet due" if i["paid"] == 0 else "Partially paid"
            else:
                i["status"] = "Overdue" if i["paid"] == 0 else "Partially paid · overdue"
                overdue += i["balance"]
                oldest = min(oldest or due, due)
            i.update(student_name=s["student_name"], level=s["level"], campus=s["campus"])
            out_inv.append(i)
        per_student[sid] = {"overdue": round(overdue, 2), "oldest_due": oldest.isoformat() if oldest else None,
                            "days_overdue": (today - oldest).days if oldest else 0, "credit": round(credit, 2),
                            "billed": round(sum(i["amount"] for i in invs), 2), "paid": round(sum(i["paid"] for i in invs), 2),
                            "open": round(sum(i["balance"] for i in invs if i["balance"] > 0), 2)}
    return {"invoices": out_inv, "students": per_student, "unidentified": unidentified}


class AssignIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    assignments: dict[str, str] = Field(default_factory=dict, max_length=200)


@lru_cache(maxsize=1)
def base() -> dict:
    return allocate()


def stage_for(days: int) -> str:
    return next(s for lo, hi, s in STAGES if lo <= days <= hi)


# ------------------------------------------------------------------ overview & engine endpoints
@router.post("/overview")
def overview(body: AssignIn):
    a = allocate(body.assignments)
    students, _, _ = store()
    today = as_of()
    due_inv = [i for i in a["invoices"] if i["due_date"] < today.isoformat()]
    billed = sum(i["amount"] for i in due_inv)
    collected = sum(i["paid"] for i in due_inv)
    arrears = [s for s in a["students"].values() if s["overdue"] > 0]
    months = ["2026-07", "2026-08", "2026-09", "2026-10"]
    by_m = {m: [0.0, 0.0] for m in months}
    for i in a["invoices"]:
        if i["period"] in by_m:
            by_m[i["period"]][0] += i["amount"]; by_m[i["period"]][1] += i["paid"]
    by_level = defaultdict(float)
    for sid, s in a["students"].items():
        if s["overdue"] > 0:
            by_level[students[sid]["level"]] += s["overdue"]
    order = sorted(by_level, key=lambda k: (k != "KG B", int(k.split()[-1]) if k != "KG B" else 0))
    return {"tiles": [DS.tile("Collection rate", f"{collected / (billed or 1) * 100:.1f}%", f"of USD {billed:,.0f} due by {today:%d %b}", "lime"),
                      DS.tile("Overdue balance", DS.usd(sum(s['overdue'] for s in arrears)), f"{len(arrears)} students in arrears", "warn"),
                      DS.tile("Unidentified payments", f"{len(a['unidentified'])}", DS.usd(sum(p['amount'] for p in a['unidentified'])) + " to place", "warn" if a["unidentified"] else ""),
                      DS.tile("Credit balances", DS.usd(sum(s['credit'] for s in a['students'].values())), "paid in advance or overpaid")],
            "charts": [DS.bars("Billed vs collected by month (USD)", [date.fromisoformat(m + "-01").strftime("%b %Y") for m in months],
                               [{"name": "Billed", "values": [round(by_m[m][0]) for m in months]}, {"name": "Collected", "values": [round(by_m[m][1]) for m in months]}]),
                       DS.hbars("Overdue balance by level (USD)", [{"label": k, "value": round(by_level[k])} for k in order])],
            "students": len([s for s in students.values() if s["status"] == "Active"])}


@router.post("/unidentified")
def unidentified(body: AssignIn):
    students, _, _ = store()
    a = allocate(body.assignments)
    open_by = defaultdict(list)
    for i in a["invoices"]:
        if i["balance"] > 0:
            open_by[i["student_id"]].append(i)
    out = []
    for p in a["unidentified"]:
        payer = (p["payer_name"] or "").lower()
        cands = []
        for sid, invs in open_by.items():
            s = students[sid]
            g = s["guardian_name"].lower()
            score, why = 0, []
            if payer == g:
                score += 60; why.append("payer is the registered guardian")
            elif payer.split()[-1:] == g.split()[-1:] or payer.split()[:1] == g.split()[:1] and payer.split()[-1:] == s["student_name"].lower().split()[-1:]:
                score += 25; why.append("family name matches")
            amounts = {round(i["balance"], 2) for i in invs} | {round(a["students"][sid]["overdue"], 2)}
            if round(p["amount"], 2) in amounts:
                score += 40; why.append("amount equals an open balance")
            elif any(abs(p["amount"] - x) <= max(1, x * 0.01) for x in amounts):
                score += 15; why.append("amount within 1% of an open balance")
            if score >= 55:
                cands.append({"student_id": sid, "student_name": s["student_name"], "level": s["level"], "class_name": s["class_name"],
                              "guardian_name": s["guardian_name"], "open": a["students"][sid]["open"], "score": score, "reason": "; ".join(why)})
        cands.sort(key=lambda c: -c["score"])
        out.append({**p, "candidates": cands[:3]})
    return {"total": len(out), "items": out}


class ArrearsIn(AssignIn):
    min_days: int = Field(1, ge=1, le=120)
    level: str | None = None
    campus: str | None = None


@router.post("/arrears")
def arrears(body: ArrearsIn):
    students, _, _ = store()
    a = allocate(body.assignments)
    rows = []
    for sid, s in a["students"].items():
        st = students[sid]
        if s["overdue"] <= 0 or s["days_overdue"] < body.min_days or st["status"] != "Active":
            continue
        if (body.level and st["level"] != body.level) or (body.campus and st["campus"] != body.campus):
            continue
        stage = stage_for(s["days_overdue"])
        months = sorted({i["period"] for i in a["invoices"] if i["student_id"] == sid and i["balance"] > 0 and i["due_date"] < as_of().isoformat()})
        rows.append({"student_id": sid, "student_name": st["student_name"], "level": st["level"], "class_name": st["class_name"], "campus": st["campus"],
                     "guardian_name": st["guardian_name"], "overdue": s["overdue"], "oldest_due": s["oldest_due"], "days_overdue": s["days_overdue"],
                     "stage": stage, "months": months, "va_number": st["va_number"]})
    rows.sort(key=lambda r: (-r["days_overdue"], -r["overdue"]))
    return {"total": len(rows), "levels": sorted({s["level"] for s in students.values()}, key=lambda k: (k != "KG B", int(k.split()[-1]) if k != "KG B" else 0)),
            "campuses": sorted({s["campus"] for s in students.values()}), "items": rows,
            "by_stage": {st: sum(1 for r in rows if r["stage"] == st) for _, _, st in STAGES}}


@router.get("/reminder/{student_id}")
def reminder(student_id: str, lang: str = Query("en", pattern="^(en|id)$")):
    """Draft text only: the demo never sends messages. Uses the base allocation (session assignments do not apply here)."""
    students, _, _ = store()
    s = students.get(student_id)
    if not s:
        raise HTTPException(404, "Student not found.")
    a = base()["students"][student_id]
    if a["overdue"] <= 0:
        raise HTTPException(409, "This student has no overdue balance.")
    stage = stage_for(a["days_overdue"])
    due = date.fromisoformat(a["oldest_due"]).strftime("%d %B %Y")
    if lang == "en":
        lines = {"Friendly reminder": f"Dear {s['guardian_name']},\n\nThis is a friendly reminder that school fees for {s['student_name']} ({s['class_name']}) of USD {a['overdue']:,.2f} were due on {due}. If you have already paid, please disregard this message.\n\nPlease pay to virtual account {s['va_number']}. Thank you.",
                 "Second reminder": f"Dear {s['guardian_name']},\n\nOur records show an outstanding balance of USD {a['overdue']:,.2f} for {s['student_name']} ({s['class_name']}), due since {due}. Please settle it to virtual account {s['va_number']}, or contact the finance office to agree a payment plan.\n\nThank you for your attention.",
                 "Meeting with the finance office": f"Dear {s['guardian_name']},\n\nThe balance of USD {a['overdue']:,.2f} for {s['student_name']} ({s['class_name']}) has been outstanding since {due}. We would like to invite you to a short meeting with the finance office this week to agree how it will be settled. Payments can still be made to virtual account {s['va_number']}.\n\nPlease reply to choose a time."}[stage]
    else:
        lines = {"Friendly reminder": f"Yth. Bapak/Ibu {s['guardian_name']},\n\nKami mengingatkan bahwa biaya sekolah ananda {s['student_name']} ({s['class_name']}) sebesar USD {a['overdue']:,.2f} jatuh tempo pada {due}. Abaikan pesan ini jika sudah membayar.\n\nPembayaran melalui virtual account {s['va_number']}. Terima kasih.",
                 "Second reminder": f"Yth. Bapak/Ibu {s['guardian_name']},\n\nCatatan kami menunjukkan tunggakan sebesar USD {a['overdue']:,.2f} untuk ananda {s['student_name']} ({s['class_name']}) sejak {due}. Mohon diselesaikan melalui virtual account {s['va_number']} atau hubungi bagian keuangan untuk menyepakati rencana pembayaran.\n\nTerima kasih.",
                 "Meeting with the finance office": f"Yth. Bapak/Ibu {s['guardian_name']},\n\nTunggakan sebesar USD {a['overdue']:,.2f} untuk ananda {s['student_name']} ({s['class_name']}) belum diselesaikan sejak {due}. Kami mengundang Bapak/Ibu untuk bertemu bagian keuangan minggu ini guna menyepakati penyelesaiannya. Pembayaran tetap dapat dilakukan melalui virtual account {s['va_number']}.\n\nMohon balas pesan ini untuk memilih waktu."}[stage]
    return {"student_id": student_id, "stage": stage, "lang": lang, "text": lines}


# ------------------------------------------------------------------ read-only module views
def ds_students(_p):
    students, _, _ = store()
    a = base()["students"]
    rows = [{**s, **a[sid], "discount": max(s["scholarship_pct"], s["sibling_pct"]),
             "status_label": s["status"] if s["status"] != "Active" else ("In arrears" if a[sid]["overdue"] > 0 else "Up to date")} for sid, s in students.items()]
    act = [r for r in rows if r["status"] == "Active"]
    tiles = [DS.tile("Active students", f"{len(act):,}", f"{len({r['class_name'] + r['campus'] for r in act})} classes, 2 campuses", "lime"),
             DS.tile("New admissions", f"{sum(r['admission'] == 'New' for r in act):,}", "school year 2026/27"),
             DS.tile("With a discount", f"{sum(r['discount'] > 0 for r in act):,}", "scholarship or sibling"),
             DS.tile("In arrears", f"{sum(r['overdue'] > 0 for r in act):,}", "at least one overdue invoice", "warn")]
    charts = [DS.hbars("Students by stage", DS.by(act, "stage")), DS.hbars("Students in arrears by campus", DS.by([r for r in act if r["overdue"] > 0], "campus"), "warn")]
    for r in rows:
        r["status"] = r["status_label"]
    cols = [DS.C("student_id", "Student", "ref"), DS.C("student_name", "Name"), DS.C("class_name", "Class"), DS.C("campus", "Campus"), DS.C("admission", "Admission"),
            DS.C("discount", "Discount %", "num"), DS.C("billed", "Billed", "money"), DS.C("paid", "Paid", "money"), DS.C("overdue", "Overdue", "money"), DS.C("status", "Status", "status")]
    return rows, cols, tiles, charts, ("student_id", "student_name", "guardian_name", "class_name"), "level", "Level"


def ds_invoices(_p):
    rows = base()["invoices"]
    today = as_of().isoformat()
    due = [r for r in rows if r["due_date"] < today]
    tiles = [DS.tile("Invoices issued", f"{len(rows):,}", "July to October 2026", "lime"), DS.tile("Billed", DS.usd(sum(r["amount"] for r in rows)), "after discounts"),
             DS.tile("Discounts given", DS.usd(sum(r["discount"] for r in rows)), "scholarships and siblings"),
             DS.tile("Overdue invoices", f"{sum(r['balance'] > 0 for r in due):,}", DS.usd(sum(r["balance"] for r in due if r["balance"] > 0)), "warn")]
    charts = [DS.hbars("Billed by item (USD)", DS.by(rows, "item", "amount")), DS.hbars("Invoices by status", DS.by(rows, "status"))]
    cols = [DS.C("invoice_id", "Invoice"), DS.C("student_id", "Student", "ref"), DS.C("student_name", "Name"), DS.C("item", "Item"), DS.C("period", "Period"),
            DS.C("due_date", "Due", "date"), DS.C("amount", "Amount", "money"), DS.C("paid", "Paid", "money"), DS.C("balance", "Balance", "money"), DS.C("status", "Status", "status")]
    return rows, cols, tiles, charts, ("invoice_id", "student_id", "student_name"), "item", "Item"


def ds_payments(_p):
    students, _, payments = store()
    rows = [{**p, "student_name": students[p["student_id"]]["student_name"] if p["student_id"] else "—",
             "status": "Allocated" if p["student_id"] else "Unidentified"} for p in payments]
    tiles = [DS.tile("Payments received", f"{len(rows):,}", "July to September 2026", "lime"), DS.tile("Amount received", DS.usd(sum(r["amount"] for r in rows))),
             DS.tile("Through virtual accounts", f"{sum(r['channel'].startswith('VA') for r in rows) / len(rows) * 100:.0f}%", "identified automatically"),
             DS.tile("Unidentified", f"{sum(r['status'] == 'Unidentified' for r in rows)}", "VA not found", "warn")]
    charts = [DS.hbars("Payments by channel", DS.by(rows, "channel")),
              DS.bars("Amount received by month (USD)", ["Jul 2026", "Aug 2026", "Sep 2026"], [{"name": "Received", "values": [round(sum(r["amount"] for r in rows if r["paid_date"][:7] == m)) for m in ("2026-07", "2026-08", "2026-09")]}])]
    cols = [DS.C("payment_id", "Payment"), DS.C("paid_date", "Date", "date"), DS.C("channel", "Channel"), DS.C("va_number", "Virtual account"),
            DS.C("student_id", "Student", "ref"), DS.C("student_name", "Name"), DS.C("payer_name", "Payer"), DS.C("amount", "Amount", "money"), DS.C("status", "Status", "status")]
    return rows, cols, tiles, charts, ("payment_id", "va_number", "student_id", "payer_name"), "channel", "Channel"


VIEWS = {"students": ds_students, "invoices": ds_invoices, "payments": ds_payments}


@router.get("/student/{student_id}")
def student(student_id: str):
    students, _, payments = store()
    s = students.get(student_id)
    if not s:
        raise HTTPException(404, "Student not found.")
    a = base()
    return {"student": {k: v for k, v in s.items() if k not in ("pay_profile", "family_key")}, "balance": a["students"][student_id],
            "invoices": [i for i in a["invoices"] if i["student_id"] == student_id], "payments": [p for p in payments if p["student_id"] == student_id]}


@router.get("/{view}")
def view(view: str, group: str | None = None, q: str | None = None, status: str | None = None,
         page: int = Query(1, ge=1, le=2000), size: int = Query(15, ge=5, le=100)):
    if view not in VIEWS:
        raise HTTPException(404, "Unknown view.")
    rows, cols, tiles, charts, qk, gk, gl = VIEWS[view](None)
    return DS.serve(rows, cols, tiles, charts, page=page, size=size, q=q, q_keys=qk, status=status, group=group, group_key=gk, group_label=gl)
