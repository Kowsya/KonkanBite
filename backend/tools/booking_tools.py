"""Reservation and notification tools. Bookings go to restaurants registered on KonkanBite; the owner accepts or declines them."""
from __future__ import annotations

from langchain_core.runnables import RunnableConfig
from langchain_core.tools import tool
from sqlalchemy import select

from ..database import Booking, SessionLocal, User
from ..services import booking_service as bs
from ..services import email_service, itinerary, memory_service
from .context import get_ctx


@tool
def check_availability(venue_id: str, date: str, time: str, party_size: int) -> dict:
    """Check whether a table is available at a registered KonkanBite restaurant (date YYYY-MM-DD, time HH:MM 24h). Read-only; does not reserve anything."""
    with SessionLocal() as db:
        return bs.check_availability(db, venue_id, date, time, int(party_size))


@tool
def create_booking(venue_id: str, date: str, time: str, party_size: int, user_confirmed: bool, config: RunnableConfig, notes: str = "") -> dict:
    """Create a table reservation at a registered KonkanBite restaurant (use venue ids from search_food_spots). Set user_confirmed=true ONLY after the user has explicitly confirmed the venue, date, time and
    party size in their latest message. With user_confirmed=false this returns a preview and creates nothing. Repeating the same request
    never creates a duplicate. Report the returned status truthfully: the booking starts as 'pending' until the restaurant owner accepts or declines; a PDF with the details is emailed to the visitor."""
    ctx = get_ctx(config)
    with SessionLocal() as db:
        user = db.get(User, ctx.user_id)
        if not user:
            return {"error": "User not found."}
        check = bs.check_availability(db, venue_id, date, time, int(party_size))
        if not check["available"]:
            return {"created": False, "error": check["reason"]}
        if not user_confirmed:
            return {"created": False, "needs_confirmation": True,
                    "preview": {"venue_id": venue_id, "date": date, "time": time, "party_size": int(party_size), "notes": notes},
                    "message": "Show this preview to the user and ask them to confirm. "}
        try:
            booking, created = bs.create_booking(db, user, venue_id, date, time, int(party_size), notes)
        except bs.BookingError as e:
            return {"created": False, "error": e.message}
        out = bs.serialize(booking)
    ctx.bookings.append(out["reference"])
    email_status = email_service.deliver_pending()
    return {"created": created, "already_existed": not created, "booking": out, "email_queue_result": email_status}


@tool
def cancel_booking(reference: str, user_confirmed: bool, config: RunnableConfig) -> dict:
    """Cancel one of the user's own bookings by reference (e.g. KB-AB123). Requires user_confirmed=true after the user explicitly asks to cancel."""
    ctx = get_ctx(config)
    if not user_confirmed:
        return {"cancelled": False, "needs_confirmation": True, "message": "Ask the user to confirm the cancellation first."}
    with SessionLocal() as db:
        user = db.get(User, ctx.user_id)
        try:
            b = bs.cancel_booking(db, user, reference)
        except bs.BookingError as e:
            return {"cancelled": False, "error": e.message}
        out = bs.serialize(b)
    email_service.deliver_pending()
    return {"cancelled": out["status"] == "cancelled", "booking": out}


@tool
def get_my_bookings(config: RunnableConfig) -> dict:
    """List the current user's bookings (reference, venue, date, time, party size, status)."""
    ctx = get_ctx(config)
    with SessionLocal() as db:
        rows = db.scalars(select(Booking).where(Booking.user_id == ctx.user_id).order_by(Booking.id.desc()).limit(10)).all()
        return {"bookings": [bs.serialize(b) for b in rows]}


@tool
def send_itinerary_email(plan_id: str, config: RunnableConfig) -> dict:
    """Email the itinerary with this plan_id to the signed-in user. Only call after the user asks to receive it by email.
    Reports the real delivery status (sent / failed / logged_only when SMTP is not configured)."""
    ctx = get_ctx(config)
    plan = itinerary.get_plan(plan_id)
    if not plan or plan.get("owner_user_id") != ctx.user_id:
        return {"sent": False, "error": "Plan not found for this user."}
    with SessionLocal() as db:
        user = db.get(User, ctx.user_id)
        row = email_service.queue_email(db, to=user.email, subject=f"Your KonkanBite itinerary: {plan['title']}",
                                        body=f"Hello {user.name},\n\n" + itinerary.plan_text(plan), kind="itinerary", ref=plan_id, user_id=user.id)
        row_id = row.id
    email_service.deliver_pending()
    with SessionLocal() as db:
        from ..database import NotificationLog
        status = db.get(NotificationLog, row_id).status
    return {"status": status, "note": {"sent": "Delivered to the SMTP server.", "logged_only": "SMTP is not configured; recorded in the app but not delivered.",
                                       "failed": "Delivery failed; it will be retried."}.get(status, status)}
