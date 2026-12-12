"""Phase 6 demo data: PayFlow (payroll master), SalesPulse (sales), StockIQ (multi-warehouse stock), DocuFlow (vendor
documents and licences) and ServiceTrack (service tickets with SLA events).

Run after build_demo_data.py, build_demo_data_ext.py and build_demo_data_phase5.py:
    python scripts/build_demo_data_phase6.py

Synthetic, fixed seeds. The COMMERCIAL, LOGISTICS, PURCHASING, DOCUMENT_LICENSES and OPERATIONS workbooks were used to
choose the entities and statuses; their placeholder values are replaced with realistic but fictitious ones.
"""
from __future__ import annotations

import sqlite3
import sys
from datetime import date, datetime, time, timedelta
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_demo_data import AS_OF, OUT_DB, rng_for, weighted  # noqa: E402
from build_demo_data_phase5 import CUSTOMERS, SUPPLIERS, name, write  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.modules.payflow.engine import Policy as PFPolicy  # noqa: E402
from backend.modules.payflow.engine import tax_for as pf_tax  # noqa: E402


# =============================================================================== PayFlow
def build_payflow(con) -> None:
    g = rng_for("payflow")
    staff = pd.read_sql("SELECT t.employee_id, t.full_name, t.department, t.location, e.grade, e.join_date FROM tm_staff t "
                        "JOIN hr_employees e USING(employee_id)", con)
    pay = pd.read_sql("SELECT employee_id, base_pay FROM hr_payroll WHERE period = '2026-08'", con).set_index("employee_id")
    loans = pd.read_sql("SELECT employee_id, monthly_deduction, outstanding FROM hr_loans WHERE status = 'Active'", con)
    loans = loans.groupby("employee_id").agg(monthly=("monthly_deduction", "sum"), outstanding=("outstanding", "sum"))
    banks = ["Bank Mandiri", "BCA", "BNI", "BRI", "CIMB Niaga"]
    master, prev = [], []
    for e in staff.itertuples():
        base = float(pay.loc[e.employee_id, "base_pay"]) if e.employee_id in pay.index else float(g.uniform(550, 900))
        shift = e.department in ("Plant Operations", "Maintenance")
        bank = banks[int(g.integers(len(banks)))]
        acct = f"•••• {int(g.integers(1000, 9999))}" if g.random() > 0.015 else None  # a few employees without a bank account on file
        master.append([e.employee_id, e.full_name, e.department, e.location, e.grade, round(base, 2), 45.0 if shift else 35.0,
                       4.5 if shift else 3.5, 30.0 if shift else 0.0, bank if acct else None, acct, None, None,
                       float(loans.loc[e.employee_id, "monthly"]) if e.employee_id in loans.index else 0.0,
                       float(loans.loc[e.employee_id, "outstanding"]) if e.employee_id in loans.index else 0.0])
        # August payslip as the same policy would have produced it (22 present days, some overtime)
        m = master[-1]
        aug_gross = m[5] + m[6] + m[8] + m[7] * 22 + float(g.choice([0, 0, 15, 30, 60]))
        aug_social = aug_gross * 0.03
        aug_net = aug_gross - aug_social - pf_tax(aug_gross - aug_social, PFPolicy()) - min(m[13], m[14] or m[13])
        prev.append([e.employee_id, round(aug_gross, 2), round(aug_net, 2)])
    # mid-month movements in September for proration
    idx = list(range(len(master)))
    g.shuffle(idx)
    for k, i in enumerate(idx[:4]):
        master[i][11] = f"2026-09-{15 + k * 2:02d}"  # joined mid-month
        prev = [p for p in prev if p[0] != master[i][0]]
    for k, i in enumerate(idx[4:6]):
        master[i][12] = f"2026-09-{18 + k * 3:02d}"  # left mid-month
    for i in idx[6:9]:
        master[i][5] = round(master[i][5] * 1.12, 2)  # annual increase effective September: shows up as a variance
    write(con, "pf_master", master, ["employee_id", "full_name", "department", "site", "grade", "base_monthly", "transport_allowance",
                                     "meal_per_day", "shift_allowance", "bank_name", "bank_account", "join_date_in_period", "exit_date_in_period",
                                     "loan_installment", "loan_outstanding"])
    write(con, "pf_previous", prev, ["employee_id", "gross_pay", "net_pay"])
    print(f"payflow: {len(master)} employees, {len(prev)} with an August payslip")


