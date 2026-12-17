from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import Itinerary, User, get_db
from ..security import get_current_user, get_optional_user
from ..services import email_service, itinerary, memory_service

router = APIRouter(prefix="/api", tags=["itinerary"])


class PlanIn(BaseModel):
    days: int = Field(default=3, ge=1, le=7)
    base_area: str = Field(default="panjim", max_length=60)
    start_date: str | None = Field(default=None, max_length=10)
    budget_per_meal: int | None = Field(default=None, ge=0, le=5000)
    transport: str = Field(default="scooter", max_length=12)
    include_snacks: bool = True
    profile: dict | None = None


class SaveIn(BaseModel):
    plan: dict
    title: str | None = Field(default=None, max_length=200)


class EmailPlanIn(BaseModel):
    plan: dict


def _checked_plan(plan: dict) -> dict:
    """Accept a plan from the client only if it re-verifies cleanly against the dataset."""
    if not isinstance(plan, dict) or "days" not in plan or "totals" not in plan or "title" not in plan:
        raise HTTPException(400, "That does not look like a valid itinerary.")
    try:
        result = itinerary.verify(plan)
    except Exception:
        raise HTTPException(400, "The itinerary could not be verified.")
    if result["verdict"] != "PASS":
        raise HTTPException(400, "The itinerary failed verification: " + "; ".join(i["message"] for i in result["issues"] if i["severity"] == "error")[:300])
    return plan


@router.post("/itinerary/plan")
def make_plan(body: PlanIn, user: User | None = Depends(get_optional_user), db: Session = Depends(get_db)):
    profile = dict(body.profile or {})
    if user and not body.profile:
        saved = memory_service.get_preferences(db, user.id)
        profile = saved["profile"] if saved["saved"] else {}
    plan = itinerary.plan(days=body.days, base_area=body.base_area, profile=profile, start_date=body.start_date,
                          budget_per_meal=body.budget_per_meal, transport=body.transport, include_snacks=body.include_snacks,
                          user_id=user.id if user else None)
    return plan


@router.post("/itineraries")
def save_itinerary(body: SaveIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    plan = _checked_plan(body.plan)
    row = Itinerary(user_id=user.id, title=(body.title or plan["title"])[:200], plan=plan)
    db.add(row)
    db.commit()
    return {"id": row.id, "title": row.title, "message": "Saved to your trips."}


@router.get("/itineraries")
def list_itineraries(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Itinerary).where(Itinerary.user_id == user.id).order_by(Itinerary.id.desc())).all()
    return [{"id": r.id, "title": r.title, "created_at": r.created_at.isoformat() if r.created_at else None,
             "days": len(r.plan.get("days", [])), "plan": r.plan} for r in rows]


@router.delete("/itineraries/{itinerary_id}")
def delete_itinerary(itinerary_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    row = db.scalar(select(Itinerary).where(Itinerary.id == itinerary_id, Itinerary.user_id == user.id))
    if not row:
        raise HTTPException(404, "Itinerary not found.")
    db.delete(row)
    db.commit()
    return {"deleted": True}


@router.post("/itinerary/email")
def email_plan(body: EmailPlanIn, background: BackgroundTasks, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    plan = _checked_plan(body.plan)
    row = email_service.queue_email(db, to=user.email, subject=f"Your KonkanBite itinerary: {plan['title']}",
                                    body=f"Hello {user.name},\n\n{itinerary.plan_text(plan)}", kind="itinerary",
                                    ref=str(plan.get("plan_id", "")), user_id=user.id)
    background.add_task(email_service.deliver_pending)
    return {"notification_id": row.id, "status": row.status,
            "message": "Queued. Check the Notifications list for the real delivery status."}
