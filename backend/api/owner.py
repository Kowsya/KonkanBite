"""Restaurant-owner website API. Every owner manages only their own places and the bookings made for them."""
from __future__ import annotations

import re
from datetime import date

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import data_loader as data
from ..database import Booking, NotificationLog, User, Venue, get_db
from ..security import require_restaurant
from ..services import booking_service as bs
from ..services import email_service, serper_service, venue_store
from ..services.diet import ALLOWED_BY_DIET

router = APIRouter(prefix="/api/owner", tags=["owner"])
TIME_RE = r"^([01]\d|2[0-3]):[0-5]\d$"
CATEGORIES = ["main", "side", "dessert", "drink", "breakfast", "other"]
CRITERIA = ["local_sourcing", "seasonal", "waste", "seafood", "plant_forward", "local_business"]


class MenuItemIn(BaseModel):
    dish_id: str | None = Field(default=None, max_length=80)         # pick a documented Goan dish ...
    name: str = Field(default="", max_length=120)                    # ... or describe your own item
    price: int = Field(ge=0, le=100000)
    diet: str = Field(default="non_veg", pattern="^(vegan|vegetarian|eggetarian|pescatarian|non_veg)$")
    spice: int = Field(default=2, ge=1, le=5)
    category: str = Field(default="main", pattern="^(main|side|dessert|drink|breakfast|other)$")
    protein: str = Field(default="medium", pattern="^(low|medium|high)$")
    allergens: list[str] = Field(default_factory=list, max_length=12)
    ingredients: list[str] = Field(default_factory=list, max_length=30)
    meals: list[str] = Field(default_factory=list, max_length=4)   # empty = available at every meal the place serves


class EvidenceIn(BaseModel):
    criterion: str = Field(pattern="^(local_sourcing|seasonal|waste|seafood|plant_forward|local_business)$")
    evidence: str = Field(min_length=3, max_length=300)


