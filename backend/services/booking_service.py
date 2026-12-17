
"""Table reservations.

All state changes happen in the database. The restaurant owner decides
each booking request on the owner website.
"""

from __future__ import annotations

import hashlib
import secrets
from datetime import date, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import settings
from ..database import Booking, User, Venue
from . import email_service
from .itinerary import WEEKDAYS, _minutes


ACTIVE = ("pending", "confirmed")


class BookingError(Exception):
    def __init__(self, message: str, code: str = "invalid"):
        super().__init__(message)
        self.message = message
        self.code = code


def make_idempotency_key(
    user_id: int,
    venue_id: str,
    date_s: str,
    time_s: str,
    party: int,
) -> str:
    """Generate a stable key for an identical booking request."""
    raw = f"{user_id}|{venue_id}|{date_s}|{time_s}|{party}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


def _venue_row(db: Session, venue_id: str) -> Venue | None:
    row = db.get(Venue, venue_id)
    return row if row and row.active else None


def serialize(b: Booking, db: Session | None = None) -> dict:
    from .. import data_loader as data

    venue = data.venue_by_id(b.venue_id) or {}

    return {
        "id": b.id,
        "reference": b.reference,
        "venue_id": b.venue_id,
        "venue_name": venue.get("name", b.venue_id),
        "area": venue.get("area"),
        "date": b.date,
        "time": b.time,
        "party_size": b.party_size,
        "notes": b.notes,
        "contact_email": b.contact_email,
        "contact_phone": b.contact_phone,
        "status": b.status,
        "restaurant_message": b.restaurant_message,
        "created_at": (
            b.created_at.isoformat() if b.created_at else None
        ),
    }


def details(db: Session, b: Booking) -> dict:
    """Return the booking details needed by emails and PDFs."""
    out = serialize(b)
    venue = db.get(Venue, b.venue_id)
    guest = db.get(User, b.user_id)

    try:
        out["date_pretty"] = date.fromisoformat(b.date).strftime(
            "%A, %d %B %Y"
        )
    except ValueError:
        out["date_pretty"] = b.date

    out.update(
        venue_name=venue.name if venue else b.venue_id,
        venue_address=(venue.address if venue else "") or "",
        venue_phone=(venue.phone if venue else "") or "",
        guest_name=guest.name if guest else "Guest",
        contact_email=(
            b.contact_email or (guest.email if guest else "")
        ),
    )

    return out


def validate_request(
    db: Session,
    venue_id: str,
    date_s: str,
    time_s: str,
    party: int,
    exclude_id: int | None = None,
) -> dict:
    """Validate venue, date, time, party size, and remaining capacity."""
    venue = _venue_row(db, venue_id)

    if not venue:
        raise BookingError(
            f"Unknown or inactive venue '{venue_id}'.",
            "unknown_venue",
        )

    try:
        d = date.fromisoformat(date_s)
    except (ValueError, TypeError):
        raise BookingError("Date must be in YYYY-MM-DD format.")

    try:
        t = datetime.strptime(time_s, "%H:%M")
    except (ValueError, TypeError):
        raise BookingError("Time must be in HH:MM (24-hour) format.")

    if not 1 <= int(party) <= 20:
        raise BookingError(
            "Party size must be between 1 and 20. "
            "For larger groups, please call the restaurant."
        )

    now = datetime.now()

    if d < now.date() or (
        d == now.date() and t.time() <= now.time()
    ):
        raise BookingError("That date and time is in the past.")

    weekday = WEEKDAYS[d.weekday()]

    if weekday in (venue.closed_days or []):
        raise BookingError(
            f"{venue.name} is closed on {weekday}s.",
            "closed",
        )

    if not (
        _minutes(venue.open)
        <= _minutes(time_s)
        <= _minutes(venue.close) - 45
    ):
        raise BookingError(
            f"{venue.name} takes bookings between {venue.open} "
            f"and {venue.close}, with the last seating "
            "45 minutes before closing.",
            "outside_hours",
        )

    if not venue.accepting_bookings:
        raise BookingError(
            f"{venue.name} is not accepting online bookings right now.",
            "not_accepting",
        )

    query = (
        select(func.coalesce(func.sum(Booking.party_size), 0))
        .where(
            Booking.venue_id == venue_id,
            Booking.date == date_s,
            Booking.time.like(f"{time_s[:2]}:%"),
            Booking.status.in_(ACTIVE),
        )
    )

    if exclude_id is not None:
        query = query.where(Booking.id != exclude_id)

    booked = int(db.scalar(query) or 0)
    remaining = venue.capacity - booked

    if party > remaining:
        raise BookingError(
            f"Only {max(remaining, 0)} seats are left around "
            f"{time_s[:2]}:00 on {date_s}. Try another time.",
            "no_availability",
        )

    return {
        "venue": venue,
        "seats_left": remaining,
        "capacity": venue.capacity,
    }


