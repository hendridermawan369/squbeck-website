"""Write frontend/static/samples/bank-statement-export.csv from open invoices in the demo store (synthetic).

The file imitates an Indonesian internet-banking export: title rows, Indonesian headers, dd/mm/yyyy dates,
comma thousands, and a few deliberate problems (a debit line, a duplicate transaction, a bad date).
"""
import csv
import random
import sqlite3
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
con = sqlite3.connect(ROOT / "demo_data" / "demo.sqlite")
con.row_factory = sqlite3.Row
rng = random.Random(20261210)
open_inv = [dict(r) for r in con.execute(
    "SELECT ar_invoice_id, customer_name, invoice_date, invoice_amount, labour_amount FROM eng_work_orders "
    "WHERE ar_invoice_id IS NOT NULL AND stage IN ('Invoiced', 'Receipt unidentified') ORDER BY invoice_date DESC LIMIT 60")]
picks = rng.sample(open_inv, 9)
rows = []
kinds = ["exact", "exact", "exact", "withholding", "withholding", "bank_charge", "bank_charge", "partial", "unknown"]
for i, (inv, kind) in enumerate(zip(picks, kinds), start=1):
    d = date.fromisoformat(inv["invoice_date"]) + timedelta(days=rng.randint(12, 40))
    inv_d = date.fromisoformat(inv["invoice_date"])
    d = max(inv_d + timedelta(days=1), min(d, date(2026, 9, 30) - timedelta(days=rng.randint(0, 12))))
    amt = inv["invoice_amount"]
    if kind == "withholding":
        amt = round(amt - inv["labour_amount"] * 0.02, 2)
    elif kind == "bank_charge":
        amt = round(amt - rng.choice([7.5, 12.0, 15.0]), 2)
    elif kind == "partial":
        amt = round(amt * 0.5, 2)
    payer = inv["customer_name"] if kind != "unknown" else "PT Sumber Rejeki Abadi"
    rows.append([d.strftime("%d/%m/%Y"), f"TRX-2609-{i:04d}", f"TRF DARI {payer.upper()}", payer, f"{amt:,.2f}", "", "CR"])
rows.append(["28/09/2026", "TRX-2609-0098", "BIAYA ADMIN BULANAN", "Bank", "", "5.00", "DB"])           # debit: no credit amount
rows.append([rows[0][0], rows[0][1], rows[0][2], rows[0][3], rows[0][4], "", "CR"])                       # duplicate transaction
rows.append(["31/09/2026", "TRX-2609-0099", "TRF DARI DEMO CUSTOMER 001", "Demo Customer 001", "1,250.00", "", "CR"])  # impossible date
out = ROOT / "frontend" / "static" / "samples" / "bank-statement-export.csv"
with out.open("w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["Mutasi Rekening - Giro USD 123-456-7890"])
    w.writerow(["Periode: 01/09/2026 - 30/09/2026"])
    w.writerow([])
    w.writerow(["Tanggal", "No Transaksi", "Keterangan", "Nama Pengirim", "Kredit", "Debit", "CR/DB"])
    w.writerows(rows)
print(out, len(rows))
