"""Booking confirmation PDF (attached to the visitor's email and downloadable from My bookings)."""
from __future__ import annotations

import io
from datetime import datetime, timezone
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

GREEN = colors.HexColor("#0f5c4d")
SAND = colors.HexColor("#fbf6ea")
STATUS_TEXT = {
    "pending": "Requested: waiting for the restaurant to accept. You will get another email when it responds.",
    "confirmed": "Confirmed by the restaurant. Please arrive on time and show this reference.",
    "rejected": "Declined by the restaurant. Please choose another time or venue.",
    "cancelled": "Cancelled.",
}


def booking_pdf(b: dict) -> bytes:
    """`b` is the dict from booking_service.details(): booking fields plus venue and guest information."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=18 * mm, bottomMargin=18 * mm,
                            title=f"KonkanBite booking {b['reference']}", author="KonkanBite")
    ss = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=ss["Title"], textColor=GREEN, fontSize=22, alignment=0, spaceAfter=2)
    sub = ParagraphStyle("sub", parent=ss["Normal"], textColor=colors.HexColor("#555555"), fontSize=10)
    body = ParagraphStyle("body", parent=ss["Normal"], fontSize=11, leading=15)
    small = ParagraphStyle("small", parent=ss["Normal"], fontSize=9, leading=12, textColor=colors.HexColor("#666666"))
    label = ParagraphStyle("label", parent=ss["Normal"], fontSize=9, textColor=colors.HexColor("#777777"))

    def P(text, style=body):
        return Paragraph(escape(str(text)).replace("\n", "<br/>"), style)

    status = b.get("status", "pending")
    story = [P("KonkanBite", h1), P("Booking confirmation", sub), Spacer(1, 8 * mm)]

    white = ParagraphStyle("white", parent=body, textColor=colors.white)
    banner = Table([[Paragraph(f"Reference: <b>{escape(b['reference'])}</b>", white),
                     Paragraph(f"<b>{escape(status.upper())}</b>", ParagraphStyle("st", parent=white, alignment=2))]],
                   colWidths=[110 * mm, 60 * mm])
    banner.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), GREEN), ("TOPPADDING", (0, 0), (-1, -1), 8),
                                ("BOTTOMPADDING", (0, 0), (-1, -1), 8), ("LEFTPADDING", (0, 0), (-1, -1), 10),
                                ("RIGHTPADDING", (0, 0), (-1, -1), 10)]))
    story += [banner, Spacer(1, 6 * mm), P(STATUS_TEXT.get(status, status), small), Spacer(1, 6 * mm)]

    rows = [
        ("Restaurant", b.get("venue_name", "")),
        ("Address", b.get("venue_address") or "Please check the restaurant's location on the map"),
        ("Restaurant phone", b.get("venue_phone") or "-"),
        ("Date", b.get("date_pretty") or b.get("date", "")),
        ("Time", b.get("time", "")),
        ("Number of guests", b.get("party_size", "")),
        ("Booked by", b.get("guest_name", "")),
        ("Guest email", b.get("contact_email", "")),
        ("Guest phone", b.get("contact_phone") or "-"),
        ("Special requests", b.get("notes") or "-"),
    ]
    if b.get("restaurant_message"):
        rows.append(("Message from the restaurant", b["restaurant_message"]))
    t = Table([[P(k, label), P(v)] for k, v in rows], colWidths=[48 * mm, 122 * mm])
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -2), 0.4, colors.HexColor("#e3d9c5")),
                           ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                           ("BACKGROUND", (0, 0), (-1, -1), SAND)]))
    story += [t, Spacer(1, 8 * mm),
              P("Need to change or cancel? Open My bookings on KonkanBite and use the cancel option, or call the restaurant directly. "
                "If you have allergies, please tell the restaurant when you arrive.", small),
              Spacer(1, 4 * mm),
              P(f"Generated {datetime.now(timezone.utc).strftime('%d %b %Y %H:%M UTC')} by KonkanBite", small)]
    doc.build(story)
    return buf.getvalue()