def check_availability(
    db: Session,
    venue_id: str,
    date_s: str,
    time_s: str,
    party: int,
) -> dict:
    try:
        info = validate_request(
            db, venue_id, date_s, time_s, party
        )

        return {
            "available": True,
            "seats_left_after": info["seats_left"] - party,
            "venue": info["venue"].name,
        }

    except BookingError as e:
        return {
            "available": False,
            "reason": e.message,
            "code": e.code,
        }


def _new_reference(db: Session) -> str:
    for _ in range(20):
        reference = "KB-" + "".join(
            secrets.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789")
            for _ in range(6)
        )

        existing = db.scalar(
            select(Booking.id).where(
                Booking.reference == reference
            )
        )

        if not existing:
            return reference

    raise BookingError(
        "Could not create a unique reference. Please retry.",
        "internal",
    )


def owner_email(db: Session, venue: Venue) -> str:
    if venue.contact_email:
        return venue.contact_email

    owner = db.get(User, venue.owner_id)
    return owner.email if owner else ""


def _summary(d: dict) -> str:
    return (
        f"Reference: {d['reference']}\n"
        f"Restaurant: {d['venue_name']}\n"
        f"Address: {d['venue_address'] or '-'}\n"
        f"Date: {d['date_pretty']}\n"
        f"Time: {d['time']}\n"
        f"Guests: {d['party_size']}\n"
        f"Status: {d['status']}"
    )


def _find_existing_booking(
    db: Session,
    user_id: int,
    venue_id: str,
    date_s: str,
    time_s: str,
    party: int,
) -> Booking | None:
    """Find an identical active reservation for the same tourist."""
    return db.scalar(
        select(Booking)
        .where(
            Booking.user_id == user_id,
            Booking.venue_id == venue_id,
            Booking.date == date_s,
            Booking.time == time_s,
            Booking.party_size == int(party),
            Booking.status.in_(ACTIVE),
        )
        .order_by(Booking.id.desc())
    )


def create_booking(
    db: Session,
    user: User,
    venue_id: str,
    date_s: str,
    time_s: str,
    party: int,
    notes: str = "",
    idempotency_key: str | None = None,
    contact_email: str = "",
    contact_phone: str = "",
) -> tuple[Booking, bool]:
    """
    Return (booking, created).

    Repeated identical requests return the existing active booking
    rather than creating another reservation.
    """
    key = idempotency_key or make_idempotency_key(
        user.id, venue_id, date_s, time_s, party
    )

    # First check the idempotency key. This handles repeated requests
    # using the same key, including requests retried by the frontend.
    existing = db.scalar(
        select(Booking).where(
            Booking.idempotency_key == key
        )
    )

    if existing:
        if existing.user_id != user.id:
            raise BookingError(
                "That request key is already in use.",
                "conflict",
            )

        return existing, False

    # Also prevent duplicates when a caller supplies a different
    # idempotency key for an otherwise identical active reservation.
    duplicate = _find_existing_booking(
        db,
        user.id,
        venue_id,
        date_s,
        time_s,
        party,
    )

    if duplicate:
        return duplicate, False

    # Reuse the same validation for single and batch bookings.
    info = validate_request(
        db, venue_id, date_s, time_s, int(party)
    )
    venue: Venue = info["venue"]

    booking = Booking(
        reference=_new_reference(db),
        user_id=user.id,
        venue_id=venue_id,
        date=date_s,
        time=time_s,
        party_size=int(party),
        notes=(notes or "")[:500],
        contact_email=(
            contact_email or user.email
        ).strip().lower(),
        contact_phone=(contact_phone or "").strip()[:40],
        status="pending",
        idempotency_key=key,
    )

    db.add(booking)

    try:
        db.commit()
        db.refresh(booking)

    except Exception:
        # Roll back before querying again after a failed commit.
        db.rollback()

        # A unique database constraint on idempotency_key can protect
        # against simultaneous requests using the same key.
        again = db.scalar(
            select(Booking).where(
                Booking.idempotency_key == key
            )
        )

        if again and again.user_id == user.id:
            return again, False

        # Another simultaneous request might have used a different
        # key for the same booking details.
        duplicate = _find_existing_booking(
            db,
            user.id,
            venue_id,
            date_s,
            time_s,
            party,
        )

        if duplicate:
            return duplicate, False

        raise

    d = details(db, booking)

    # Queue the guest email only after the booking has been committed.
    email_service.queue_email(
        db,
        to=booking.contact_email,
        subject=(
            f"Your table request at {venue.name} "
            f"({booking.reference})"
        ),
        body=(
            f"Hello {user.name},\n\n"
            f"Thanks for booking through KonkanBite. Your request "
            f"has been sent to {venue.name}. You will get another "
            f"email as soon as the restaurant confirms or declines it. "
            f"Your booking details are attached as a PDF.\n\n"
            f"{_summary(d)}"
        ),
        kind="booking_requested",
        audience="user",
        ref=booking.reference,
        user_id=user.id,
        venue_id=venue_id,
        attach_booking_ref=booking.reference,
    )

    to_owner = owner_email(db, venue)

    if to_owner:
        email_service.queue_email(
            db,
            to=to_owner,
            subject=(
                f"New booking request {booking.reference} "
                f"for {venue.name}"
            ),
            body=(
                "You have a new booking request.\n\n"
                f"{_summary(d)}\n"
                f"Guest: {d['guest_name']}\n"
                f"Guest phone: {booking.contact_phone or '-'}\n"
                f"Notes: {booking.notes or 'none'}\n\n"
                "Accept or decline it on the KonkanBite owner website: "
                f"{settings.OWNER_SITE_URL}"
            ),
            kind="booking_new_restaurant",
            audience="restaurant",
            ref=booking.reference,
            user_id=user.id,
            venue_id=venue_id,
        )

    return booking, True


