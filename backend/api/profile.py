"""Profile, long-term memory, favourites and the user's own notification list."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import NotificationLog, User, get_db
from ..security import get_current_user
from ..services import memory_service

router = APIRouter(prefix="/api", tags=["profile"])


class ProfileIn(BaseModel):
    consent: bool = False
    profile: dict = Field(default_factory=dict)


class FavoriteIn(BaseModel):
    venue_id: str = Field(max_length=80)


@router.get("/profile")
def get_profile(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return memory_service.get_preferences(db, user.id)


@router.put("/profile")
def put_profile(body: ProfileIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return memory_service.save_preferences(db, user.id, body.profile, body.consent)


@router.get("/memory")
def get_memory(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return {"preferences": memory_service.get_preferences(db, user.id), "favorites": memory_service.list_favorites(db, user.id),
            "visits": memory_service.previous_visits(db, user.id, 20)}


@router.delete("/memory")
def delete_memory(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return memory_service.delete_all_memory(db, user.id)


@router.get("/welcome")
def welcome(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return memory_service.welcome(db, user)


@router.post("/favorites")
def add_favorite(body: FavoriteIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return memory_service.add_favorite(db, user.id, body.venue_id)


@router.delete("/favorites/{venue_id}")
def remove_favorite(venue_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    memory_service.remove_favorite(db, user.id, venue_id)
    return {"deleted": True}


@router.get("/notifications")
def my_notifications(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(NotificationLog).where(NotificationLog.related_user_id == user.id, NotificationLog.audience == "user")
                      .order_by(NotificationLog.id.desc()).limit(50)).all()
    return [{"id": r.id, "kind": r.kind, "subject": r.subject, "status": r.status, "ref": r.related_ref, "error": r.error,
             "body": r.body_text, "created_at": r.created_at.isoformat() if r.created_at else None} for r in rows]
