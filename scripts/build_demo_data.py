"""Build the curated synthetic demo dataset from the SQUBECK demo workbooks.

Usage:
    python scripts/build_demo_data.py <folder-with-*_DEMO_SQUBECK.xlsx>

Outputs (both committed, both synthetic):
    demo_data/demo.sqlite              tables used by the two working portfolio demos
    backend/content/suite_samples.json per-suite entity list + small sanitized previews

Why this script exists
----------------------
The supplied workbooks are linked correctly (WO -> evidence -> AR invoice -> bank line)
but their values are uniform placeholders: every quote grows by exactly $67, parts cost
exceeds the invoice, statuses split 50/37.5/12.5 everywhere, departments are named
"Department 01 Finance". A demo built on that would look fabricated to a finance or HR
buyer. This script keeps the IDs, names, links and dates from the workbooks and
re-derives the values with documented business rules (see docs/DEMO_DATA.md).
All randomness is seeded, so the output is reproducible.
"""
from __future__ import annotations

import hashlib
import json
import math
import sqlite3
import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT_DB = ROOT / "demo_data" / "demo.sqlite"
OUT_SAMPLES = ROOT / "backend" / "content" / "suite_samples.json"
AS_OF = date(2026, 9, 30)  # reporting date shown in both demos
EXCEL_EPOCH = date(1899, 12, 30)

SUITE_FILES = {
    "hris": "HRIS", "purchasing": "PURCHASING", "logistics": "LOGISTICS",
    "accounting": "ACCOUNTING", "tax": "TAX", "engineering": "ENGINEERING",
    "commercial": "COMMERCIAL", "finance": "FINANCE", "operations": "OPERATIONS",
    "document-license": "DOCUMENT_LICENSES", "legal": "LEGAL", "clinic": "CLINIC",
    "pharmacy": "PHARMACY", "education": "EDUCATION", "project-management": "PROJECT",
    "fnb": "FNB", "fmcg": "FMCG",
}
# Columns never shown in public previews, even though the values are synthetic:
# they look like personal, health, bank or government identifiers.
SENSITIVE = ("id_number", "date_of_birth", "bank_account", "account_number", "policy_number",
             "contact", "email", "diagnosis", "complaint", "presenting_note", "registration_number",
             "barcode", "serial", "spouse", "child_", "emergency", "clinical", "note", "phone")


def rng_for(key: str) -> np.random.Generator:
    seed = int(hashlib.sha256(key.encode()).hexdigest()[:12], 16)
    return np.random.default_rng(seed)


def to_date(v) -> date | None:
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return None
    if isinstance(v, (int, float, np.integer, np.floating)):
        return EXCEL_EPOCH + timedelta(days=int(v))
    if isinstance(v, pd.Timestamp):
        return None if pd.isna(v) else v.date()
    if isinstance(v, date):
        return v
    try:
        return pd.to_datetime(v).date()
    except Exception:
        return None


def find(folder: Path, token: str) -> Path:
    hits = sorted(folder.glob(f"*{token}_DEMO_SQUBECK.xlsx"))
    if not hits:
        raise SystemExit(f"Missing workbook for {token} in {folder}")
    return hits[0]


def read(path: Path, sheet: str) -> pd.DataFrame:
    return pd.read_excel(path, sheet_name=sheet, engine="calamine")


# --------------------------------------------------------------------------- engineering
LABOUR_RATE = {"Mechanical": 58.0, "Electrical": 64.0, "Inspection": 46.0, "Field IT": 72.0}
JOB_TYPE = {"Mechanical": "Corrective repair", "Electrical": "Electrical maintenance",
            "Inspection": "Scheduled inspection", "Field IT": "Controls & IT field service"}
REGION_BY_SITE = ["Jakarta", "Bandung", "Surabaya", "Medan", "Semarang"]


