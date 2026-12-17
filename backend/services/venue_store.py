"""Registered venues: conversion between database rows and the plain dicts the rest of the app uses.

A short in-memory cache keeps the planner fast. It is refreshed after any change and expires after a few
seconds, so a venue registered on the owner website shows up on the tourist website (a separate process) quickly.
"""
from __future__ import annotations

import re
import threading
import time
import unicodedata

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import SessionLocal, Venue

_TTL_SECONDS = 3.0
_lock = threading.Lock()
_cache: dict = {"at": 0.0, "venues": []}

VENUE_TYPES = ["restaurant", "cafe", "bakery", "thali", "shack", "cloud kitchen", "market stall", "tea stall", "farm lunch", "bar", "other"]
MEALS = ["breakfast", "lunch", "snack", "dinner"]
WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def to_dict(v: Venue) -> dict:
    prices = [i.get("price") for i in (v.menu or []) if isinstance(i.get("price"), (int, float))]
    price_range = list(v.price_range or []) or ([min(prices), max(prices)] if prices else [0, 0])
    return {
        "id": v.id, "owner_id": v.owner_id, "name": v.name, "area": v.area, "type": v.type or "restaurant",
        "cuisines": list(v.cuisines or []), "meals": list(v.meals or MEALS), "open": v.open, "close": v.close,
        "closed_days": list(v.closed_days or []), "capacity": v.capacity, "price_range": price_range,
        "description": v.description or "", "address": v.address or "", "phone": v.phone or "", "website": v.website or "",
        "contact_email": v.contact_email or "", "lat": v.latitude, "lng": v.longitude, "rating": v.rating,
        "menu": list(v.menu or []), "sustainability": list(v.sustainability or []),
        "accepting_bookings": bool(v.accepting_bookings), "source": "registered",
    }


def invalidate() -> None:
    with _lock:
        _cache["at"] = 0.0


def all_venues() -> list[dict]:
    now = time.monotonic()
    with _lock:
        if now - _cache["at"] < _TTL_SECONDS:
            return list(_cache["venues"])
    with SessionLocal() as db:
        rows = db.scalars(select(Venue).where(Venue.active.is_(True)).order_by(Venue.name)).all()
        venues = [to_dict(r) for r in rows]
    with _lock:
        _cache.update(at=time.monotonic(), venues=venues)
    return list(venues)


def get_venue(venue_id: str) -> dict | None:
    return next((v for v in all_venues() if v["id"] == venue_id), None)


def slugify(name: str, area: str) -> str:
    base = unicodedata.normalize("NFKD", f"{name} {area}").encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", base.lower()).strip("-")[:60] or "venue"


def unique_id(db: Session, name: str, area: str) -> str:
    base, n = slugify(name, area), 0
    while db.get(Venue, base if n == 0 else f"{base}-{n + 1}"):
        n += 1
    return base if n == 0 else f"{base}-{n + 1}"
