"""Phase 5 demo data: school fees, clinic & pharmacy, finance (FinSight), raw time punches (TimeOps), manpower plan.

Run after build_demo_data.py and build_demo_data_ext.py:
    python scripts/build_demo_data_phase5.py

Everything here is synthetic and generated with fixed seeds. The sector workbooks (EDUCATION, CLINIC, PHARMACY,
FINANCE, ACCOUNTING) were used to decide which entities, statuses and volumes to model; their placeholder values
("Demo learning program 1", "Demo Customer 002") are replaced by realistic but fictitious names. No patient names,
diagnoses, clinical notes, student birth dates or guardian contacts are generated.
"""
from __future__ import annotations

import csv
import sqlite3
import sys
from datetime import date, datetime, time, timedelta
from pathlib import Path


import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_demo_data import AS_OF, OUT_DB, rng_for, weighted  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "frontend" / "static" / "samples"

FIRST = ["Adi", "Ayu", "Bima", "Citra", "Dewi", "Dimas", "Eka", "Fajar", "Gita", "Hana", "Indra", "Intan", "Joko", "Kirana", "Lestari", "Maya",
         "Nadia", "Nanda", "Oki", "Putri", "Raka", "Rani", "Rizky", "Sari", "Satria", "Tara", "Tegar", "Utami", "Vino", "Wulan", "Yoga", "Zahra",
         "Alya", "Arka", "Bayu", "Clara", "Daffa", "Elang", "Farah", "Galih", "Hafiz", "Keisha", "Laras", "Naufal", "Reza", "Salsa", "Tiara", "Yusuf"]
LAST = ["Wijaya", "Santoso", "Pratama", "Saputra", "Hidayat", "Nugroho", "Kusuma", "Setiawan", "Halim", "Gunawan", "Siregar", "Nasution", "Lubis",
        "Simanjuntak", "Wibowo", "Purnomo", "Hartono", "Susanto", "Rahman", "Firmansyah", "Sihombing", "Tanjung", "Harahap", "Utomo", "Permana"]


def name(g) -> str:
    return f"{FIRST[int(g.integers(len(FIRST)))]} {LAST[int(g.integers(len(LAST)))]}"


def write(con, table: str, rows: list, columns: list[str]) -> None:
    pd.DataFrame(rows, columns=columns).to_sql(table, con, index=False, if_exists="replace")