def build_engineering(folder: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    eng = find(folder, "ENGINEERING")
    wo = read(eng, "WORK_ORDERS")
    fe = read(eng, "FIELD_EVIDENCE").set_index("work_order_id")
    ta = read(eng, "TECH_ASSIGNMENTS").set_index("work_order_id")
    assets = read(eng, "CLIENT_ASSETS").set_index("asset_code")

    rows, bank = [], []
    for r in wo.itertuples(index=False):
        g = rng_for(r.work_order_id)
        skill = ta.loc[r.work_order_id, "required_skill"]
        hours = float(fe.loc[r.work_order_id, "hours_spent"])
        req = to_date(r.request_date)
        sched = to_date(r.schedule_date)
        done = to_date(r.completion_date)
        asset_type = assets.loc[r.asset_code, "asset_type"] if r.asset_code in assets.index else "Equipment"
        site_no = int(str(r.site_code).split("-")[-1])
        region = REGION_BY_SITE[site_no % len(REGION_BY_SITE)]

        # Value: labour at the skill rate + parts billed at cost plus 15%.
        # Inspections rarely consume parts; repairs usually do.
        uses_parts = g.random() < (0.25 if skill == "Inspection" else 0.8)
        parts_cost = round(float(g.lognormal(mean=5.0, sigma=0.8)), 2) if uses_parts else 0.0
        labour = round(hours * LABOUR_RATE[skill], 2)
        invoice_amount = round(labour + parts_cost * 1.15, 2)

        # Evidence & acceptance come from the workbook; the timeline is re-derived.
        evidence = fe.loc[r.work_order_id, "evidence_completeness"]
        coord = fe.loc[r.work_order_id, "coordinator_review"]
        accept = r.customer_acceptance
        age = (AS_OF - done).days
        extra = 0
        if age > 30 and accept != "Accepted":
            # Older work cannot still be pending: most was accepted, rework adds ~2 weeks.
            extra = 14 if accept == "Rework" else 0
            accept = "Accepted" if g.random() < 0.97 else accept
            evidence, coord = ("Complete", "Verified") if accept == "Accepted" else (evidence, coord)
        accept_date = done + timedelta(days=int(g.integers(1, 7)) + extra) if accept == "Accepted" else None
        if accept_date and accept_date > AS_OF:
            accept, accept_date = "Awaiting acceptance", None

        stage, inv_date, due, inv_id = None, None, None, None
        pay_amount = pay_date = None
        wht = diff = 0.0
        match = None
        if done > AS_OF:
            stage = "Scheduled"
        elif accept == "Rework":
            stage = "Rework requested"
        elif accept != "Accepted":
            stage = "Awaiting evidence" if evidence == "Missing photo" else "Awaiting acceptance"
        else:
            # Lag between acceptance and invoice: the delay the pilot targets.
            lag = int(min(60, max(1, g.lognormal(mean=2.2, sigma=0.75))))
            if g.random() < 0.05:
                lag = 400  # approved work that nobody turned into an invoice
            candidate = accept_date + timedelta(days=lag)
            if candidate > AS_OF:
                stage = "Ready to bill"
            else:
                # Workbook rows 2501-5000 have no AR id (they were "not billable yet"); give them one
                # in a separate range so they never collide with the Accounting workbook's AR ids.
                existing = r.ar_invoice_id if isinstance(r.ar_invoice_id, str) and r.ar_invoice_id else None
                inv_id = existing or f"AR-E{r.work_order_id.split('-')[-1]}"
                inv_date, due = candidate, candidate + timedelta(days=30)
                pay_roll = g.random()
                expected_pay = inv_date + timedelta(days=int(max(3, g.normal(34, 12))))
                if expected_pay > AS_OF or pay_roll < 0.12:
                    stage = "Invoiced"
                else:
                    pay_date = expected_pay
                    kind = g.random()
                    if kind < 0.78:
                        pay_amount, match = invoice_amount, "Matched"
                    elif kind < 0.90:
                        # Customer withheld 2% of the labour portion (sample rate only)
                        wht = round(labour * 0.02, 2)
                        pay_amount = round(invoice_amount - wht, 2)
                        match = "Withholding evidence missing" if g.random() < 0.55 else "Matched with withholding"
                    elif kind < 0.96:
                        diff = round(float(g.uniform(12, 38)), 2)  # bank charge deducted
                        pay_amount, match = round(invoice_amount - diff, 2), "Short payment"
                    else:
                        part = round(invoice_amount * float(g.choice([0.4, 0.5, 0.6])), 2)
                        diff = round(invoice_amount - part, 2)
                        pay_amount, match = part, "Partial payment"
                    stage = "Paid" if match in ("Matched", "Matched with withholding") else "Payment exception"
                    if g.random() < 0.3 and (AS_OF - pay_date).days <= 45:
                        # Receipt arrived without a usable reference: finance must identify it first.
                        stage, match = "Receipt unidentified", "Awaiting match"
        rows.append({
            "work_order_id": r.work_order_id, "customer_name": r.customer_name, "site_code": r.site_code,
            "region": region, "asset_code": r.asset_code, "asset_type": asset_type, "skill": skill,
            "job_type": JOB_TYPE[skill], "technician_id": r.technician_id, "contract_ref": r.contract_ref,
            "request_date": req.isoformat(), "schedule_date": sched.isoformat() if sched else None,
            "completion_date": done.isoformat(), "evidence_status": evidence, "coordinator_review": coord,
            "customer_acceptance": accept, "acceptance_date": accept_date.isoformat() if accept_date else None,
            "labour_hours": hours, "labour_rate": LABOUR_RATE[skill], "labour_amount": labour,
            "parts_cost": parts_cost, "invoice_amount": invoice_amount, "stage": stage,
            "ar_invoice_id": inv_id, "invoice_date": inv_date.isoformat() if inv_date else None,
            "due_date": due.isoformat() if due else None,
            "payment_amount": pay_amount, "payment_date": pay_date.isoformat() if pay_date else None,
            "withholding_amount": wht, "difference_amount": diff, "match_status": match,
        })
        if pay_amount is not None:
            has_ref = stage != "Receipt unidentified"
            bank.append({
                "bank_line_id": f"BNK-{r.work_order_id[3:]}", "statement_date": pay_date.isoformat(),
                "amount": pay_amount, "payer": r.customer_name,
                "reference": inv_id if has_ref else f"TRANSFER {r.customer_name.upper()[:22]}",
                "work_order_id": r.work_order_id if has_ref else None,
                "ar_invoice_id_truth": inv_id,  # used only by tests, never sent to the browser
            })
    return pd.DataFrame(rows), pd.DataFrame(bank)


# --------------------------------------------------------------------------- workforce
DEPARTMENTS = {
    "Group Corporate": ["Finance & Accounting", "Legal & Compliance", "Corporate Planning"],
    "Group Operations": ["Plant Operations", "Maintenance", "Health, Safety & Environment"],
    "Group Commercial": ["Sales", "Marketing", "Customer Service"],
    "Group Technology": ["IT Infrastructure", "Business Applications", "Data & Analytics"],
    "Group Services": ["Human Capital", "General Affairs", "Procurement"],
}
GROUP_WEIGHT = {"Group Corporate": 0.12, "Group Operations": 0.44, "Group Commercial": 0.2,
                "Group Technology": 0.09, "Group Services": 0.15}
LOCATIONS = [("Jakarta HQ", 0.34), ("Surabaya Branch", 0.22), ("Medan Site", 0.2),
             ("Bandung Office", 0.16), ("Remote Hub", 0.08)]
EXIT_CATEGORIES = [("Voluntary resignation", 0.62), ("Contract end", 0.24), ("Employer initiated", 0.09), ("Retirement", 0.05)]


def weighted(g, pairs):
    names, weights = zip(*pairs)
    return names[int(g.choice(len(names), p=np.array(weights) / sum(weights)))]


def build_workforce(folder: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    hris = find(folder, "HRIS")
    em = read(hris, "Employees")
    lb = read(hris, "Leave_Balances")
    out = []
    groups = list(GROUP_WEIGHT.items())
    for r in em.itertuples(index=False):
        g = rng_for(r.employee_id)
        group = weighted(g, groups)
        dept = DEPARTMENTS[group][int(g.integers(0, 3))]
        location = weighted(g, LOCATIONS)
        # Tenure: long tail of veterans plus steady hiring, more hiring in 2025-2026.
        years_back = float(min(14, g.exponential(3.2)))
        join = AS_OF - timedelta(days=int(years_back * 365) + int(g.integers(0, 60)))
        term = None
        cat = None
        # ~11% annualised attrition over the last 24 months
        if g.random() < 0.2 and join < AS_OF - timedelta(days=120):
            window_start = max(join + timedelta(days=90), AS_OF - timedelta(days=730))
            span = (AS_OF - window_start).days
            if span > 0:
                term = window_start + timedelta(days=int(g.integers(0, span)))
                cat = weighted(g, EXIT_CATEGORIES)
        age = int(np.clip(g.normal(34, 8), 20, 58))
        out.append({
            "employee_id": r.employee_id, "full_name": r.full_name, "gender": r.gender,
            "age_band": f"{(age // 10) * 10}-{(age // 10) * 10 + 9}",
            "education_level": r.education_level, "employment_type": r.employment_type,
            "group_name": group.replace("Group ", ""), "department": dept, "job_title": r.job_title,
            "grade": r.grade, "location": location, "join_date": join.isoformat(),
            "terminate_date": term.isoformat() if term else None, "terminate_category": cat,
        })
    emp = pd.DataFrame(out)

    # Leave: keep the workbook's entitlement structure, recompute the balance so that
    # available = opening + carried + accrued - used - expired - reserved + exit adj.
    leave = lb[lb.leave_type_code == "ANNUAL"].copy()
    rows = []
    active = set(emp[emp.terminate_date.isna()].employee_id)
    for r in leave.itertuples(index=False):
        if r.employee_id not in active:
            continue
        g = rng_for("leave" + r.employee_id)
        entitlement = 12 if g.random() < 0.7 else 15
        accrued = round(entitlement * (AS_OF.month / 12), 1)
        carried = float(min(6, max(0, round(g.normal(2.5, 2.2)))))
        used = float(min(accrued + carried, max(0, round(g.normal(accrued * 0.65, 3)))))
        reserved = float(g.choice([0, 0, 0, 1, 2, 3]))
        expired = float(carried if g.random() < 0.15 else 0)
        used = float(max(0, min(used, accrued + carried - expired - reserved)))  # no advance leave in this policy
        available = round(accrued + carried - used - expired - reserved, 1)
        rows.append({"employee_id": r.employee_id, "leave_type": "Annual leave", "year": 2026,
                     "entitlement_days": entitlement, "accrued_days": accrued, "carried_forward_days": carried,
                     "used_days": used, "expired_days": expired, "reserved_pending_days": reserved,
                     "available_days": available, "carryover_expiry": "2026-12-31"})
    return emp, pd.DataFrame(rows)


# --------------------------------------------------------------------------- suite previews
def build_samples(folder: Path) -> dict:
    samples = {}
    for slug, token in SUITE_FILES.items():
        path = find(folder, token)
        xl = pd.ExcelFile(path, engine="calamine")
        entities = []
        for sheet in xl.sheet_names:
            df = xl.parse(sheet, nrows=8)
            if df.empty or df.shape[1] < 2:
                continue
            total = pd.read_excel(path, sheet_name=sheet, engine="calamine", usecols=[0]).shape[0]
            cols = [c for c in df.columns if not any(s in str(c).lower() for s in SENSITIVE)]
            prev = df[cols[:9]].copy()
            for c in prev.columns:
                if pd.api.types.is_datetime64_any_dtype(prev[c]):
                    prev[c] = prev[c].dt.strftime("%Y-%m-%d")
                elif ("date" in str(c).lower()) and pd.api.types.is_numeric_dtype(prev[c]):
                    prev[c] = prev[c].map(lambda v: to_date(v).isoformat() if to_date(v) else "")
            prev = prev.astype(object).where(prev.notna(), "")
            entities.append({"sheet": sheet, "rows": int(total), "columns": [str(c) for c in df.columns],
                             "preview_columns": [str(c) for c in prev.columns],
                             "preview": [[str(v) for v in row] for row in prev.head(6).values.tolist()]})
        samples[slug] = {"workbook": path.name.split("-", 1)[-1], "entities": entities}
        print(f"  {slug}: {len(entities)} entities")
    return samples


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    folder = Path(sys.argv[1])
    print("engineering work-to-cash…")
    wo, bank = build_engineering(folder)
    print(wo.stage.value_counts().to_dict())
    print("workforce…")
    emp, leave = build_workforce(folder)
    print("suite previews…")
    samples = build_samples(folder)

    OUT_DB.parent.mkdir(parents=True, exist_ok=True)
    if OUT_DB.exists():
        OUT_DB.unlink()
    con = sqlite3.connect(OUT_DB)
    wo.to_sql("eng_work_orders", con, index=False)
    bank.to_sql("eng_bank_lines", con, index=False)
    emp.to_sql("hr_employees", con, index=False)
    leave.to_sql("hr_leave_balances", con, index=False)
    con.executescript("""
        CREATE INDEX ix_wo_stage ON eng_work_orders(stage);
        CREATE INDEX ix_wo_customer ON eng_work_orders(customer_name);
        CREATE INDEX ix_bank_wo ON eng_bank_lines(work_order_id);
        CREATE INDEX ix_emp_dept ON hr_employees(department);
        CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT);
    """)
    con.execute("INSERT INTO meta VALUES ('as_of', ?)", (AS_OF.isoformat(),))
    con.execute("INSERT INTO meta VALUES ('source', 'SQUBECK synthetic demo workbooks, re-derived by scripts/build_demo_data.py')")
    con.commit()
    con.execute("VACUUM")
    con.close()
    OUT_SAMPLES.write_text(json.dumps(samples, ensure_ascii=False, separators=(",", ":")))
    print(f"wrote {OUT_DB} ({OUT_DB.stat().st_size // 1024} KB) and {OUT_SAMPLES} ({OUT_SAMPLES.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