def get_booking_for_user(
    db: Session,
    user: User,
    ref_or_id: str,
) -> Booking:
    query = select(Booking).where(
        Booking.user_id == user.id
    )

    if str(ref_or_id).isdigit():
        query = query.where(Booking.id == int(ref_or_id))
    else:
        query = query.where(
            Booking.reference == ref_or_id
        )

    booking = db.scalar(query)

    if not booking:
        raise BookingError(
            "Booking not found for your account.",
            "not_found",
        )

    return booking


def cancel_booking(
    db: Session,
    user: User,
    ref_or_id: str,
) -> Booking:
    booking = get_booking_for_user(db, user, ref_or_id)

    if booking.status in ("cancelled", "rejected"):
        return booking

    booking.status = "cancelled"
    db.commit()

    d = details(db, booking)

    email_service.queue_email(
        db,
        to=booking.contact_email or user.email,
        subject=f"Booking cancelled ({booking.reference})",
        body=(
            f"Hello {user.name},\n\n"
            "Your booking was cancelled.\n\n"
            f"{_summary(d)}"
        ),
        kind="booking_cancelled",
        audience="user",
        ref=booking.reference,
        user_id=user.id,
        venue_id=booking.venue_id,
        attach_booking_ref=booking.reference,
    )

    venue = db.get(Venue, booking.venue_id)
    to_owner = owner_email(db, venue) if venue else ""

    if to_owner:
        email_service.queue_email(
            db,
            to=to_owner,
            subject=(
                f"Booking cancelled by guest {booking.reference}"
            ),
            body=(
                "The guest cancelled this booking.\n\n"
                f"{_summary(d)}"
            ),
            kind="booking_cancelled_restaurant",
            audience="restaurant",
            ref=booking.reference,
            user_id=user.id,
            venue_id=booking.venue_id,
        )

    return booking


def decide_booking(
    db: Session,
    venue_id: str,
    booking_id: int,
    decision: str,
    message: str = "",
) -> Booking:
    booking = db.scalar(
        select(Booking).where(
            Booking.id == booking_id,
            Booking.venue_id == venue_id,
        )
    )

    if not booking:
        raise BookingError(
            "Booking not found for this venue.",
            "not_found",
        )

    if decision not in ("confirm", "reject"):
        raise BookingError(
            "Decision must be 'confirm' or 'reject'."
        )

    if booking.status != "pending":
        raise BookingError(
            f"This booking is already {booking.status}.",
            "state",
        )

    if decision == "confirm":
        validate_request(
            db,
            venue_id,
            booking.date,
            booking.time,
            booking.party_size,
            exclude_id=booking.id,
        )

    booking.status = (
        "confirmed" if decision == "confirm" else "rejected"
    )
    booking.restaurant_message = (message or "")[:300]
    db.commit()

    user = db.get(User, booking.user_id)
    d = details(db, booking)
    word = "confirmed" if decision == "confirm" else "declined"

    if user:
        extra = (
            f"\nMessage from the restaurant: "
            f"{booking.restaurant_message}"
            if booking.restaurant_message
            else ""
        )

        email_service.queue_email(
            db,
            to=booking.contact_email or user.email,
            subject=(
                f"Your booking at {d['venue_name']} is "
                f"{word} ({booking.reference})"
            ),
            body=(
                f"Hello {user.name},\n\n"
                f"{d['venue_name']} has {word} your booking. "
                "The updated booking details are attached as a PDF.\n\n"
                f"{_summary(d)}{extra}"
            ),
            kind=f"booking_{booking.status}",
            audience="user",
            ref=booking.reference,
            user_id=user.id,
            venue_id=venue_id,
            attach_booking_ref=booking.reference,
        )

    return booking
