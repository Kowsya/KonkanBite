from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..database import ChatMessage, Booking, User, get_db
from ..security import get_current_user
from ..services import booking_service as bs
from ..services import itinerary, memory_service
from ..services.model_router import router as model_router
from .deps import rate_limit_chat

router = APIRouter(prefix="/api", tags=["chat"])


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=1500)
    thread_id: str | None = Field(default=None, max_length=64, pattern=r"^[A-Za-z0-9_-]*$")
    profile: dict | None = None


@router.post("/chat")
async def chat(body: ChatIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rate_limit_chat(user.id)
    thread = body.thread_id or uuid.uuid4().hex[:16]
    saved = memory_service.get_preferences(db, user.id)
    profile = {**(saved["profile"] if saved["saved"] else {}), **{k: v for k, v in (body.profile or {}).items() if v not in (None, "", [])}}
    history_rows = db.scalars(select(ChatMessage).where(ChatMessage.user_id == user.id, ChatMessage.thread_id == thread)
                              .order_by(ChatMessage.id.desc()).limit(10)).all()[::-1]
    history = [{"role": r.role, "content": r.content} for r in history_rows]
    db.add(ChatMessage(user_id=user.id, thread_id=thread, role="user", content=body.message))
    db.commit()

    result = await model_router.run(user=user, profile=profile, history=history, message=body.message)

    plans = []
    for pid in result.plan_ids[-1:]:
        p = result.offline_plan if result.offline_plan and result.offline_plan.get("plan_id") == pid else itinerary.get_plan(pid)
        if p and p.get("owner_user_id") in (None, user.id):
            plans.append(p)
    bookings = []
    for ref in result.booking_refs:
        b = db.scalar(select(Booking).where(Booking.reference == ref, Booking.user_id == user.id))
        if b:
            bookings.append(bs.serialize(b))
    meta = {"provider": result.provider, "degraded": result.degraded, "source": result.source, "notice": result.notice, "plans": plans, "bookings": bookings}
    db.add(ChatMessage(user_id=user.id, thread_id=thread, role="assistant", content=result.reply, meta=meta))
    db.commit()
    return {"thread_id": thread, "reply": result.reply, **meta}


@router.get("/chat/history")
def history(thread_id: str | None = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not thread_id:
        last = db.scalar(select(ChatMessage.thread_id).where(ChatMessage.user_id == user.id).order_by(ChatMessage.id.desc()).limit(1))
        thread_id = last
    if not thread_id:
        return {"thread_id": uuid.uuid4().hex[:16], "messages": []}
    rows = db.scalars(select(ChatMessage).where(ChatMessage.user_id == user.id, ChatMessage.thread_id == thread_id)
                      .order_by(ChatMessage.id.desc()).limit(40)).all()[::-1]
    return {"thread_id": thread_id, "messages": [{"role": r.role, "content": r.content, "meta": r.meta or {}} for r in rows]}


@router.delete("/chat/history")
def clear_history(thread_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.execute(delete(ChatMessage).where(ChatMessage.user_id == user.id, ChatMessage.thread_id == thread_id))
    db.commit()
    return {"deleted": True}
