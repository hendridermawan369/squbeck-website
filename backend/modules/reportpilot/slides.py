"""Render a frozen ReportPilot snapshot to a PowerPoint deck (python-pptx), with native, editable charts.

Monthly reports: cover, KPIs, six-month trend, breakdown, detail, summary and definitions.
Audit reports: cover, KPIs, findings by year, findings by region, finding codes, sample of the register.
"""
from __future__ import annotations

import io
from datetime import datetime

from .compute import fmt

INK, FOREST, LIME, GREY, PAPER, WARN = "0F1E17", "2F6B45", "C6F165", "4B5A52", "F4F3EE", "B45309"
FONT = "Calibri"  # renders everywhere PowerPoint, Keynote and LibreOffice run; the deck stays editable


def _rgb(h):
    from pptx.dml.color import RGBColor
    return RGBColor.from_string(h)


def _label(period: str) -> str:
    return datetime.strptime(period, "%Y-%m").strftime("%B %Y")


def to_pptx(run) -> bytes:
    from pptx import Presentation
    from pptx.chart.data import CategoryChartData
    from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION
    from pptx.enum.shapes import MSO_SHAPE
    from pptx.enum.text import PP_ALIGN
    from pptx.util import Inches, Pt

    s = run.snapshot
    audit = s.get("format") == "audit"
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    blank = prs.slide_layouts[6]
    W = prs.slide_width
    draft = run.status != "Approved"
    status_line = (f"Approved by {run.reviewer} on {run.approved_at:%d %b %Y}" if not draft else "DRAFT — awaiting approval by the report owner")

    def text(slide, x, y, w, h, value, size=14, bold=False, color=INK, align=None):
        tb = slide.shapes.add_textbox(x, y, w, h)
        tf = tb.text_frame
        tf.word_wrap = True
        p = tf.paragraphs[0]
        p.text = str(value)
        f = p.font
        f.size, f.bold, f.name = Pt(size), bold, FONT
        f.color.rgb = _rgb(color)
        if align:
            p.alignment = align
        return tb

    def frame(title, kicker=None):
        sl = prs.slides.add_slide(blank)
        bar = sl.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, W, Inches(0.12))
        bar.fill.solid(); bar.fill.fore_color.rgb = _rgb(FOREST); bar.line.fill.background()
        if kicker:
            text(sl, Inches(0.6), Inches(0.35), Inches(9), Inches(0.4), kicker.upper(), 11, True, FOREST)
        text(sl, Inches(0.6), Inches(0.65), Inches(11.5), Inches(0.8), title, 28, True)
        foot = f"SQUBECK Monthly Reporting · {s['title']} · {_label(s['period'])} · v{run.version} · {'DRAFT' if draft else 'Approved'} · synthetic demo data"
        text(sl, Inches(0.6), Inches(7.0), Inches(12), Inches(0.3), foot, 9, False, GREY)
        if draft:
            wm = text(sl, Inches(9.6), Inches(0.35), Inches(3.1), Inches(0.4), "DRAFT", 12, True, WARN, PP_ALIGN.RIGHT)
            wm.name = "Draft marker"
        return sl

    def table(sl, columns, rows, x, y, w, row_h=0.34, max_rows=14, num_from=None):
        rows = rows[:max_rows]
        shape = sl.shapes.add_table(len(rows) + 1, len(columns), x, y, w, Inches(row_h * (len(rows) + 1)))
        t = shape.table
        for c, name in enumerate(columns):
            cell = t.cell(0, c)
            cell.text = str(name)
            cell.fill.solid(); cell.fill.fore_color.rgb = _rgb(FOREST)
            para = cell.text_frame.paragraphs[0]
            para.font.size, para.font.bold, para.font.name = Pt(11), True, FONT
            para.font.color.rgb = _rgb("FFFFFF")
        for r, row in enumerate(rows, start=1):
            for c, v in enumerate(row):
                cell = t.cell(r, c)
                head = str(columns[c])
                if not isinstance(v, (int, float)) or head == "Year":
                    cell.text = str(v)
                elif "USD" in head or "Amount" in head:
                    cell.text = f"{v:,.2f}"
                else:
                    cell.text = f"{v:,.0f}" if float(v).is_integer() else f"{v:,.1f}"
                cell.fill.solid(); cell.fill.fore_color.rgb = _rgb("FFFFFF" if r % 2 else PAPER)
                para = cell.text_frame.paragraphs[0]
                para.font.size, para.font.name = Pt(10.5), FONT
                para.font.color.rgb = _rgb(INK)
                if num_from is not None and c >= num_from:
                    para.alignment = PP_ALIGN.RIGHT
        return t

    def bar_chart(sl, categories, series, x, y, w, h, kind=XL_CHART_TYPE.COLUMN_CLUSTERED, colors=(FOREST, LIME, GREY), legend=True, number_format="#,##0"):
        cd = CategoryChartData()
        cd.categories = categories
        for name, values in series:
            cd.add_series(name, [float(v or 0) for v in values])
        ch = sl.shapes.add_chart(kind, x, y, w, h, cd).chart
        ch.has_title = False
        ch.has_legend = legend and len(series) > 1
        if ch.has_legend:
            ch.legend.position, ch.legend.include_in_layout = XL_LEGEND_POSITION.BOTTOM, False
            ch.legend.font.size, ch.legend.font.name = Pt(11), FONT
        ch.font.size, ch.font.name = Pt(11), FONT
        for i, ser in enumerate(ch.series):
            ser.format.fill.solid(); ser.format.fill.fore_color.rgb = _rgb(colors[i % len(colors)])
        ch.value_axis.tick_labels.number_format, ch.value_axis.tick_labels.number_format_is_linked = number_format, False
        ch.value_axis.major_gridlines.format.line.color.rgb = _rgb("E4E2DA")
        return ch

    # cover
    sl = prs.slides.add_slide(blank)
    bg = sl.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, W, prs.slide_height)
    bg.fill.solid(); bg.fill.fore_color.rgb = _rgb(FOREST); bg.line.fill.background()
    acc = sl.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.8), Inches(2.3), Inches(1.2), Inches(0.12))
    acc.fill.solid(); acc.fill.fore_color.rgb = _rgb(LIME); acc.line.fill.background()
    text(sl, Inches(0.8), Inches(2.6), Inches(11.5), Inches(1.6), s["title"], 40, True, "FFFFFF")
    text(sl, Inches(0.8), Inches(4.1), Inches(11), Inches(0.6), f"{_label(s['period'])} · data to {s['as_of']} · version {run.version}", 18, False, "E9F5D3")
    text(sl, Inches(0.8), Inches(4.7), Inches(11), Inches(0.6), status_line, 16, True, LIME if not draft else "FFD9A8")
    text(sl, Inches(0.8), Inches(6.6), Inches(11), Inches(0.4), "Prepared with SQUBECK Monthly Reporting from a frozen snapshot. Synthetic demo data.", 11, False, "CFE3D6")

    # KPIs
    sl = frame("Key figures", _label(s["period"]))
    kpis = s["kpis"][:4]
    cw = (W - Inches(1.2) - Inches(0.3) * (len(kpis) - 1)) // max(1, len(kpis))
    for i, k in enumerate(kpis):
        x = Inches(0.6) + i * (cw + Inches(0.3))
        card = sl.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, x, Inches(1.8), cw, Inches(2.2))
        card.adjustments[0] = 0.08
        card.fill.solid(); card.fill.fore_color.rgb = _rgb("F1F9E3" if i == 0 else PAPER); card.line.color.rgb = _rgb("DCEFB5" if i == 0 else "E4E2DA")
        text(sl, x + Inches(0.25), Inches(2.0), cw - Inches(0.5), Inches(0.5), k["label"], 13, True, GREY)
        text(sl, x + Inches(0.25), Inches(2.55), cw - Inches(0.5), Inches(0.8), fmt(k["value"], k["unit"]), 24, True, INK)
        sub = k.get("note") if k.get("previous") is None else (f"{k['change_pct']:+.1f}% vs {fmt(k['previous'], k['unit'])}" if k.get("change_pct") is not None else f"previous {fmt(k['previous'], k['unit'])}")
        text(sl, x + Inches(0.25), Inches(3.35), cw - Inches(0.5), Inches(0.5), sub or "", 12, False, GREY)
    narrative = (run.narrative or "").strip()
    text(sl, Inches(0.6), Inches(4.4), Inches(12.1), Inches(2.4), narrative[:900], 14, False, INK)

    if audit:
        sl = frame("Findings by year", "Five-year register")
        years = s["by_year"]
        bar_chart(sl, [str(y["year"]) for y in years], [("Findings", [y["findings"] for y in years])], Inches(0.6), Inches(1.6), Inches(6.2), Inches(5.0))
        table(sl, ["Year", "Employees", "Entitled", "Used", "Closing", "Findings"],
              [[str(y["year"]), y["employees"], y["entitlement"], y["used"], y["closing"], y["findings"]] for y in years],
              Inches(7.1), Inches(1.7), Inches(5.6), num_from=1)
        sl = frame("Findings by region and position", "Where the findings sit")
        reg = s["breakdown"]["rows"]
        bar_chart(sl, [r["label"] for r in reg], [("Findings", [r["value"] for r in reg])], Inches(0.6), Inches(1.6), Inches(6.2), Inches(5.0), kind=XL_CHART_TYPE.BAR_CLUSTERED)
        table(sl, ["Position (jabatan)", "Findings"], [[r["label"], r["value"]] for r in s.get("by_job", [])[:10]], Inches(7.1), Inches(1.7), Inches(5.6), num_from=1)
        sl = frame("Finding codes", "Rules applied")
        legend = s["findings_legend"]
        table(sl, ["Code", "Rule"], [[c, (v["label"] if isinstance(v, dict) else v)] for c, v in legend.items()], Inches(0.6), Inches(1.7), Inches(12.1), row_h=0.5)
        text(sl, Inches(0.6), Inches(4.6), Inches(12), Inches(1.5), s.get("scope", ""), 13, False, GREY)
        sl = frame(f"Audit register — first 12 of {len(s['detail']['rows']):,} findings", "Full register in the Excel workbook")
        cols = s["detail"]["columns"]
        keep = [cols.index(c) for c in ("Employee ID", "Name", "Region", "Position (jabatan)", "Year", "Closing", "Code") if c in cols]
        table(sl, [cols[i] for i in keep], [[r[i] for i in keep] for r in s["detail"]["rows"]], Inches(0.6), Inches(1.6), Inches(12.1), max_rows=12, num_from=4)
    else:
        sl = frame("Six-month trend", "Trend")
        tr = s["trend"]
        keys = [k for k in tr[0] if k != "period"]
        money = s.get("currency") == "USD"
        main = [k for k in keys if k not in ("median_days",)]
        bar_chart(sl, [_label(t["period"])[:3] + " " + t["period"][2:4] for t in tr],
                  [(k.replace("_", " ").capitalize(), [t[k] for t in tr]) for k in main], Inches(0.6), Inches(1.6), Inches(12.1), Inches(5.1),
                  number_format='"$"#,##0' if money else "#,##0")
        sl = frame(s["breakdown"]["label"], "Breakdown")
        rows = s["breakdown"]["rows"]
        bar_chart(sl, [r["label"] for r in rows], [(s["breakdown"]["label"], [r["value"] for r in rows])], Inches(0.6), Inches(1.6), Inches(7.0), Inches(5.1),
                  kind=XL_CHART_TYPE.BAR_CLUSTERED, number_format='"$"#,##0' if money else "#,##0")
        table(sl, ["Item", "Value"], [[r["label"], r["value"]] for r in rows], Inches(7.9), Inches(1.7), Inches(4.8), num_from=1)
        sl = frame(s["detail"]["label"], "Detail")
        cols = s["detail"]["columns"]
        num_from = next((i for i, v in enumerate(s["detail"]["rows"][0]) if isinstance(v, (int, float))), None) if s["detail"]["rows"] else None
        table(sl, cols, s["detail"]["rows"], Inches(0.6), Inches(1.6), Inches(12.1), max_rows=12, num_from=num_from)

    sl = frame("Definitions and approval", "How to read this report")
    table(sl, ["Term", "Definition"], [list(d) for d in s.get("definitions", [])][:9], Inches(0.6), Inches(1.6), Inches(12.1), row_h=0.42, max_rows=9)
    text(sl, Inches(0.6), Inches(6.3), Inches(12), Inches(0.5), status_line, 14, True, WARN if draft else FOREST)

    prs.core_properties.title = f"{s['title']} — {_label(s['period'])}"
    prs.core_properties.author = "SQUBECK Monthly Reporting"
    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()
