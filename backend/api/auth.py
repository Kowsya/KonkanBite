from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..database import User, get_db
from ..security import create_token, get_current_user, hash_password, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])
EMAIL_RE = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


class RegisterIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    email: str = Field(pattern=EMAIL_RE, max_length=255)
    password: str = Field(min_length=8, max_length=128)
    phone: str = Field(default="", max_length=32)


class LoginIn(BaseModel):
    email: str = Field(max_length=255)
    password: str = Field(max_length=128)
    audience: str | None = Field(default=None, pattern="^(tourist|owner)$")  # which website the person is signing in on


def user_out(u: User) -> dict:
    return {"id": u.id, "name": u.name, "email": u.email, "role": u.role, "phone": u.phone or ""}


def _create(db: Session, body: RegisterIn, role: str) -> dict:
    email = body.email.strip().lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(409, "An account with this email already exists.")
    user = User(email=email, name=body.name.strip(), password_hash=hash_password(body.password), role=role, phone=body.phone.strip())
    db.add(user)
    db.commit()
    return {"token": create_token(user), "user": user_out(user)}


@router.post("/register")
def register(body: RegisterIn, db: Session = Depends(get_db)):
    """Visitor (tourist) account."""
    return _create(db, body, "tourist")


@router.post("/register-owner")
def register_owner(body: RegisterIn, db: Session = Depends(get_db)):
    """Restaurant owner account. Any number of owners can register; each can add any number of places."""
    return _create(db, body, "restaurant")


@router.post("/login")
def login(body: LoginIn, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == body.email.strip().lower()))
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "Incorrect email or password.")
    if body.audience == "owner" and user.role != "restaurant":
        raise HTTPException(403, f"This is a visitor account. Visitors sign in on {settings.TOURIST_SITE_URL}")
    if body.audience == "tourist" and user.role == "restaurant":
        raise HTTPException(403, f"This is a restaurant owner account. Owners sign in on {settings.OWNER_SITE_URL}")
    return {"token": create_token(user), "user": user_out(user)}


@router.get("/me")
def me(user: User = Depends(get_current_user)):
    return user_out(user)