# =============================================================================== SalesPulse
REGIONS = {"Jabodetabek": ["Jakarta", "Bekasi", "Tangerang", "Depok"], "West Java": ["Bandung", "Cirebon"], "East Java": ["Surabaya", "Malang"],
           "Sumatra": ["Medan", "Palembang"]}
LINES = [("Preventive maintenance contracts", 8_000), ("HVAC installation", 22_000), ("Electrical upgrades", 15_000), ("Generator rental", 6_000),
         ("Spare parts", 1_800), ("Fire safety systems", 18_000)]
STAGES = [("Qualified", 0.1), ("Site survey", 0.25), ("Proposal sent", 0.45), ("Negotiation", 0.7), ("Verbal commit", 0.9)]


def build_sales(con) -> None:
    g = rng_for("salespulse")
    reps = []
    for i, (reg, _) in enumerate([(r, None) for r in REGIONS for _ in range(3)]):
        reps.append([f"REP-{i + 1:02d}", name(g), reg])
    write(con, "sp_reps", reps, ["rep_id", "rep_name", "region"])
    custs = []
    extra = ["Arta Graha Offices", "Bina Karya Plaza", "Cemerlang Mall", "Dharma Hospital", "Eka Cold Storage", "Fortuna Hotel", "Griya Apartments",
             "Indah Kiat Packaging", "Jaya Abadi Warehousing", "Kartika Data Hub", "Lestari Textile Mills", "Mulia Food Plant", "Nirwana Resort",
             "Omega Printing", "Permata Clinic Group", "Quantum Electronics", "Ratu Shopping Center", "Sentosa Pharma", "Tunas Auto Parts", "Unggul Steel"]
    names = CUSTOMERS + extra
    for i in range(140):
        reg = list(REGIONS)[int(g.choice(4, p=[0.45, 0.2, 0.2, 0.15]))]
        city = REGIONS[reg][int(g.integers(len(REGIONS[reg])))]
        base = names[i % len(names)]
        nm = base if i < len(names) else f"{base} {city}"
        seg = weighted(g, [("Key account", 0.15), ("Mid-market", 0.45), ("Small business", 0.4)])
        reps_in = [r for r in reps if r[2] == reg]
        custs.append([f"C-{i + 1:04d}", nm, seg, reg, city, reps_in[int(g.integers(len(reps_in)))][0],
                      (date(2023, 1, 1) + timedelta(days=int(g.integers(0, 1000)))).isoformat()])
    write(con, "sp_customers", custs, ["customer_id", "customer_name", "segment", "region", "city", "rep_id", "since"])
    orders, oseq = [], 0
    months = [date(2025, 10, 1) + timedelta(days=31 * k) for k in range(12)]
    months = [m.replace(day=1) for m in months]
    for c in custs:
        gc = rng_for("cust" + c[0])
        freq = {"Key account": 0.85, "Mid-market": 0.45, "Small business": 0.22}[c[2]]
        churn_after = int(gc.integers(5, 12)) if gc.random() < 0.12 else 99  # a few customers stop ordering
        new_from = int(gc.integers(3, 10)) if gc.random() < 0.1 else 0
        for k, m in enumerate(months):
            if k >= churn_after or k < new_from or gc.random() > freq:
                continue
            for _ in range(int(gc.integers(1, 4 if c[2] == "Key account" else 2))):
                line, ticket = LINES[int(gc.choice(len(LINES), p=[0.3, 0.12, 0.15, 0.13, 0.2, 0.1]))]
                amt = round(float(gc.lognormal(0, 0.45)) * ticket * {"Key account": 1.6, "Mid-market": 1.0, "Small business": 0.5}[c[2]], 2)
                oseq += 1
                d = m + timedelta(days=int(gc.integers(0, 27)))
                if d > AS_OF:
                    continue
                orders.append([f"SO-{oseq:06d}", c[0], c[5], line, d.isoformat(), amt])
    write(con, "sp_orders", orders, ["order_id", "customer_id", "rep_id", "product_line", "order_date", "amount"])
    actual = pd.DataFrame(orders, columns=["o", "c", "rep", "l", "d", "a"])
    actual["m"] = actual.d.str[:7]
    by = actual.groupby(["rep", "m"]).a.sum()
    targets = []
    for r in reps:
        level = float(by.loc[r[0]].mean()) if r[0] in by.index.get_level_values(0) else 50_000
        stretch = float(g.uniform(1.02, 1.18))
        for k in range(15):
            m = (date(2025, 10, 1) + timedelta(days=31 * k)).replace(day=1).strftime("%Y-%m")
            targets.append([r[0], m, round(level * stretch * (1.1 if m[5:] in ("11", "12") else 1.0), -2)])
    write(con, "sp_targets", targets, ["rep_id", "period", "target"])
    opps = []
    for i in range(320):
        c = custs[int(g.integers(len(custs)))]
        line, ticket = LINES[int(g.integers(len(LINES)))]
        created = AS_OF - timedelta(days=int(g.integers(5, 200)))
        amt = round(float(g.lognormal(0, 0.5)) * ticket * 2.2, -1)
        closed = g.random() < 0.45
        if closed:
            won = g.random() < 0.38
            stage = "Won" if won else "Lost"
            close = created + timedelta(days=int(g.integers(20, 120)))
            if close > AS_OF:
                close = AS_OF - timedelta(days=int(g.integers(0, 10)))
            reason = None if won else weighted(g, [("Price", 0.4), ("Chose competitor", 0.25), ("No budget", 0.2), ("Project postponed", 0.15)])
            last = close
        else:
            stage = STAGES[int(g.choice(5, p=[0.3, 0.25, 0.22, 0.15, 0.08]))][0]
            close = AS_OF + timedelta(days=int(g.integers(5, 110)))
            reason = None
            last = AS_OF - timedelta(days=int(g.choice([2, 5, 9, 14, 25, 40, 60], p=[0.2, 0.2, 0.2, 0.15, 0.12, 0.08, 0.05])))
        opps.append([f"OPP-{i + 1:04d}", c[0], c[5], line, stage, amt, created.isoformat(), close.isoformat(), last.isoformat(), reason])
    write(con, "sp_opportunities", opps, ["opportunity_id", "customer_id", "rep_id", "product_line", "stage", "amount", "created_date",
                                          "close_date", "last_activity", "loss_reason"])
    print(f"sales: {len(reps)} reps, {len(custs)} customers, {len(orders)} orders, {len(opps)} opportunities")