def month_add(d: date, n: int) -> date:
    m = d.month - 1 + n
    return date(d.year + m // 12, m % 12 + 1, min(d.day, 28))


# =============================================================================== education: school fees
LEVELS = [("KG B", "Kindergarten", 160)] + [(f"Grade {i}", "Primary", 210) for i in range(1, 7)] + \
         [(f"Grade {i}", "Lower secondary", 260) for i in range(7, 10)] + [(f"Grade {i}", "Upper secondary", 310) for i in range(10, 13)]
ENTRY_GRADES = {"KG B", "Grade 1", "Grade 7", "Grade 10"}


def build_school(con) -> None:
    g = rng_for("school")
    students, invoices, payments, guardians = [], [], [], {}
    seq = 0
    for level, stage, tuition in LEVELS:
        for campus in ("North Campus", "South Campus"):
            n_classes = 2 if campus == "South Campus" else 3
            for ci in range(n_classes):
                for _ in range(int(g.integers(22, 29))):
                    seq += 1
                    sid = f"STU-{seq:05d}"
                    last = LAST[int(g.integers(len(LAST)))]
                    family = f"{last}-{int(g.integers(0, 380))}"  # siblings share a family key
                    guardians.setdefault(family, f"{FIRST[int(g.integers(len(FIRST)))]} {last}")
                    new = level in ENTRY_GRADES or g.random() < 0.06
                    status = "Withdrawn" if g.random() < 0.012 else "Active"
                    scholarship = int(weighted(g, [(0, 0.93), (25, 0.045), (50, 0.025)]))
                    profile = weighted(g, [("on_time", 0.70), ("late", 0.15), ("arrears", 0.08), ("advance", 0.04), ("partial", 0.03)])
                    cls = f"{level.replace('Grade ', '')}{'ABC'[ci]}" if level != "KG B" else f"KG-{'ABC'[ci]}"
                    students.append([sid, f"{FIRST[int(g.integers(len(FIRST)))]} {last}", level, stage, cls, campus, guardians[family], family,
                                     f"8808{seq:08d}", "New" if new else "Continuing", scholarship, status, profile, tuition])
    # sibling discount: 10% for second and later child in a family
    fam_count: dict[str, int] = {}
    for s in students:
        fam_count[s[7]] = fam_count.get(s[7], 0) + 1
        s.append(10 if fam_count[s[7]] > 1 else 0)
    cols = ["student_id", "student_name", "level", "stage", "class_name", "campus", "guardian_name", "family_key", "va_number",
            "admission", "scholarship_pct", "status", "pay_profile", "monthly_tuition", "sibling_pct"]

    inv_seq = pay_seq = 0
    months = [date(2026, 7, 1), date(2026, 8, 1), date(2026, 9, 1), date(2026, 10, 1)]
    for s in students:
        sid, level, new, sch, status, profile, tuition, sib = s[0], s[2], s[9] == "New", s[10], s[11], s[12], s[13], s[14]
        gs = rng_for("pay" + sid)
        items = []
        disc_pct = max(sch, sib)
        for m in months:
            if status == "Withdrawn" and m >= date(2026, 9, 1):
                continue
            issued = m - timedelta(days=6)
            items.append(("Tuition", m.strftime("%Y-%m"), tuition, round(tuition * disc_pct / 100, 2), issued, m.replace(day=10)))
        items.append(("Activity fee (semester 1)", "2026-07", 90, 0, date(2026, 6, 20), date(2026, 7, 15)))
        items.append(("Books and materials", "2026-07", 120 if "Grade" in level else 80, 0, date(2026, 6, 20), date(2026, 7, 15)))
        if new:
            items.append(("Development fee (one-time)", "2026-07", 600, 0, date(2026, 6, 1), date(2026, 7, 15)))
        rows = []
        for item, period, gross, disc, issued, due in items:
            inv_seq += 1
            if issued > AS_OF:
                continue
            rows.append([f"INV-{inv_seq:06d}", sid, period, item, gross, disc, round(gross - disc, 2), issued.isoformat(), due.isoformat()])
        invoices.extend(rows)
        # payments by profile (only for invoices due by Oct 10; amounts paid through the student's VA)
        due_rows = sorted(rows, key=lambda r: r[8])
        pays = []
        if profile == "advance":  # pays the first semester (July to December) at once in July
            total = sum(r[6] for r in due_rows if r[2] in ("2026-07", "2026-08", "2026-09")) + 3 * round(tuition * (1 - disc_pct / 100), 2)
            pays.append((date(2026, 7, int(gs.integers(3, 12))), round(total, 2)))
        else:
            by_month: dict[str, float] = {}
            for r in due_rows:
                by_month[r[2]] = by_month.get(r[2], 0) + r[6]
            for period, amt in sorted(by_month.items()):
                due = date.fromisoformat(period + "-10")
                if profile == "on_time":
                    d = due - timedelta(days=int(gs.integers(0, 10)))
                    if period == "2026-10" and gs.random() < 0.35:
                        pays.append((min(d, AS_OF), amt))
                    elif period != "2026-10":
                        pays.append((d, amt))
                elif profile == "late":
                    if period != "2026-10":
                        pays.append((due + timedelta(days=int(gs.integers(4, 38))), amt))
                elif profile == "arrears":
                    if period == "2026-07":
                        pays.append((due + timedelta(days=int(gs.integers(10, 50))), amt if gs.random() < 0.5 else round(amt * 0.5, 2)))
                elif profile == "partial":
                    if period != "2026-10":
                        pays.append((due + timedelta(days=int(gs.integers(0, 20))), round(amt * float(gs.choice([0.5, 0.6, 0.75])), 2)))
        for d, amt in pays:
            if d > AS_OF or amt <= 0:
                continue
            pay_seq += 1
            ch = weighted(gs, [("VA Bank Mandiri", 0.42), ("VA BCA", 0.38), ("VA BNI", 0.12), ("QRIS", 0.05), ("Cashier", 0.03)])
            payments.append([f"PAY-{pay_seq:06d}", s[8], sid, d.isoformat(), ch, amt, s[6]])
    # payments that arrive on a closed or mistyped VA: no student found, payer name only
    gu = rng_for("school-unidentified")
    active = [s for s in students if s[11] == "Active"]
    for i in range(24):
        s = active[int(gu.integers(len(active)))]
        pay_seq += 1
        amt = round(s[13] * (1 - max(s[10], s[14]) / 100), 2) if gu.random() < 0.7 else float(gu.choice([90.0, 120.0, 600.0]))
        wrong_va = f"8808{int(gu.integers(90000000, 99999999))}"
        payments.append([f"PAY-{pay_seq:06d}", wrong_va, None, (AS_OF - timedelta(days=int(gu.integers(1, 40)))).isoformat(),
                         "Bank transfer", amt, s[6] if gu.random() < 0.8 else s[6].split()[0] + " " + s[1].split()[0]])
    write(con, "ed_students", students, cols)
    write(con, "ed_invoices", invoices, ["invoice_id", "student_id", "period", "item", "gross_amount", "discount", "amount", "issued_date", "due_date"])
    write(con, "ed_payments", payments, ["payment_id", "va_number", "student_id", "paid_date", "channel", "amount", "payer_name"])
    print(f"school: {len(students)} students, {len(invoices)} invoices, {len(payments)} payments")


# =============================================================================== clinic & pharmacy
SERVICES = [("GP-01", "GP consultation", "General practice", 18), ("GP-02", "Follow-up consultation", "General practice", 12),
            ("GP-03", "Wound dressing", "General practice", 10), ("GP-04", "Influenza vaccination", "General practice", 22),
            ("MCU-01", "Pre-employment medical check-up", "Medical check-up", 65), ("MCU-02", "Annual executive check-up", "Medical check-up", 140),
            ("DEN-01", "Dental consultation", "Dental", 20), ("DEN-02", "Scaling and polishing", "Dental", 45), ("DEN-03", "Tooth filling", "Dental", 55),
            ("DEN-04", "Tooth extraction", "Dental", 60), ("MAT-01", "Antenatal check", "Maternal care", 25), ("PHY-01", "Physiotherapy session", "Physiotherapy", 30),
            ("LAB-01", "Complete blood count", "Laboratory", 12), ("LAB-02", "Blood glucose", "Laboratory", 5), ("LAB-03", "Cholesterol panel", "Laboratory", 15),
            ("LAB-04", "Urinalysis", "Laboratory", 6), ("DIA-01", "ECG recording", "Diagnostics", 20)]
BRANCHES = ["Kemayoran Clinic", "Bekasi Clinic", "Depok Clinic"]
PAYERS = [("Self-pay", 0.44), ("Sehat Sejahtera Insurance", 0.2), ("Mitra Health TPA", 0.16), ("Corporate: Nusantara Logistics", 0.12), ("Corporate: Garuda Fabrication", 0.08)]
REJECT = ["Referral letter missing", "Service not covered by plan", "Annual limit exceeded", "Duplicate claim", "Eligibility not confirmed"]


def build_clinic(con) -> None:
    g = rng_for("clinic")
    roles = [("General practitioner", 6, ["GP", "MCU", "LAB", "DIA"]), ("Dentist", 3, ["DEN"]), ("Midwife", 2, ["MAT"]), ("Physiotherapist", 2, ["PHY"])]
    providers = []
    for role, n, prefixes in roles:
        for _ in range(n):
            pid = f"PRV-{len(providers) + 1:02d}"
            providers.append([pid, ("dr. " if role in ("General practitioner",) else "drg. " if role == "Dentist" else "") + name(g), role,
                              BRANCHES[len(providers) % 3], ",".join(prefixes)])
    write(con, "cl_providers", providers, ["provider_id", "provider_name", "role", "branch", "service_prefixes"])
    write(con, "cl_services", [list(s) for s in SERVICES], ["service_code", "service_name", "category", "fee"])
    appts, bills = [], []
    start, end = date(2026, 8, 3), date(2026, 10, 16)
    d, aseq, bseq = start, 0, 0
    n_patients = 0
    patients: list[tuple[str, str]] = []
    while d <= end:
        if d.weekday() < 6:  # clinics open Monday to Saturday
            for branch in BRANCHES:
                base = {"Kemayoran Clinic": 34, "Bekasi Clinic": 26, "Depok Clinic": 20}[branch] * (0.6 if d.weekday() == 5 else 1)
                for _ in range(int(g.poisson(base))):
                    aseq += 1
                    if patients and g.random() < 0.38:
                        pt, payer = patients[int(g.integers(len(patients)))]
                    else:
                        n_patients += 1
                        pt, payer = f"PT-{n_patients:06d}", weighted(g, PAYERS)
                        patients.append((pt, payer))
                    prv = [p for p in providers if p[3] == branch]
                    p = prv[int(g.integers(len(prv)))] if prv else providers[0]
                    hour = int(g.choice([8, 9, 10, 11, 13, 14, 15, 16, 18, 19]))
                    at = datetime.combine(d, time(hour, int(g.choice([0, 15, 30, 45]))))
                    kind = weighted(g, [("Booked", 0.55), ("Walk-in", 0.33), ("Follow-up", 0.12)])
                    if d > AS_OF:
                        status = "Cancelled" if g.random() < 0.04 else "Booked"
                    else:
                        status = weighted(g, [("Completed", 0.85), ("No-show", 0.08 if kind != "Walk-in" else 0.0001), ("Cancelled", 0.07)])
                    wait = int(min(120, g.lognormal(2.7, 0.55))) if status == "Completed" else None
                    appts.append([f"APT-{aseq:06d}", pt, branch, p[0], at.isoformat(timespec="minutes"), kind, status, wait, payer])
                    if status == "Completed":
                        pref = p[4].split(",")
                        cands = [s for s in SERVICES if s[0].split("-")[0] in pref]
                        main = cands[int(g.integers(len(cands)))]
                        lines = [main] + ([SERVICES[12 + int(g.integers(4))]] if main[0].startswith("GP") and g.random() < 0.3 else [])
                        billed = float(sum(x[3] for x in lines))
                        bseq += 1
                        if payer == "Self-pay":
                            claim, approved, paid, reason, paid_date = "Not applicable", billed, billed, None, d.isoformat()
                        else:
                            age = (AS_OF - d).days
                            claim = weighted(g, [("Paid", 0.62), ("Approved", 0.14), ("Submitted", 0.12), ("Partially approved", 0.07), ("Rejected", 0.05)])
                            if age < 14 and claim in ("Paid",):
                                claim = "Submitted"
                            if d > AS_OF:
                                claim = "Submitted"
                            approved = billed if claim in ("Paid", "Approved") else round(billed * float(g.choice([0.5, 0.7, 0.8])), 2) if claim == "Partially approved" else 0.0 if claim == "Rejected" else None
                            reason = REJECT[int(g.integers(len(REJECT)))] if claim in ("Rejected", "Partially approved") else None
                            paid = approved if claim == "Paid" else 0.0
                            paid_date = (d + timedelta(days=int(g.integers(18, 50)))).isoformat() if claim == "Paid" else None
                            if paid_date and paid_date > AS_OF.isoformat():
                                claim, paid, paid_date = "Approved", 0.0, None
                        bills.append([f"BIL-{bseq:06d}", f"APT-{aseq:06d}", d.isoformat(), branch, pt, " + ".join(x[1] for x in lines), main[2], payer,
                                      billed, approved, paid, claim, reason, paid_date])
        d += timedelta(days=1)
    write(con, "cl_appointments", appts, ["appointment_id", "patient_ref", "branch", "provider_id", "scheduled_at", "appointment_type", "status", "wait_minutes", "payer"])
    write(con, "cl_bills", bills, ["bill_id", "appointment_id", "visit_date", "branch", "patient_ref", "services", "category", "payer", "billed",
                                   "approved", "paid", "claim_status", "rejection_reason", "paid_date"])
    print(f"clinic: {len(appts)} appointments, {len(bills)} bills, {n_patients} pseudonymous patients")


MEDICINES = [  # name, form, category, pack size, unit cost, storage
    ("Paracetamol 500 mg", "Tablet", "Analgesics", 100, 0.012, "Room"), ("Ibuprofen 400 mg", "Tablet", "Analgesics", 100, 0.025, "Room"),
    ("Mefenamic acid 500 mg", "Tablet", "Analgesics", 100, 0.03, "Room"), ("Paracetamol syrup 120 mg/5 ml", "Bottle 60 ml", "Analgesics", 1, 0.85, "Room"),
    ("Amoxicillin 500 mg", "Capsule", "Antibiotics", 100, 0.045, "Room"), ("Cefadroxil 500 mg", "Capsule", "Antibiotics", 100, 0.11, "Room"),
    ("Azithromycin 500 mg", "Tablet", "Antibiotics", 30, 0.32, "Room"), ("Ciprofloxacin 500 mg", "Tablet", "Antibiotics", 100, 0.08, "Room"),
    ("Metronidazole 500 mg", "Tablet", "Antibiotics", 100, 0.03, "Room"), ("Amoxicillin syrup 125 mg/5 ml", "Bottle 60 ml", "Antibiotics", 1, 1.1, "Room"),
    ("Amlodipine 5 mg", "Tablet", "Cardiovascular", 100, 0.02, "Room"), ("Amlodipine 10 mg", "Tablet", "Cardiovascular", 100, 0.03, "Room"),
    ("Captopril 25 mg", "Tablet", "Cardiovascular", 100, 0.015, "Room"), ("Bisoprolol 5 mg", "Tablet", "Cardiovascular", 100, 0.06, "Room"),
    ("Simvastatin 20 mg", "Tablet", "Cardiovascular", 100, 0.035, "Room"), ("Metformin 500 mg", "Tablet", "Diabetes", 100, 0.02, "Room"),
    ("Glimepiride 2 mg", "Tablet", "Diabetes", 100, 0.05, "Room"), ("Insulin glargine 100 IU/ml pen", "Pen 3 ml", "Diabetes", 1, 9.5, "Cold chain 2–8 °C"),
    ("Omeprazole 20 mg", "Capsule", "Gastrointestinal", 100, 0.04, "Room"), ("Antacid suspension", "Bottle 150 ml", "Gastrointestinal", 1, 0.9, "Room"),
    ("Domperidone 10 mg", "Tablet", "Gastrointestinal", 100, 0.03, "Room"), ("Oral rehydration salts", "Sachet", "Gastrointestinal", 50, 0.08, "Room"),
    ("Loperamide 2 mg", "Tablet", "Gastrointestinal", 100, 0.03, "Room"), ("Cetirizine 10 mg", "Tablet", "Respiratory & allergy", 100, 0.015, "Room"),
    ("Salbutamol inhaler 100 mcg", "Inhaler", "Respiratory & allergy", 1, 2.4, "Room"), ("Ambroxol 30 mg", "Tablet", "Respiratory & allergy", 100, 0.02, "Room"),
    ("Dextromethorphan syrup", "Bottle 60 ml", "Respiratory & allergy", 1, 0.75, "Room"), ("Vitamin C 500 mg", "Tablet", "Vitamins", 100, 0.02, "Room"),
    ("Vitamin B complex", "Tablet", "Vitamins", 100, 0.012, "Room"), ("Folic acid 400 mcg", "Tablet", "Vitamins", 100, 0.01, "Room"),
    ("Ferrous sulfate 300 mg", "Tablet", "Vitamins", 100, 0.012, "Room"), ("Calcium lactate 500 mg", "Tablet", "Vitamins", 100, 0.01, "Room"),
    ("Hydrocortisone cream 1%", "Tube 15 g", "Topical", 1, 0.95, "Room"), ("Gentamicin cream 0.1%", "Tube 5 g", "Topical", 1, 0.7, "Room"),
    ("Povidone iodine 10%", "Bottle 60 ml", "Topical", 1, 1.2, "Room"), ("Influenza vaccine (quadrivalent)", "Pre-filled syringe", "Vaccines", 1, 8.0, "Cold chain 2–8 °C"),
    ("Tetanus toxoid vaccine", "Vial", "Vaccines", 1, 1.6, "Cold chain 2–8 °C"), ("Lidocaine 2% injection", "Ampoule 2 ml", "Dental & procedures", 10, 0.35, "Room"),
    ("Sterile gauze 10 x 10 cm", "Pack of 10", "Consumables", 1, 0.4, "Room"), ("Disposable syringe 3 ml", "Piece", "Consumables", 100, 0.05, "Room"),
    ("Examination gloves (M)", "Box of 100", "Consumables", 1, 4.2, "Room"), ("Surgical mask", "Box of 50", "Consumables", 1, 2.1, "Room"),
    ("Blood glucose test strip", "Box of 50", "Consumables", 1, 7.5, "Room"), ("Alcohol swab", "Box of 100", "Consumables", 1, 1.3, "Room"),
]
VENDORS = [("VND-01", "Prima Farma Distribusi", 3), ("VND-02", "Sinar Medika Supply", 5), ("VND-03", "Cold Chain Pharma Logistics", 7), ("VND-04", "Bina Alkes Nusantara", 4)]


def build_pharmacy(con) -> None:
    g = rng_for("pharmacy")
    products, lots, usage, pos = [], [], [], []
    lot_seq = po_seq = 0
    for i, (nm, form, cat, pack, cost, storage) in enumerate(MEDICINES, start=1):
        sku = f"MED-{i:03d}"
        vendor = VENDORS[2] if storage.startswith("Cold") else VENDORS[3] if cat == "Consumables" else VENDORS[int(g.integers(2))]
        daily = float(g.uniform(30, 400)) if pack >= 50 else float(g.uniform(2, 20)) if pack > 1 else float(g.uniform(0.5, 6))
        products.append([sku, nm, form, cat, pack, cost, storage, vendor[0], vendor[1], vendor[2], round(daily, 2)])
        for k in range(90):  # daily issues for the last 90 days
            day = AS_OF - timedelta(days=89 - k)
            if day.weekday() == 6:
                continue
            q = int(g.poisson(daily * (1.25 if day.month == 9 else 1)))
            if q:
                usage.append([sku, day.isoformat(), q])
        stock_days = float(g.choice([5, 12, 25, 40, 70, 120], p=[0.12, 0.2, 0.25, 0.2, 0.15, 0.08]))
        remaining = daily * stock_days
        for n in range(int(g.integers(1, 4))):
            lot_seq += 1
            received = AS_OF - timedelta(days=int(g.integers(10, 300)))
            shelf = int(g.choice([270, 365, 540, 730])) if storage == "Room" else int(g.choice([180, 240, 365]))
            expiry = received + timedelta(days=shelf)
            share = remaining / (3 - n if n < 2 else 1)
            qty = max(0, int(round(share if n < 2 else remaining)))
            remaining -= qty
            status = "Quarantine" if g.random() < 0.035 or lot_seq in (17, 58) else "Released"
            if g.random() < 0.07:  # some short-dated or expired lots, as in any real store
                expiry = AS_OF + timedelta(days=int(g.integers(-25, 75)))
            lots.append([f"LOT-{lot_seq:05d}", sku, received.isoformat(), expiry.isoformat(), qty, f"{'C' if storage.startswith('Cold') else 'R'}-{int(g.integers(1, 9))}{'ABCD'[int(g.integers(4))]}",
                         status])
        if g.random() < 0.28:
            po_seq += 1
            pos.append([f"PO-PH-{po_seq:04d}", sku, vendor[1], int(round(daily * float(g.uniform(20, 45)))), (AS_OF + timedelta(days=int(g.integers(1, vendor[2] + 3)))).isoformat()])
    write(con, "ph_products", products, ["sku", "name", "form", "category", "pack_size", "unit_cost", "storage", "vendor_id", "vendor_name", "lead_days", "planned_daily"])
    write(con, "ph_lots", lots, ["lot_id", "sku", "received_date", "expiry_date", "quantity", "bin", "status"])
    write(con, "ph_usage", usage, ["sku", "usage_date", "quantity"])
    write(con, "ph_open_pos", pos, ["po_id", "sku", "vendor_name", "quantity", "expected_date"])
    print(f"pharmacy: {len(products)} products, {len(lots)} lots, {len(pos)} open POs")


# =============================================================================== finance (FinSight)
CUSTOMERS = ["Nusantara Logistics", "Garuda Fabrication", "Samudra Port Services", "Bintang Retail Group", "Mandala Property Management",
             "Kencana Food Industries", "Cahaya Energi Solusi", "Puncak Hospitality", "Rajawali Cement Works", "Lautan Shipping Lines",
             "Delta Agro Processing", "Harmoni Data Centers", "Satria Mining Services", "Pelita School Foundation", "Arunika Hospitals"]
SUPPLIERS = ["Sinar Teknik Mandiri", "Prima Elektrik", "Berkah Sparepart", "Mitra Safety Equipment", "Global Fasteners Indonesia", "Andalan Rental Alat",
             "Citra Logistik Ekspres", "Bumi Pelumas", "Duta IT Solutions", "Graha Office Supplies", "Jaya Scaffolding", "Karya Uniform", "Nusa Catering",
             "Pratama Fuel", "Rekayasa Kalibrasi"]
COST_CENTERS = ["Field Services", "Workshop", "Projects", "Sales", "Finance", "Human Capital", "IT", "General Affairs"]
ACCOUNTS = [("6100", "Salaries and wages"), ("6110", "Overtime"), ("6200", "Travel and accommodation"), ("6210", "Vehicle and fuel"),
            ("6300", "Repairs and maintenance"), ("6400", "Subcontractors"), ("6500", "IT subscriptions"), ("6600", "Professional fees"),
            ("6700", "Training"), ("6800", "Office and utilities")]
BANKS = [("ACC-OP1", "Operating account — Bank Mandiri", "•••• 4821", 2_150_000), ("ACC-OP2", "Collections account — BCA", "•••• 7730", 620_000),
         ("ACC-PAY", "Payroll account — BNI", "•••• 1094", 180_000), ("ACC-TAX", "Tax account — BRI", "•••• 3358", 95_000)]


def build_finance(con) -> None:
    g = rng_for("finsight")
    # customers with a payment habit (average days paid after due date)
    cust = [[f"CUS-{i + 1:03d}", c, int(g.choice([0, 5, 12, 20, 35, 55], p=[0.25, 0.2, 0.2, 0.15, 0.12, 0.08])), int(g.choice([30, 45, 60]))] for i, c in enumerate(CUSTOMERS)]
    write(con, "fn_customers", cust, ["customer_id", "customer_name", "avg_days_late", "terms_days"])
    ar = []
    for i in range(420):
        c = cust[int(g.integers(len(cust)))]
        inv_date = date(2026, 1, 5) + timedelta(days=int(g.integers(0, 268)))
        due = inv_date + timedelta(days=c[3])
        amt = round(float(g.lognormal(10.15, 0.7)), 2)
        paid_on = due + timedelta(days=int(max(-10, g.normal(c[2], 8))))
        if paid_on > AS_OF or g.random() < 0.035:  # a few invoices are disputed and stay unpaid
            paid_on = None
        ar.append([f"AR-{i + 1:05d}", c[0], c[1], inv_date.isoformat(), due.isoformat(), amt, paid_on.isoformat() if paid_on else None])
    write(con, "fn_ar_invoices", ar, ["invoice_id", "customer_id", "customer_name", "invoice_date", "due_date", "amount", "paid_date"])
    ap = []
    for i in range(380):
        s = SUPPLIERS[int(g.integers(len(SUPPLIERS)))]
        bill_date = date(2026, 1, 3) + timedelta(days=int(g.integers(0, 270)))
        terms = int(g.choice([14, 30, 45]))
        due = bill_date + timedelta(days=terms)
        amt = round(float(g.lognormal(8.8, 0.8)), 2)
        paid_on = due + timedelta(days=int(g.integers(-5, 12)))
        if paid_on > AS_OF:
            paid_on = None
        cc = COST_CENTERS[int(g.integers(len(COST_CENTERS)))]
        ap.append([f"AP-{i + 1:05d}", s, bill_date.isoformat(), due.isoformat(), amt, paid_on.isoformat() if paid_on else None, cc])
    write(con, "fn_ap_bills", ap, ["bill_id", "supplier_name", "bill_date", "due_date", "amount", "paid_date", "cost_center"])
    # daily balances per account from opening + flows (collections in, supplier payments out, payroll on the 25th, tax on the 15th)
    daily, d = [], date(2026, 1, 1)
    bal = {b[0]: float(b[3]) for b in BANKS}
    ar_by_day: dict[str, float] = {}
    ap_by_day: dict[str, float] = {}
    for r in ar:
        if r[6]:
            ar_by_day[r[6]] = ar_by_day.get(r[6], 0) + r[5]
    for r in ap:
        if r[5]:
            ap_by_day[r[5]] = ap_by_day.get(r[5], 0) + r[4]
    while d <= AS_OF:
        k = d.isoformat()
        bal["ACC-OP2"] += ar_by_day.get(k, 0)
        bal["ACC-OP1"] -= ap_by_day.get(k, 0)
        if d.weekday() == 4 and bal["ACC-OP2"] > 250_000:  # weekly sweep collections → operating
            sweep = bal["ACC-OP2"] - 200_000
            bal["ACC-OP2"] -= sweep; bal["ACC-OP1"] += sweep
        if d.day == 24:
            bal["ACC-OP1"] -= 720_000; bal["ACC-PAY"] += 720_000
        if d.day == 25:
            bal["ACC-PAY"] -= 712_000 + float(g.uniform(-15_000, 15_000))
        if d.day == 12:
            bal["ACC-OP1"] -= 160_000; bal["ACC-TAX"] += 160_000
        if d.day == 15:
            bal["ACC-TAX"] -= 152_000 + float(g.uniform(-8_000, 8_000))
        bal["ACC-OP1"] += float(g.normal(1_800, 9_000))  # other receipts and payments
        for b in BANKS:
            daily.append([k, b[0], round(bal[b[0]], 2)])
        d += timedelta(days=1)
    write(con, "fn_accounts", [list(b[:3]) for b in BANKS], ["account_id", "account_name", "masked_number"])
    write(con, "fn_cash_daily", daily, ["balance_date", "account_id", "closing_balance"])
    budget = []
    for cc in COST_CENTERS:
        size = {"Field Services": 3.2, "Workshop": 1.6, "Projects": 2.4, "Sales": 1.1, "Finance": 0.6, "Human Capital": 0.6, "IT": 0.9, "General Affairs": 0.8}[cc]
        for code, acc in ACCOUNTS:
            base = size * {"6100": 52_000, "6110": 6_000, "6200": 4_000, "6210": 5_000, "6300": 7_000, "6400": 9_000, "6500": 2_500, "6600": 2_000, "6700": 1_500, "6800": 3_000}[code]
            if code == "6400" and cc not in ("Field Services", "Projects", "Workshop"):
                continue
            drift = float(g.normal(1.0, 0.08)) + (0.18 if (cc, code) in (("Field Services", "6110"), ("Projects", "6400"), ("IT", "6500")) else 0)
            for m in range(1, 13):
                b = round(base * float(g.uniform(0.95, 1.05)), 2)
                act = round(b * drift * float(g.uniform(0.85, 1.12)), 2) if m <= 9 else None
                committed = round(b * float(g.uniform(0.1, 0.45)), 2) if m in (10, 11) and code in ("6300", "6400", "6500", "6600") else 0.0
                budget.append([cc, code, acc, f"2026-{m:02d}", b, act, committed])
    write(con, "fn_budget", budget, ["cost_center", "account_code", "account_name", "period", "budget", "actual", "committed"])
    tasks = [("Bank reconciliation — operating account", "Treasury", 2), ("Bank reconciliation — collections account", "Treasury", 2),
             ("Bank reconciliation — payroll account", "Treasury", 2), ("Bank reconciliation — tax account", "Treasury", 2),
             ("Revenue cut-off: completed work orders not yet invoiced", "Billing", 3), ("AR aging review and bad-debt provision", "Credit control", 4),
             ("AP accruals for goods received not invoiced", "Accounts payable", 3), ("Payroll journal and statutory deductions", "Payroll", 2),
             ("Depreciation run and fixed-asset additions", "General ledger", 3), ("Prepaid expenses amortisation", "General ledger", 3),
             ("VAT input/output reconciliation", "Tax", 4), ("Withholding tax (PPh 23) reconciliation", "Tax", 4),
             ("Intercompany balances agreed", "General ledger", 4), ("Inventory count variance posted", "Warehouse finance", 3),
             ("FX revaluation of USD balances", "General ledger", 4), ("Trial balance review", "Finance manager", 5),
             ("Budget vs actual commentary", "FP&A", 6), ("Management pack issued", "Finance manager", 7)]
    close = []
    for i, (t, owner, wd) in enumerate(tasks, start=1):
        status = weighted(g, [("Done", 0.6), ("In review", 0.2), ("Open", 0.15), ("Blocked", 0.05)]) if wd <= 4 else weighted(g, [("Open", 0.6), ("In review", 0.25), ("Done", 0.15)])
        if t.startswith("Intercompany"):
            status = "Blocked"  # waiting for the sister company's confirmation
        close.append([f"CL-{i:02d}", "2026-09", t, owner, wd, status, f"EV-2609-{i:02d}" if status in ("Done", "In review") else None])
    write(con, "fn_close_tasks", close, ["task_id", "period", "task", "owner_role", "due_workday", "status", "evidence_ref"])
    print(f"finance: {len(ar)} AR invoices, {len(ap)} AP bills, {len(budget)} budget lines")


# =============================================================================== TimeOps raw punches
SHIFTS = {"M": ("Morning", time(7), time(15)), "A": ("Afternoon", time(15), time(23)), "N": ("Night", time(23), time(7)), "O": ("Office", time(8), time(17))}
WINDOW = (date(2026, 9, 14), date(2026, 9, 27))


def build_timeops(con) -> None:
    emps = pd.read_sql("SELECT employee_id, full_name, department, location, join_date, terminate_date FROM hr_employees", con)
    emps = emps[(emps.terminate_date.isna()) & (emps.join_date < "2026-09-01")]
    shift = emps[emps.department.isin(["Plant Operations", "Maintenance"]) & emps.location.isin(["Surabaya Branch", "Medan Site"])].head(120)
    office = emps[emps.department.isin(["Finance & Accounting", "Human Capital"]) & (emps.location == "Jakarta HQ")].head(60)
    staff, roster, raw, ot = [], [], [], []
    for i, e in enumerate(list(shift.itertuples()) + list(office.itertuples())):
        is_shift = e.department in ("Plant Operations", "Maintenance")
        device = ("FP-SBY-01" if e.location == "Surabaya Branch" else "FP-MDN-01") if is_shift else "FACE-JKT-02"
        pin = str(int(e.employee_id.split("-")[1]))
        staff.append([e.employee_id, e.full_name, e.department, e.location, device, pin, "Rotating shifts" if is_shift else "Office hours"])
        gr = rng_for("roster" + e.employee_id)
        off_day = int(gr.integers(7))
        rot = int(gr.integers(3))
        d = WINDOW[0]
        while d <= WINDOW[1]:
            week = (d - WINDOW[0]).days // 7
            if is_shift:
                code = "OFF" if d.weekday() == off_day else "MAN"[(rot + week) % 3]
            else:
                code = "OFF" if d.weekday() >= 5 else "O"
            if code != "OFF" and gr.random() < 0.02:
                code = "LV"  # approved leave
            roster.append([e.employee_id, d.isoformat(), code])
            work = code in SHIFTS
            rest_day_work = code == "OFF" and gr.random() < 0.03
            if (work and gr.random() > 0.015) or rest_day_work:  # 1.5% absent without notice
                sc = code if work else ("M" if is_shift else "O")
                _, st, en = SHIFTS[sc]
                start = datetime.combine(d, st)
                end = datetime.combine(d + timedelta(days=1) if sc == "N" else d, en)
                if rest_day_work:
                    end = start + timedelta(hours=int(gr.integers(4, 8)))
                t_in = start - timedelta(minutes=int(gr.integers(0, 20)))
                if gr.random() < 0.06:
                    t_in = start + timedelta(minutes=int(gr.integers(6, 46)))
                t_out = end + timedelta(minutes=int(gr.integers(0, 14)))
                if gr.random() < 0.03:
                    t_out = end - timedelta(minutes=int(gr.integers(20, 90)))
                if work and gr.random() < 0.10:
                    extra = float(gr.choice([1, 1.5, 2, 3]))
                    t_out = end + timedelta(hours=extra, minutes=int(gr.integers(0, 10)))
                    if gr.random() < 0.6:
                        ot.append([f"OTR-{len(ot) + 1:05d}", e.employee_id, d.isoformat(), extra, "Approved"])
                if rest_day_work and gr.random() < 0.8:
                    ot.append([f"OTR-{len(ot) + 1:05d}", e.employee_id, d.isoformat(), (end - start).seconds / 3600, "Approved"])
                punches = []
                if gr.random() > 0.01:
                    punches.append((t_in, 0))
                if gr.random() > 0.02:
                    punches.append((t_out, 1))
                if punches and gr.random() < 0.04:  # finger pressed twice
                    t, s = punches[0]
                    punches.append((t + timedelta(seconds=int(gr.integers(5, 70))), s))
                for t, s in punches:
                    if is_shift and gr.random() < 0.05:
                        s = 1 - s  # fingerprint terminals are often left on the wrong in/out key
                    raw.append([device, e.employee_id if not is_shift else pin, t.isoformat(timespec="seconds"), s, "fingerprint" if is_shift else "face"])
            d += timedelta(days=1)
    for k in range(6):  # a contractor enrolled on the fingerprint terminal but not linked to any employee record
        day = WINDOW[0] + timedelta(days=k)
        raw.append(["FP-SBY-01", "99901", datetime.combine(day, time(6, 52)).isoformat(timespec="seconds"), 0, "fingerprint"])
        raw.append(["FP-SBY-01", "99901", datetime.combine(day, time(15, 7)).isoformat(timespec="seconds"), 1, "fingerprint"])
    raw.sort(key=lambda r: (r[0], r[2]))
    write(con, "tm_staff", staff, ["employee_id", "full_name", "department", "location", "device_id", "device_pin", "roster_group"])
    write(con, "tm_roster", roster, ["employee_id", "work_date", "shift_code"])
    write(con, "tm_punches_raw", raw, ["device_id", "device_user", "punched_at", "raw_status", "device_type"])
    write(con, "tm_ot_requests", ot, ["request_id", "employee_id", "work_date", "hours_approved", "status"])
    # downloadable raw exports in each device's own format
    fp = [r for r in raw if r[0] == "FP-SBY-01"][:400]
    with (SAMPLES / "punches-fingerprint-surabaya.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["PIN", "DateTime", "Status", "Verify", "DeviceID"])
        for r in fp:
            w.writerow([r[1], r[2].replace("T", " "), r[3], 1, r[0]])
    face = [r for r in raw if r[0] == "FACE-JKT-02"][:400]
    pd.DataFrame([[r[1], datetime.fromisoformat(r[2]).strftime("%d/%m/%Y"), r[2][11:], "Check In" if r[3] == 0 else "Check Out", "Face"] for r in face],
                 columns=["Emp No", "Date", "Time", "Event", "Verify Mode"]).to_excel(SAMPLES / "punches-faceid-jakarta.xlsx", index=False)
    print(f"timeops: {len(staff)} staff, {len(roster)} roster days, {len(raw)} raw punches, {len(ot)} approved OT requests")


# =============================================================================== Workforce360 manpower plan
def build_manpower(con) -> None:
    g = rng_for("manpower")
    emps = pd.read_sql("SELECT employee_id, department, join_date, terminate_date FROM hr_employees", con)
    pay = pd.read_sql("SELECT employee_id, gross_pay FROM hr_payroll WHERE period = '2026-09'", con)
    avg_gross = emps.merge(pay, on="employee_id").groupby("department").gross_pay.mean().to_dict()
    rows = []
    for q, qend in (("2026-Q1", "2026-03-31"), ("2026-Q2", "2026-06-30"), ("2026-Q3", "2026-09-30"), ("2026-Q4", "2026-12-31")):
        ref = min(qend, AS_OF.isoformat())
        for dept, grp in emps.groupby("department"):
            active = int(((grp.join_date <= ref) & (grp.terminate_date.isna() | (grp.terminate_date > ref))).sum())
            factor = float(g.uniform(0.97, 1.07)) + (0.02 if q == "2026-Q4" else 0)
            if dept in ("Maintenance", "Customer Service") and q in ("2026-Q3", "2026-Q4"):
                factor += 0.05  # approved growth in two departments
            if dept == "Marketing" and q in ("2026-Q3", "2026-Q4"):
                factor -= 0.06  # approved reduction
            approved = int(round(active * factor))
            rows.append([dept, q, approved, round(approved * avg_gross.get(dept, 1500), 2)])
    write(con, "hr_manpower_plan", rows, ["department", "quarter", "approved_headcount", "approved_monthly_cost"])
    print(f"manpower plan: {len(rows)} department-quarters")


def main() -> None:
    con = sqlite3.connect(OUT_DB)
    try:
        build_school(con)
        build_clinic(con)
        build_pharmacy(con)
        build_finance(con)
        build_timeops(con)
        build_manpower(con)
        con.execute("VACUUM")
        con.commit()
    finally:
        con.close()



if __name__ == "__main__":
    main()
