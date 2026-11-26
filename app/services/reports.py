"""PDF and CSV report generation."""
from __future__ import annotations

import csv
import io
from datetime import date

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.models import VARIANT_LABELS

INK = colors.HexColor("#0E1116")
MUTED = colors.HexColor("#5B6472")
PRIMARY = colors.HexColor("#2F5BEA")
LINE = colors.HexColor("#E3E6EC")


def _table(data, widths, header=True):
    t = Table(data, colWidths=widths, hAlign="LEFT")
    style = [
        ("FONT", (0, 0), (-1, -1), "Helvetica", 9),
        ("TEXTCOLOR", (0, 0), (-1, -1), INK),
        ("LINEBELOW", (0, 0), (-1, -1), 0.4, LINE),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]
    if header:
        style += [
            ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 9),
            ("TEXTCOLOR", (0, 0), (-1, 0), MUTED),
            ("LINEBELOW", (0, 0), (-1, 0), 0.8, INK),
        ]
    t.setStyle(TableStyle(style))
    return t


def household_pdf(household, readings, predictions, actuals, appliances, alerts) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
                            topMargin=18 * mm, bottomMargin=18 * mm,
                            title=f"Energy report - {household.name}")
    ss = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=ss["Title"], alignment=0, fontSize=20, textColor=INK, spaceAfter=2)
    h2 = ParagraphStyle("h2", parent=ss["Heading2"], fontSize=12, textColor=PRIMARY, spaceBefore=14, spaceAfter=6)
    body = ParagraphStyle("b", parent=ss["BodyText"], fontSize=9, textColor=INK, leading=13)
    muted = ParagraphStyle("m", parent=body, textColor=MUTED)

    el = [
        Paragraph("Smart Electricity Usage Analysis", muted),
        Paragraph(f"Household energy report — {household.name}", h1),
        Paragraph(
            f"State: {household.state} · Threshold: {household.threshold_units:g} units · "
            f"Tariff: {household.tariff_plan.name if household.tariff_plan else 'Default plan'} · "
            f"Generated {date.today():%d %b %Y}", muted),
    ]

    latest = predictions[0] if predictions else None
    if latest:
        el += [Paragraph("Latest forecast", h2), _table([
            ["Target month", "Predicted units", "Estimated bill (INR)", "Status", "Model"],
            [latest.target_period.strftime("%b %Y"), f"{latest.predicted_units:.1f}",
             f"{latest.estimated_bill:,.2f}" if latest.estimated_bill is not None else "—",
             latest.alert_level.title(), VARIANT_LABELS.get(latest.variant, latest.variant)],
        ], [32 * mm, 30 * mm, 36 * mm, 28 * mm, 48 * mm])]
        lines = latest.bill_breakdown.get("lines") if latest.bill_breakdown else None
        if lines:
            rows = [["Slab", "Units", "Rate", "Amount"]] + [
                [ln["range"], f"{ln['units']:.1f}", f"{ln['rate']:.2f}", f"{ln['amount']:,.2f}"] for ln in lines
            ]
            bb = latest.bill_breakdown
            rows += [["Customer charge", "", "", f"{bb['customer_charge']:,.2f}"],
                     ["Electricity duty", "", "", f"{bb['duty']:,.2f}"],
                     ["Total", "", "", f"{bb['total']:,.2f}"]]
            el += [Spacer(1, 6), Paragraph(f"Bill breakdown — band: {bb['band']}", body),
                   _table(rows, [50 * mm, 30 * mm, 30 * mm, 40 * mm])]
        if latest.insights:
            el.append(Paragraph("Insights", h2))
            for ins in latest.insights:
                el.append(Paragraph(f"<b>{ins['title']}.</b> {ins['text']}", body))

    el.append(Paragraph("Consumption history (last 24 months)", h2))
    if readings:
        rows = [["Month", "Units", "Source"]] + [[r.period.strftime("%b %Y"), f"{r.units:.1f}", r.source] for r in readings[-24:]]
        el.append(_table(rows, [50 * mm, 40 * mm, 40 * mm]))
    else:
        el.append(Paragraph("No readings recorded.", muted))

    if predictions:
        el.append(Paragraph("Forecast vs actual", h2))
        rows = [["Month", "Predicted", "Actual", "Error", "Status"]]
        for p in predictions[:24]:
            a = actuals.get(p.target_period)
            rows.append([p.target_period.strftime("%b %Y"), f"{p.predicted_units:.1f}",
                         f"{a:.1f}" if a is not None else "—",
                         f"{p.predicted_units - a:+.1f}" if a is not None else "—", p.alert_level.title()])
        el.append(_table(rows, [36 * mm, 30 * mm, 30 * mm, 30 * mm, 30 * mm]))

    if appliances:
        el.append(Paragraph("Appliance consumption estimate", h2))
        total = sum(a.monthly_kwh for a in appliances) or 1
        rows = [["Appliance", "Watts × qty", "Hours/day", "kWh/month", "Share"]] + [
            [a.name, f"{a.watts:g} × {a.quantity}", f"{a.hours_per_day:g}", f"{a.monthly_kwh:.1f}",
             f"{a.monthly_kwh / total * 100:.0f}%"]
            for a in sorted(appliances, key=lambda a: a.monthly_kwh, reverse=True)
        ]
        el.append(_table(rows, [50 * mm, 30 * mm, 25 * mm, 30 * mm, 25 * mm]))

    if alerts:
        el.append(Paragraph("Recent alerts", h2))
        for al in alerts[:8]:
            el.append(Paragraph(f"<b>{al.created_at:%d %b %Y}</b> — {al.title}", body))

    el += [Spacer(1, 14), Paragraph(
        "Forecasts are produced by the MCEEMDAN-SE-LSTM model trained on the uploaded historical data. "
        "Bill estimates use the tariff configured by the administrator and may differ from the final bill.", muted)]
    doc.build(el)
    return buf.getvalue()


def to_csv(header: list[str], rows: list[list]) -> str:
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(header)
    writer.writerows(rows)
    return out.getvalue()