# =============================================================================== StockIQ
WAREHOUSES = [("WH-JKT", "Jakarta DC", 3), ("WH-SBY", "Surabaya DC", 5), ("WH-MDN", "Medan DC", 9)]


def build_stock(con) -> None:
    g = rng_for("stockiq")
    prods = pd.read_sql("SELECT sku, name, brand, category, price FROM ec_products ORDER BY sku LIMIT 150", con)
    weeks = [AS_OF - timedelta(days=7 * (25 - k)) for k in range(26)]
    demand, layers, counts = [], [], []
    for p in prods.itertuples():
        gp = rng_for("sku" + p.sku)
        cost = round(p.price * float(gp.uniform(0.62, 0.78)), 2)
        pop = float(gp.pareto(1.3) + 0.2) * 40  # a few SKUs sell a lot, most sell little
        erratic = gp.random() < 0.25
        for wh, _, _ in WAREHOUSES:
            share = {"WH-JKT": 0.55, "WH-SBY": 0.3, "WH-MDN": 0.15}[wh] * float(gp.uniform(0.6, 1.4))
            mean = pop * share
            if gp.random() < 0.06:
                mean = 0.0  # dead stock in this warehouse
            for k, w in enumerate(weeks):
                q = int(gp.poisson(mean * (gp.uniform(0.2, 2.2) if erratic else gp.uniform(0.8, 1.2))))
                demand.append([p.sku, wh, w.isoformat(), q])
            on_hand_weeks = float(gp.choice([0.5, 1.5, 3, 5, 8, 14, 26], p=[0.1, 0.18, 0.24, 0.22, 0.14, 0.08, 0.04]))
            qty = int(mean * on_hand_weeks) + (int(gp.integers(20, 200)) if mean == 0 else 0)
            n_layers = int(gp.integers(1, 4))
            for n in range(n_layers):
                age = int(gp.choice([10, 35, 70, 120, 200, 320], p=[0.36, 0.27, 0.2, 0.1, 0.045, 0.025])) if mean > 0 else int(gp.integers(150, 400))
                lq = qty // n_layers + (qty % n_layers if n == 0 else 0)
                if lq > 0:
                    layers.append([p.sku, wh, (AS_OF - timedelta(days=age)).isoformat(), lq, round(cost * float(gp.uniform(0.97, 1.03)), 2)])
            if gp.random() < 0.35:
                sys_q = qty
                diff = int(gp.choice([0, -1, 1, -2, -5, 3, -12], p=[0.78, 0.07, 0.04, 0.04, 0.03, 0.02, 0.02])) if sys_q else 0
                counts.append([f"CC-{len(counts) + 1:05d}", p.sku, wh, (AS_OF - timedelta(days=int(gp.integers(1, 60)))).isoformat(), sys_q, max(0, sys_q + diff), cost])
    write(con, "si_products", [[p.sku, p.name, p.brand, p.category, round(p.price * 0.7, 2)] for p in prods.itertuples()],
          ["sku", "name", "brand", "category", "std_cost"])
    write(con, "si_warehouses", [list(w) for w in WAREHOUSES], ["warehouse_id", "warehouse_name", "lead_days"])
    write(con, "si_weekly_demand", demand, ["sku", "warehouse_id", "week_start", "quantity"])
    write(con, "si_layers", layers, ["sku", "warehouse_id", "received_date", "quantity", "unit_cost"])
    write(con, "si_counts", counts, ["count_id", "sku", "warehouse_id", "count_date", "system_qty", "counted_qty", "unit_cost"])
    pos = []
    for k in range(40):
        p = prods.iloc[int(g.integers(len(prods)))]
        wh = WAREHOUSES[int(g.integers(3))]
        pos.append([f"PO-ST-{k + 1:04d}", p.sku, wh[0], int(g.integers(24, 480)), (AS_OF + timedelta(days=int(g.integers(1, wh[2] + 4)))).isoformat()])
    write(con, "si_open_pos", pos, ["po_id", "sku", "warehouse_id", "quantity", "expected_date"])
    print(f"stockiq: {len(prods)} SKUs x {len(WAREHOUSES)} warehouses, {len(demand)} weekly demand rows, {len(layers)} cost layers, {len(counts)} counts")


