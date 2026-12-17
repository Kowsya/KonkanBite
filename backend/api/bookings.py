from __future__ import annotations

import hashlib
import logging
from datetime import date, timedelta
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import Booking, NotificationLog, User, get_db
from ..security import get_current_user, require_tourist
from ..services import booking_service as bs
from ..services import email_service
from ..services.pdf_service import booking_pdf

logger = logging.getLogger("konkanbite.bookings")

router = APIRouter(prefix="/api", tags=["bookings"])


class BookingIn(BaseModel):
    venue_id: str = Field(max_length=80)
    date: str = Field(max_length=10)
    time: str = Field(max_length=5)
    party_size: int = Field(ge=1, le=20)
    notes: str = Field(default="", max_length=500)
    contact_email: str = Field(
        default="",
        max_length=255,
        pattern=r"^([^@\s]+@[^@\s]+\.[^@\s]+)?$",
    )
    contact_phone: str = Field(default="", max_length=40)
    confirm: bool = False
    idempotency_key: str | None = Field(default=None, max_length=64)


class BatchBookingIn(BaseModel):
    plan: dict[str, Any]
    party_size: int = Field(ge=1, le=20)
    preferred_time: str = Field(default="19:00", pattern=r"^\d{2}:\d{2}$")
    confirm: bool = False


def _collect_venue_stops(plan: dict[str, Any]) -> list[dict[str, Any]]:
    """Collect venue identifiers from itinerary stops.

    Supports venue_id directly on a stop, venue.venue_id, and venue.id.
    The IDs must still match venues registered in the KonkanBite database.
    """
    stops: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()

    def walk(value: Any, inherited_date: str | None = None) -> None:
        if isinstance(value, list):
            for item in value:
                walk(item, inherited_date)
            return

        if not isinstance(value, dict):
            return

        current_date = (
            value.get("date")
            or value.get("booking_date")
            or inherited_date
        )

        venue = value.get("venue")
        if not isinstance(venue, dict):
            venue = {}

        venue_id = (
            value.get("venue_id")
            or venue.get("venue_id")
            or venue.get("id")
        )

        if venue_id is not None and str(venue_id).strip():
            venue_id = str(venue_id).strip()
            key = (venue_id, str(current_date or ""))

            if key not in seen:
                seen.add(key)
                stops.append(
                    {
                        "venue_id": venue_id,
                        "date": current_date,
                        "venue_name": (
                            value.get("venue_name")
                            or value.get("restaurant_name")
                            or venue.get("name")
                            or value.get("name")
                            or "Restaurant"
                        ),
                        "notes": str(value.get("notes") or "")[:500],
                    }
                )

        for key, child in value.items():
            if key in {"date", "booking_date"}:
                continue
            if isinstance(child, (dict, list)):
                walk(child, current_date)

    walk(plan)
    return stops


def _date_for_stop(
    stop: dict[str, Any],
    plan: dict[str, Any],
    index: int,
) -> str | None:
    """Resolve a stop's date from the stop or itinerary start date."""
    value = stop.get("date")

    if value:
        try:
            return date.fromisoformat(str(value)[:10]).isoformat()
        except ValueError:
            return None

    start_value = plan.get("start_date")

    if start_value:
        try:
            start_date = date.fromisoformat(str(start_value)[:10])
            return (start_date + timedelta(days=index)).isoformat()
        except ValueError:
            return None

    return None


@router.get("/availability")
def availability(
    venue_id: str,
    date: str,
    time: str,
    party_size: int = 2,
    db: Session = Depends(get_db),
):
    return bs.check_availability(db, venue_id, date, time, party_size)


@router.post("/bookings")
def create_booking(
    body: BookingIn,
    background: BackgroundTasks,
    user: User = Depends(require_tourist),
    db: Session = Depends(get_db),
):
    if not body.confirm:
        raise HTTPException(
            400,
            "Please confirm the booking details before sending the request.",
        )

    try:
        booking, created = bs.create_booking(
            db,
            user,
            body.venue_id,
            body.date,
            body.time,
            body.party_size,
            body.notes,
            body.idempotency_key,
            body.contact_email,
            body.contact_phone,
        )
    except bs.BookingError as e:
        raise HTTPException(
            409 if e.code in ("no_availability", "conflict") else 400,
            e.message,
        ) from e

    if created:
        background.add_task(email_service.deliver_pending)

    out = bs.serialize(booking)

    return {
        "created": created,
        "booking": out,
        "message": (
            f"Booking request sent to {out['venue_name']}. "
            if created
            else "This booking already exists. "
        )
        + (
            f"A confirmation with a PDF is being emailed to "
            f"{booking.contact_email}."
        ),
    }