class VenueIn(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    area: str = Field(max_length=40)
    type: str = Field(default="restaurant", max_length=40)
    cuisines: list[str] = Field(default_factory=lambda: ["Goan"], max_length=10)
    meals: list[str] = Field(default_factory=lambda: ["lunch", "dinner"])
    open: str = Field(default="09:00", pattern=TIME_RE)
    close: str = Field(default="22:00", pattern=TIME_RE)
    closed_days: list[str] = Field(default_factory=list)
    capacity: int = Field(default=20, ge=1, le=500)
    description: str = Field(default="", max_length=1000)
    address: str = Field(default="", max_length=400)
    phone: str = Field(default="", max_length=40)
    website: str = Field(default="", max_length=255)
    contact_email: str = Field(default="", max_length=255, pattern=r"^([^@\s]+@[^@\s]+\.[^@\s]+)?$")
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    google_cid: str = Field(default="", max_length=64)
    rating: float | None = Field(default=None, ge=0, le=5)
    menu: list[MenuItemIn] | None = None
    sustainability: list[EvidenceIn] | None = None
    accepting_bookings: bool = True


class DecisionIn(BaseModel):
    decision: str = Field(pattern="^(confirm|reject)$")
    message: str = Field(default="", max_length=300)


def _clean_venue_fields(v: VenueIn) -> dict:
    if not data.area_by_id(v.area):
        raise HTTPException(400, "Choose the area from the list. Areas: " + ", ".join(a["id"] for a in data.areas()))
    meals = [m for m in v.meals if m in venue_store.MEALS]
    if not meals:
        raise HTTPException(400, "Pick at least one meal you serve (breakfast, lunch, snack, dinner).")
    days = [d for d in v.closed_days if d in venue_store.WEEKDAYS]
    if bs._minutes(v.close) <= bs._minutes(v.open):
        raise HTTPException(400, "Closing time must be after opening time.")
    if v.website and not re.match(r"^https?://", v.website):
        v.website = "https://" + v.website
    return {"name": v.name.strip(), "area": v.area, "type": v.type.strip().lower() or "restaurant",
            "cuisines": [c.strip() for c in v.cuisines if c.strip()] or ["Goan"], "meals": meals, "open": v.open, "close": v.close,
            "closed_days": days, "capacity": v.capacity, "description": v.description.strip(), "address": v.address.strip(),
            "phone": v.phone.strip(), "website": v.website.strip(), "contact_email": v.contact_email.strip().lower(),
            "latitude": v.latitude, "longitude": v.longitude, "google_cid": v.google_cid, "rating": v.rating,
            "accepting_bookings": v.accepting_bookings}


def _menu_to_json(items: list[MenuItemIn]) -> list[dict]:
    out = []
    for i in items:
        if i.dish_id:
            if not data.dish_by_id(i.dish_id):
                raise HTTPException(400, f"Unknown Goan dish '{i.dish_id}'.")
            out.append({"dish_id": i.dish_id, "price": i.price})
        else:
            if not i.name.strip():
                raise HTTPException(400, "Every menu item needs a name (or pick a Goan dish).")
            out.append({"name": i.name.strip(), "price": i.price, "diet": i.diet, "spice": i.spice, "category": i.category,
                        "protein": i.protein, "allergens": [a.strip().lower() for a in i.allergens if a.strip()],
                        "ingredients": [a.strip() for a in i.ingredients if a.strip()],
                        **({"meals": [m for m in i.meals if m in venue_store.MEALS]} if i.meals else {})})
    return out


def _evidence_to_json(items: list[EvidenceIn]) -> list[dict]:
    return [{"criterion": e.criterion, "evidence": e.evidence.strip(), "source": "Stated by the restaurant owner", "verified": False}
            for e in items]


def _own(db: Session, user: User, venue_id: str) -> Venue:
    v = db.get(Venue, venue_id)
    if not v or v.owner_id != user.id:
        raise HTTPException(404, "Place not found in your account.")
    return v


def _venue_out(v: Venue, db: Session | None = None) -> dict:
    d = venue_store.to_dict(v)
    d["active"] = v.active
    if db is not None:
        d["pending_bookings"] = int(db.scalar(select(func.count()).select_from(Booking).where(Booking.venue_id == v.id, Booking.status == "pending")) or 0)
    return d


@router.get("/options")
def options():
    """Values for the forms: areas, place types, meals, weekdays, Goan dishes and sustainability criteria."""
    return {"areas": [{"id": a["id"], "name": a["name"], "region": a["region"]} for a in data.areas()], "types": venue_store.VENUE_TYPES,
            "meals": venue_store.MEALS, "weekdays": venue_store.WEEKDAYS, "categories": CATEGORIES,
            "dishes": [{"id": d["id"], "name": d["name"], "diet": d["diet"], "category": d["category"]} for d in data.dishes()],
            "criteria": [{"id": k, "label": data.sustainability_labels().get(k, k)} for k in CRITERIA]}


@router.get("/lookup")
def lookup(q: str, area: str = "", user: User = Depends(require_restaurant)):
    """Find your place on Google (through Serper) to pre-fill the registration form with real details."""
    where = f"{area.replace('-', ' ')} Goa" if area else "Goa"
    try:
        found = serper_service.places(f"{q} {where}", num=8)
    except serper_service.SerperError as e:
        return {"configured": serper_service.configured(), "places": [], "error": e.message}
    return {"configured": True, "places": found, "error": None}


@router.get("/venues")
def my_venues(user: User = Depends(require_restaurant), db: Session = Depends(get_db)):
    rows = db.scalars(select(Venue).where(Venue.owner_id == user.id).order_by(Venue.name)).all()
    return [_venue_out(v, db) for v in rows]


@router.post("/venues")
def add_venue(body: VenueIn, user: User = Depends(require_restaurant), db: Session = Depends(get_db)):
    fields = _clean_venue_fields(body)
    if db.scalar(select(Venue.id).where(Venue.owner_id == user.id, func.lower(Venue.name) == fields["name"].lower(), Venue.area == fields["area"])):
        raise HTTPException(409, "You already registered a place with this name in this area.")
    menu = _menu_to_json(body.menu or [])
    v = Venue(id=venue_store.unique_id(db, fields["name"], fields["area"]), owner_id=user.id, menu=menu,
              sustainability=_evidence_to_json(body.sustainability or []), **fields)
    if not fields["contact_email"]:
        v.contact_email = user.email
    db.add(v)
    db.commit()
    venue_store.invalidate()
    return _venue_out(v, db)


@router.get("/venues/{venue_id}")
def get_venue(venue_id: str, user: User = Depends(require_restaurant), db: Session = Depends(get_db)):
    return _venue_out(_own(db, user, venue_id), db)


@router.put("/venues/{venue_id}")
def update_venue(venue_id: str, body: VenueIn, user: User = Depends(require_restaurant), db: Session = Depends(get_db)):
    v = _own(db, user, venue_id)
    for k, val in _clean_venue_fields(body).items():
        setattr(v, k, val)
    if body.menu is not None:
        v.menu = _menu_to_json(body.menu)
    if body.sustainability is not None:
        v.sustainability = _evidence_to_json(body.sustainability)
    db.commit()
    venue_store.invalidate()
    return _venue_out(v, db)


@router.delete("/venues/{venue_id}")
def deactivate_venue(venue_id: str, user: User = Depends(require_restaurant), db: Session = Depends(get_db)):
    """Hide a place from visitors. Existing bookings stay in your history."""
    v = _own(db, user, venue_id)
    v.active = False
    db.commit()
    venue_store.invalidate()
    return {"deactivated": True}


@router.post("/venues/{venue_id}/activate")
def activate_venue(venue_id: str, user: User = Depends(require_restaurant), db: Session = Depends(get_db)):
    v = _own(db, user, venue_id)
    v.active = True
    db.commit()
    venue_store.invalidate()
    return _venue_out(v, db)


@router.get("/summary")
def summary(user: User = Depends(require_restaurant), db: Session = Depends(get_db)):
    ids = db.scalars(select(Venue.id).where(Venue.owner_id == user.id)).all()
    counts = {s: 0 for s in ("pending", "confirmed", "rejected", "cancelled")}
    if ids:
        for status, n in db.execute(select(Booking.status, func.count()).where(Booking.venue_id.in_(ids)).group_by(Booking.status)):
            counts[status] = n
    return {"owner": {"name": user.name, "email": user.email}, "venues": len(ids), "counts": counts, "smtp": email_service.smtp_status()["configured"]}


def _row(b: Booking, db: Session, names: dict[str, str]) -> dict:
    guest = db.get(User, b.user_id)
    item = bs.serialize(b)
    item.update(venue_name=names.get(b.venue_id, b.venue_id), guest_name=guest.name if guest else "Guest",
                guest_email=b.contact_email or (guest.email if guest else ""), guest_phone=b.contact_phone or (guest.phone if guest else ""))
    return item


@router.get("/bookings")
def my_bookings(status: str = "", venue_id: str = "", user: User = Depends(require_restaurant), db: Session = Depends(get_db)):
    """All bookings made for any of this owner's places, newest dates first."""
    venues = db.scalars(select(Venue).where(Venue.owner_id == user.id)).all()
    names = {v.id: v.name for v in venues}
    if not names:
        return []
    q = select(Booking).where(Booking.venue_id.in_(list(names))).order_by(Booking.date.desc(), Booking.time.desc())
    if venue_id:
        if venue_id not in names:
            raise HTTPException(404, "Place not found in your account.")
        q = q.where(Booking.venue_id == venue_id)
    if status:
        q = q.where(Booking.status == status)
    return [_row(b, db, names) for b in db.scalars(q.limit(300)).all()]


@router.post("/bookings/{booking_id}/decision")
def decide(booking_id: int, body: DecisionIn, background: BackgroundTasks, user: User = Depends(require_restaurant), db: Session = Depends(get_db)):
    b = db.get(Booking, booking_id)
    if not b:
        raise HTTPException(404, "Booking not found.")
    _own(db, user, b.venue_id)  # the booking must be for one of this owner's places
    try:
        b = bs.decide_booking(db, b.venue_id, booking_id, body.decision, body.message)
    except bs.BookingError as e:
        raise HTTPException(404 if e.code == "not_found" else 409 if e.code in ("state", "no_availability") else 400, e.message)
    background.add_task(email_service.deliver_pending)
    names = {v.id: v.name for v in db.scalars(select(Venue).where(Venue.owner_id == user.id)).all()}
    return {"booking": _row(b, db, names)}


@router.get("/notifications")
def notifications(user: User = Depends(require_restaurant), db: Session = Depends(get_db)):
    ids = db.scalars(select(Venue.id).where(Venue.owner_id == user.id)).all()
    if not ids:
        return []
    rows = db.scalars(select(NotificationLog).where(NotificationLog.related_venue_id.in_(ids)).order_by(NotificationLog.id.desc()).limit(60)).all()
    return [{"id": r.id, "kind": r.kind, "audience": r.audience, "recipient": r.recipient, "subject": r.subject, "status": r.status,
             "ref": r.related_ref, "error": r.error, "created_at": r.created_at.isoformat() if r.created_at else None} for r in rows]