# =============================================================================== DocuFlow
DOC_TYPES = [("NIB", "Business identification number (NIB)", True, None), ("NPWP", "Tax ID card (NPWP)", True, None),
             ("DEED", "Deed of establishment", True, None), ("BANK", "Bank reference letter", True, 365),
             ("COC", "Signed supplier code of conduct", True, 730), ("ISO", "ISO 9001 certificate", False, 1095),
             ("K3", "Occupational safety licence (K3)", False, 730)]


def build_docs(con) -> None:
    g = rng_for("docuflow")
    vendors, docs, inbox, packs = [], [], [], []
    for i, s in enumerate(SUPPLIERS + ["Anugerah Listrik Utama", "Bersama Teknik Solusi", "Cakra Gas Supply", "Dirgantara Kontraktor",
                                       "Elok Cleaning Services", "Fajar IT Konsultan", "Gemilang Transport", "Harapan Packaging", "Intan Laboratorium",
                                       "Jaya Mekanikal", "Kurnia Office Furniture", "Lancar Courier"]):
        rules = [("Electrical contractor", ("Listrik", "Elektrik", "Teknik", "Mekanikal", "Kontraktor")), ("Spare parts", ("Sparepart", "Fasteners", "Pelumas")),
                 ("Logistics", ("Logistik", "Transport", "Courier", "Ekspres")), ("IT services", ("IT ", "Data", "Konsultan")), ("Catering", ("Catering",)),
                 ("Safety equipment", ("Safety", "Kalibrasi", "Laboratorium")), ("Scaffolding & rental", ("Scaffolding", "Rental"))]
        cat = next((c for c, keys in rules if any(k in s + " " for k in keys)), "General supplies")
        needs_iso = cat in ("Electrical contractor", "Spare parts", "Safety equipment")
        needs_k3 = cat in ("Electrical contractor", "Scaffolding & rental")
        vid = f"V-{i + 1:03d}"
        status = weighted(g, [("Active", 0.6), ("Onboarding", 0.3), ("Renewal due", 0.1)])
        vendors.append([vid, f"PT {s}", cat, status, needs_iso, needs_k3])
        for code, label, required, validity in DOC_TYPES:
            if (code == "ISO" and not needs_iso) or (code == "K3" and not needs_k3):
                continue
            have = g.random() < (0.95 if status == "Active" else 0.6)
            if not have:
                continue
            received = AS_OF - timedelta(days=int(g.integers(10, min(900, (validity or 920) - 20))))
            expiry = None
            if validity:
                expiry = received + timedelta(days=validity)
                if g.random() < 0.12:
                    expiry = AS_OF + timedelta(days=int(g.integers(-30, 75)))
            st = "Verified" if g.random() < 0.9 else "Rejected"
            docs.append([f"DOC-{len(docs) + 1:05d}", vid, code, f"{code}_{s.replace(' ', '_')}.pdf", received.isoformat(), expiry.isoformat() if expiry else None, st,
                         "Illegible scan" if st == "Rejected" else None])
        if status != "Active":
            sub = datetime.combine(AS_OF - timedelta(days=int(g.integers(0, 6))), time(int(g.integers(8, 17)), int(g.integers(0, 59))))
            packs.append([f"PK-{len(packs) + 1:03d}", vid, "Vendor onboarding" if status == "Onboarding" else "Annual re-verification",
                          sub.isoformat(timespec="minutes"), weighted(g, [("Waiting for review", 0.5), ("Waiting for approval", 0.35), ("Returned to vendor", 0.15)])])
    # incoming batch: filenames as they arrive by email, deliberately inconsistent
    patterns = {"NIB": ["NIB_{v}", "nib-oss-{v}", "{v} - Nomor Induk Berusaha", "OSS_RBA_{v}"], "NPWP": ["NPWP_{v}", "npwp {v}", "{v}_tax_id", "Kartu NPWP {v}"],
                "DEED": ["Akta_Pendirian_{v}", "{v} deed of establishment", "akta {v} 2019", "AKTA_PERUBAHAN_{v}"],
                "BANK": ["Surat_Referensi_Bank_{v}", "{v} bank reference", "rekening koran {v}", "Bank letter {v}"],
                "COC": ["Code_of_Conduct_{v}_signed", "pakta integritas {v}", "{v} COC ttd", "Supplier CoC {v}"],
                "ISO": ["ISO9001_{v}", "{v} ISO certificate 2025", "Sertifikat ISO {v}"], "K3": ["SIO_K3_{v}", "{v} izin K3", "Lisensi K3 {v}"]}
    for k in range(48):
        v = vendors[int(g.integers(len(vendors)))]
        if g.random() < 0.08:
            code, fn = None, weighted(g, [("scan0012", 0.3), ("IMG_20260921_101544", 0.4), ("Document (3)", 0.3)])
        else:
            code = DOC_TYPES[int(g.integers(len(DOC_TYPES)))][0]
            short = v[1].replace("PT ", "").split()[0] if g.random() < 0.5 else v[1].replace("PT ", "")
            fn = patterns[code][int(g.integers(len(patterns[code])))].format(v=short)
        received = datetime.combine(AS_OF - timedelta(days=int(g.integers(0, 4))), time(int(g.integers(7, 18)), int(g.integers(0, 59))))
        inbox.append([f"IN-{k + 1:03d}", fn + (".pdf" if g.random() < 0.85 else ".jpg"), received.isoformat(timespec="minutes"),
                      weighted(g, [("procurement@ inbox", 0.6), ("Vendor portal upload", 0.4)]), code, v[0] if code else None])
    write(con, "df_vendors", vendors, ["vendor_id", "vendor_name", "category", "status", "needs_iso", "needs_k3"])
    write(con, "df_documents", docs, ["document_id", "vendor_id", "doc_type", "filename", "received_date", "expiry_date", "status", "reject_reason"])
    write(con, "df_inbox", inbox, ["intake_id", "filename", "received_at", "channel", "true_type", "true_vendor"])
    write(con, "df_packs", packs, ["pack_id", "vendor_id", "pack_type", "submitted_at", "status"])
    write(con, "df_doc_types", [list(d) for d in DOC_TYPES], ["code", "label", "required", "validity_days"])
    print(f"docuflow: {len(vendors)} vendors, {len(docs)} documents, {len(inbox)} incoming files, {len(packs)} packs in review")