@router.post("/bookings/batch")
def batch_create_bookings(
    body: BatchBookingIn,
    background: BackgroundTasks,
    user: User = Depends(require_tourist),
    db: Session = Depends(get_db),
):
    """Submit booking requests for identifiable restaurant stops.

    Each stop is processed independently. A request is not a confirmed
    reservation until the restaurant confirms it.
    """
    if not body.confirm:
        raise HTTPException(
            status_code=400,
            detail="Please confirm before submitting booking requests.",
        )

    try:
        hour, minute = map(int, body.preferred_time.split(":"))
        if not (0 <= hour <= 23 and 0 <= minute <= 59):
            raise ValueError
    except (ValueError, TypeError):
        raise HTTPException(
            status_code=400,
            detail="Please provide a valid preferred time in HH:MM format.",
        )

    stops = _collect_venue_stops(body.plan)

    if not stops:
        return {
            "results": [],
            "message": (
                "No restaurant IDs were found in the itinerary. "
                "The itinerary needs venue_id, venue.venue_id, or venue.id "
                "values that correspond to registered KonkanBite restaurants."
            ),
        }

    results: list[dict[str, Any]] = []
    created_any = False

    for index, stop in enumerate(stops):
        venue_id = stop["venue_id"]
        venue_name = stop["venue_name"]
        booking_date = _date_for_stop(stop, body.plan, index)

        if not booking_date:
            results.append(
                {
                    "venue_id": venue_id,
                    "venue_name": venue_name,
                    "status": "skipped",
                    "reason": (
                        "No valid date was provided for this stop. Add a date "
                        "to the stop or a valid start_date to the plan."
                    ),
                }
            )
            continue

        key_source = (
            f"{user.id}|{venue_id}|{booking_date}|"
            f"{body.preferred_time}|{body.party_size}"
        )
        idempotency_key = hashlib.sha256(
            key_source.encode("utf-8")
        ).hexdigest()[:64]

        try:
            booking, created = bs.create_booking(
                db=db,
                user=user,
                venue_id=venue_id,
                date_s=booking_date,
                time_s=body.preferred_time,
                party=body.party_size,
                notes=stop["notes"],
                idempotency_key=idempotency_key,
                contact_email=user.email or "",
                contact_phone="",
            )

            serialized = bs.serialize(booking)

            if created:
                created_any = True

            results.append(
                {
                    "venue_id": venue_id,
                    "venue_name": serialized.get("venue_name", venue_name),
                    "status": (
                        "request_submitted" if created else "already_exists"
                    ),
                    "created": created,
                    "reference": serialized.get("reference"),
                    "date": booking_date,
                    "time": body.preferred_time,
                    "message": (
                        "Booking request submitted. Await restaurant confirmation."
                        if created
                        else "An existing booking request was found; no duplicate was created."
                    ),
                }
            )

        except bs.BookingError as e:
            results.append(
                {
                    "venue_id": venue_id,
                    "venue_name": venue_name,
                    "status": "failed",
                    "reason": e.message,
                    "error_code": e.code,
                }
            )

        except Exception:
            logger.exception(
                "Batch booking failed for venue_id=%s, venue_name=%s",
                venue_id,
                venue_name,
            )
            results.append(
                {
                    "venue_id": venue_id,
                    "venue_name": venue_name,
                    "status": "failed",
                    "reason": (
                        "Booking failed due to a server error. "
                        "Check the backend terminal for details."
                    ),
                }
            )

    if created_any:
        background.add_task(email_service.deliver_pending)

    submitted = sum(
        1 for item in results if item["status"] == "request_submitted"
    )
    existing = sum(
        1 for item in results if item["status"] == "already_exists"
    )
    failed = sum(
        1 for item in results if item["status"] in ("failed", "skipped")
    )

    return {
        "message": (
            "Batch booking requests processed. Restaurant confirmation "
            "is still required."
        ),
        "summary": {
            "total": len(results),
            "submitted": submitted,
            "already_exists": existing,
            "failed_or_skipped": failed,
        },
        "results": results,
    }


@router.get("/bookings")
def my_bookings(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = db.scalars(
        select(Booking)
        .where(Booking.user_id == user.id)
        .order_by(Booking.id.desc())
    ).all()

    out = []

    for b in rows:
        item = bs.serialize(b)

        emails = db.scalars(
            select(NotificationLog)
            .where(
                NotificationLog.related_ref == b.reference,
                NotificationLog.audience == "user",
            )
            .order_by(NotificationLog.id)
        ).all()

        item["emails"] = [
            {
                "kind": e.kind,
                "status": e.status,
                "subject": e.subject,
                "error": e.error,
            }
            for e in emails
        ]
        out.append(item)

    return out


@router.get("/bookings/{ref}/pdf")
def booking_pdf_download(
    ref: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        b = bs.get_booking_for_user(db, user, ref)
    except bs.BookingError as e:
        raise HTTPException(404, e.message) from e

    return Response(
        booking_pdf(bs.details(db, b)),
        media_type="application/pdf",
        headers={
            "Content-Disposition":
                f'attachment; filename="KonkanBite-booking-{b.reference}.pdf"'
        },
    )


@router.post("/bookings/{ref}/resend")
def resend_confirmation(
    ref: str,
    background: BackgroundTasks,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Email the booking PDF again."""
    try:
        b = bs.get_booking_for_user(db, user, ref)
    except bs.BookingError as e:
        raise HTTPException(404, e.message) from e

    d = bs.details(db, b)

    row = email_service.queue_email(
        db,
        to=b.contact_email or user.email,
        subject=f"Your booking details ({b.reference})",
        body=(
            f"Hello {user.name},\n\n"
            "Here are your booking details again. The PDF is attached.\n\n"
            f"{bs._summary(d)}"
        ),
        kind="booking_resend",
        audience="user",
        ref=b.reference,
        user_id=user.id,
        venue_id=b.venue_id,
        attach_booking_ref=b.reference,
    )

    background.add_task(email_service.deliver_pending)

    return {
        "queued": True,
        "notification_id": row.id,
        "to": row.recipient,
    }
