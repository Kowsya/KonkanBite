"""Long-term memory: consented preference profile, favourites and previous visits (saved itineraries)."""
from __future__ import annotations

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .. import data_loader as data
from ..database import ChatMessage, Itinerary, MemoryRecord, UserPreference
from . import diet

PROFILE_KEYS = {"diet", "exclusions", "allergies", "spice_max", "budget_per_meal", "cuisines",
                "protein_priority", "sustainability_priority", "base_area", "languages", "notes"}


def clean_profile(profile: dict | None) -> dict:
    p = {k: v for k, v in (profile or {}).items() if k in PROFILE_KEYS}
    norm = diet.normalize_profile(p)
    norm["languages"] = [str(x).strip() for x in p.get("languages", []) if str(x).strip()] if isinstance(p.get("languages"), list) else []
    norm["notes"] = str(p.get("notes", ""))[:300]
    return norm


def get_preferences(db: Session, user_id: int) -> dict:
    row = db.get(UserPreference, user_id)
    if not row or not row.consent:
        return {"consent": False, "profile": diet.normalize_profile({}), "saved": False}
    return {"consent": True, "profile": {**diet.normalize_profile(row.data), **{k: row.data.get(k) for k in ("languages", "notes") if k in row.data}},
            "saved": True, "updated_at": row.updated_at.isoformat() if row.updated_at else None}


def save_preferences(db: Session, user_id: int, profile: dict, consent: bool) -> dict:
    row = db.get(UserPreference, user_id)
    if not consent:
        if row:
            db.delete(row)
            db.commit()
        return {"consent": False, "profile": clean_profile(profile), "saved": False,
                "message": "Preferences are not stored without your consent."}
    data_ = clean_profile(profile)
    if row:
        row.consent, row.data = True, data_
    else:
        db.add(UserPreference(user_id=user_id, consent=True, data=data_))
    db.commit()
    return get_preferences(db, user_id)


def merge_preferences(db: Session, user_id: int, updates: dict) -> dict:
    """Partial update used by the agent. Refuses if the user has not given consent."""
    row = db.get(UserPreference, user_id)
    if not row or not row.consent:
        return {"saved": False, "message": "The user has not enabled 'Remember my preferences'. Ask them to turn it on in My Profile; do not store anything."}
    merged = {**row.data, **{k: v for k, v in updates.items() if k in PROFILE_KEYS and v not in (None, "")}}
    row.data = clean_profile(merged)
    db.commit()
    return {"saved": True, "profile": row.data}


def add_favorite(db: Session, user_id: int, venue_id: str) -> dict:
    if not data.venue_by_id(venue_id):
        return {"error": f"Unknown venue '{venue_id}'."}
    for r in db.scalars(select(MemoryRecord).where(MemoryRecord.user_id == user_id, MemoryRecord.category == "favorite")):
        if r.content.get("venue_id") == venue_id:
            return {"saved": True, "already": True}
    db.add(MemoryRecord(user_id=user_id, category="favorite", content={"venue_id": venue_id}))
    db.commit()
    return {"saved": True}


def remove_favorite(db: Session, user_id: int, venue_id: str) -> None:
    for r in db.scalars(select(MemoryRecord).where(MemoryRecord.user_id == user_id, MemoryRecord.category == "favorite")).all():
        if r.content.get("venue_id") == venue_id:
            db.delete(r)
    db.commit()


def list_favorites(db: Session, user_id: int) -> list[dict]:
    out = []
    for r in db.scalars(select(MemoryRecord).where(MemoryRecord.user_id == user_id, MemoryRecord.category == "favorite")):
        v = data.venue_by_id(r.content.get("venue_id", ""))
        if v:
            out.append({"venue_id": v["id"], "name": v["name"], "area": v["area"], "type": v["type"]})
    return out


def previous_visits(db: Session, user_id: int, limit: int = 5) -> list[dict]:
    rows = db.scalars(select(Itinerary).where(Itinerary.user_id == user_id).order_by(Itinerary.id.desc()).limit(limit)).all()
    return [{"id": r.id, "title": r.title, "saved_on": r.created_at.date().isoformat() if r.created_at else None,
             "days": len(r.plan.get("days", [])), "base_area": r.plan.get("base_area", {}).get("name")} for r in rows]


def welcome(db: Session, user) -> dict:
    visits, favs, prefs = previous_visits(db, user.id, 3), list_favorites(db, user.id), get_preferences(db, user.id)
    first = user.name.split()[0] if user.name else "there"
    if not visits and not favs and not prefs["saved"]:
        return {"returning": False, "message": f"Welcome, {first}! Tell me what you like to eat and I will plan your Goan food journey."}
    bits = []
    if visits:
        v = visits[0]
        bits.append(f"last time you saved '{v['title']}'" + (f" ({v['saved_on']})" if v["saved_on"] else ""))
    if favs:
        bits.append(f"you saved {len(favs)} favourite spot{'s' if len(favs) != 1 else ''} ({', '.join(f['name'] for f in favs[:2])})")
    if prefs["saved"]:
        bits.append("I still have your food preferences on file")
    return {"returning": True, "visits": visits, "favorites": favs, "preferences_saved": prefs["saved"],
            "message": f"Welcome back, {first}! " + "; ".join(bits).capitalize() + ". Would you like to revisit them, and do your preferences still apply?"}


def delete_all_memory(db: Session, user_id: int) -> dict:
    """User-controlled erase: preferences, favourites, saved itineraries and chat history."""
    db.execute(delete(UserPreference).where(UserPreference.user_id == user_id))
    n_mem = db.execute(delete(MemoryRecord).where(MemoryRecord.user_id == user_id)).rowcount
    n_it = db.execute(delete(Itinerary).where(Itinerary.user_id == user_id)).rowcount
    n_msg = db.execute(delete(ChatMessage).where(ChatMessage.user_id == user_id)).rowcount
    db.commit()
    return {"deleted": {"memories": n_mem, "itineraries": n_it, "chat_messages": n_msg, "preferences": True}}