# =============================================================================== ServiceTrack
SKILLS = ["HVAC", "Electrical", "Generator", "Plumbing", "Fire safety"]
AREAS = ["South Jakarta", "North Jakarta", "West Jakarta", "East Jakarta", "Bekasi", "Tangerang"]


def build_service(con) -> None:
    g = rng_for("servicetrack")
    techs = []
    for i in range(18):
        skills = sorted({SKILLS[i % 5], SKILLS[int(g.integers(5))]})
        techs.append([f"TEC-{i + 1:02d}", name(g), ",".join(skills), AREAS[i % len(AREAS)]])
    write(con, "st_technicians", techs, ["technician_id", "technician_name", "skills", "home_area"])
    sites = []
    for i, c in enumerate(CUSTOMERS[:12]):
        tier = ["Gold", "Silver", "Standard"][i % 3]
        for k in range(int(g.integers(1, 4))):
            sites.append([f"S-{len(sites) + 1:03d}", c, f"{c} — {['Head office', 'Plant', 'Warehouse', 'Branch'][k]}", AREAS[int(g.integers(len(AREAS)))], tier])
    write(con, "st_sites", sites, ["site_id", "customer_name", "site_name", "area", "tier"])
    tickets, events = [], []
    start = datetime(2026, 9, 1, 0, 0)
    end = datetime.combine(AS_OF, time(15, 0))  # "now" in the demo: 30 Sep 2026 15:00
    t, seq = start, 0
    while t < end:
        t += timedelta(minutes=float(g.exponential(50)))
        if t >= end:
            break
        hour_ok = 7 <= t.hour <= 19 or g.random() < 0.15
        if not hour_ok:
            continue
        seq += 1
        site = sites[int(g.integers(len(sites)))]
        prio = weighted(g, [("P1", 0.07), ("P2", 0.23), ("P3", 0.45), ("P4", 0.25)])
        skill = SKILLS[int(g.choice(5, p=[0.35, 0.25, 0.12, 0.18, 0.1]))]
        tid = f"TKT-{seq:05d}"
        cands = [x for x in techs if skill in x[2]]
        tech = cands[int(g.integers(len(cands)))][0]
        speed = {"P1": 0.3, "P2": 0.9, "P3": 1.6, "P4": 2.4}[prio]
        resp = t + timedelta(hours=float(g.gamma(1.6, 0.9)) * speed)
        pause = g.random() < 0.18
        pause_start = resp + timedelta(hours=float(g.uniform(1, 6))) if pause else None
        pause_end = pause_start + timedelta(hours=float(g.uniform(4, 40))) if pause else None
        resolve = (pause_end or resp) + timedelta(hours=float(g.gamma(2.0, 4.0)) * speed)
        if g.random() < 0.07:
            resolve += timedelta(hours=float(g.uniform(10, 50)))  # the occasional difficult job
        title = {"HVAC": ["AC not cooling", "Chiller alarm", "Water leak from AHU"], "Electrical": ["Partial power loss", "Breaker tripping", "Lighting failure"],
                 "Generator": ["Genset failed to start", "Generator service due", "ATS fault"], "Plumbing": ["Pump failure", "Pipe leak", "Clogged drain"],
                 "Fire safety": ["Fire panel fault", "Sprinkler inspection", "Smoke detector alarm"]}[skill][int(g.integers(3))]
        unassigned = False
        status = "Resolved"
        if resolve > end:
            if pause_start and pause_start <= end < pause_end:
                status = "Waiting for customer"
            elif resp > end:
                status = "New"
                unassigned = g.random() < 0.7
            else:
                status = "In progress"
        tickets.append([tid, site[0], prio, skill, title, t.isoformat(timespec="minutes"), None if unassigned else tech, status])
        events.append([tid, "created", t.isoformat(timespec="minutes")])
        if resp <= end:
            events.append([tid, "responded", resp.isoformat(timespec="minutes")])
        if pause and pause_start <= end:
            events.append([tid, "pause_start", pause_start.isoformat(timespec="minutes")])
            if pause_end <= end:
                events.append([tid, "pause_end", pause_end.isoformat(timespec="minutes")])
        if status == "Resolved":
            events.append([tid, "resolved", resolve.isoformat(timespec="minutes")])
    for k in range(7):  # the dispatcher's queue right now: new calls not yet assigned
        seq += 1
        site = sites[int(g.integers(len(sites)))]
        skill = SKILLS[int(g.integers(5))]
        at = end - timedelta(minutes=int(g.integers(5, 200)))
        tid = f"TKT-{seq:05d}"
        tickets.append([tid, site[0], weighted(g, [("P1", 0.15), ("P2", 0.35), ("P3", 0.35), ("P4", 0.15)]), skill,
                        {"HVAC": "AC not cooling", "Electrical": "Breaker tripping", "Generator": "Genset failed to start", "Plumbing": "Pump failure",
                         "Fire safety": "Fire panel fault"}[skill], at.isoformat(timespec="minutes"), None, "New"])
        events.append([tid, "created", at.isoformat(timespec="minutes")])
    for k, (days_ago, prio, skill) in enumerate([(4, "P2", "Electrical"), (2, "P3", "HVAC"), (1, "P1", "Generator")]):  # jobs stuck waiting for parts
        seq += 1
        site = sites[(k * 7) % len(sites)]
        at = datetime.combine(AS_OF - timedelta(days=days_ago), time(9 + k, 20))
        tid = f"TKT-{seq:05d}"
        tech = [x for x in techs if skill in x[2]][0][0]
        tickets.append([tid, site[0], prio, skill, {"Electrical": "Panel replacement — waiting for parts", "HVAC": "Compressor failure", "Generator": "Genset overheating"}[skill],
                        at.isoformat(timespec="minutes"), tech, "In progress"])
        events.append([tid, "created", at.isoformat(timespec="minutes")])
        events.append([tid, "responded", (at + timedelta(minutes=40)).isoformat(timespec="minutes")])
    write(con, "st_tickets", tickets, ["ticket_id", "site_id", "priority", "skill", "title", "created_at", "technician_id", "status"])
    write(con, "st_events", events, ["ticket_id", "event", "at"])
    print(f"servicetrack: {len(techs)} technicians, {len(sites)} sites, {len(tickets)} tickets ({sum(1 for x in tickets if x[7] != 'Resolved')} open)")


def main() -> None:
    con = sqlite3.connect(OUT_DB)
    try:
        build_payflow(con)
        build_sales(con)
        build_stock(con)
        build_docs(con)
        build_service(con)
        con.execute("VACUUM")
        con.commit()
    finally:
        con.close()


if __name__ == "__main__":
    main()
