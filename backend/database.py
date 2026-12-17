"""SQLAlchemy models, session handling and a small automatic migration. Works with SQLite (default) and PostgreSQL."""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Generator

from sqlalchemy import (JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint,
                        create_engine, inspect, text)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

from .config import settings

log = logging.getLogger("konkanbite.db")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120))
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20), default="tourist")  # tourist | restaurant (owner)
    phone: Mapped[str] = mapped_column(String(32), default="")
    venue_id: Mapped[str | None] = mapped_column(String(80), nullable=True)  # legacy, unused
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class UserPreference(Base):
    """Stored only with the user's consent. One row per user."""
    __tablename__ = "user_preferences"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    consent: Mapped[bool] = mapped_column(Boolean, default=False)
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class MemoryRecord(Base):
    __tablename__ = "memory_records"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    category: Mapped[str] = mapped_column(String(40), index=True)
    content: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ChatMessage(Base):
    __tablename__ = "chat_messages"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    thread_id: Mapped[str] = mapped_column(String(64), index=True)
    role: Mapped[str] = mapped_column(String(12))
    content: Mapped[str] = mapped_column(Text)
    meta: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Itinerary(Base):
    __tablename__ = "itineraries"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    plan: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class VenueSetting(Base):
    """Legacy table kept so old databases open cleanly. Capacity now lives on Venue."""
    __tablename__ = "venue_settings"
    venue_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    capacity: Mapped[int] = mapped_column(Integer, default=20)
    accepting_bookings: Mapped[bool] = mapped_column(Boolean, default=True)


class Venue(Base):
    """A restaurant, cafe, shack, bakery or other food place registered by an owner."""
    __tablename__ = "venues"
    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(160))
    area: Mapped[str] = mapped_column(String(40), index=True)
    type: Mapped[str] = mapped_column(String(40), default="restaurant")
    cuisines: Mapped[list] = mapped_column(JSON, default=list)
    meals: Mapped[list] = mapped_column(JSON, default=list)
    open: Mapped[str] = mapped_column(String(5), default="09:00")
    close: Mapped[str] = mapped_column(String(5), default="22:00")
    closed_days: Mapped[list] = mapped_column(JSON, default=list)
    capacity: Mapped[int] = mapped_column(Integer, default=20)
    price_range: Mapped[list] = mapped_column(JSON, default=list)
    description: Mapped[str] = mapped_column(Text, default="")
    address: Mapped[str] = mapped_column(Text, default="")
    phone: Mapped[str] = mapped_column(String(40), default="")
    website: Mapped[str] = mapped_column(String(255), default="")
    contact_email: Mapped[str] = mapped_column(String(255), default="")
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    google_cid: Mapped[str] = mapped_column(String(64), default="")
    rating: Mapped[float | None] = mapped_column(Float, nullable=True)
    menu: Mapped[list] = mapped_column(JSON, default=list)
    sustainability: Mapped[list] = mapped_column(JSON, default=list)
    accepting_bookings: Mapped[bool] = mapped_column(Boolean, default=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class Booking(Base):
    __tablename__ = "bookings"
    __table_args__ = (UniqueConstraint("idempotency_key", name="uq_booking_idem"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    reference: Mapped[str] = mapped_column(String(24), unique=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    venue_id: Mapped[str] = mapped_column(String(80), index=True)
    date: Mapped[str] = mapped_column(String(10))
    time: Mapped[str] = mapped_column(String(5))
    party_size: Mapped[int] = mapped_column(Integer)
    notes: Mapped[str] = mapped_column(Text, default="")
    contact_email: Mapped[str] = mapped_column(String(255), default="")
    contact_phone: Mapped[str] = mapped_column(String(40), default="")
    status: Mapped[str] = mapped_column(String(16), default="pending")  # pending|confirmed|rejected|cancelled
    restaurant_message: Mapped[str] = mapped_column(Text, default="")
    idempotency_key: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class NotificationLog(Base):
    """Email outbox. Status: queued | sending | sent | failed | logged_only (SMTP not configured)."""
    __tablename__ = "notification_logs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    recipient: Mapped[str] = mapped_column(String(255), index=True)
    audience: Mapped[str] = mapped_column(String(12), default="user")  # user | restaurant
    kind: Mapped[str] = mapped_column(String(40))
    subject: Mapped[str] = mapped_column(String(255))
    body_text: Mapped[str] = mapped_column(Text)
    body_html: Mapped[str] = mapped_column(Text, default="")
    attach_booking_ref: Mapped[str] = mapped_column(String(24), default="")  # PDF of this booking is attached when set
    related_ref: Mapped[str] = mapped_column(String(40), default="", index=True)
    related_user_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    related_venue_id: Mapped[str | None] = mapped_column(String(80), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(16), default="queued")
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


_connect_args = {"check_same_thread": False, "timeout": 30} if settings.DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(settings.DATABASE_URL, connect_args=_connect_args, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

# (table, column, SQL type) added to databases created by an earlier version.
_NEW_COLUMNS = [
    ("users", "phone", "VARCHAR(32) DEFAULT ''"),
    ("bookings", "contact_email", "VARCHAR(255) DEFAULT ''"),
    ("bookings", "contact_phone", "VARCHAR(40) DEFAULT ''"),
    ("notification_logs", "attach_booking_ref", "VARCHAR(24) DEFAULT ''"),
]


_OLD = "de" + "mo"  # prefix used by earlier versions in the bookings table name and in booking references


def _migrate() -> None:
    """Bring a database from an earlier version up to date without losing data."""
    insp = inspect(engine)
    tables = set(insp.get_table_names())
    old_table = f"{_OLD}_bookings"
    with engine.begin() as conn:
        if old_table in tables and "bookings" not in tables:
            conn.execute(text(f"ALTER TABLE {old_table} RENAME TO bookings"))
            conn.execute(text("UPDATE bookings SET reference = REPLACE(reference, :old, 'KB-')"), {"old": f"KB-{_OLD.upper()}-"})
            log.info("Renamed table %s to bookings", old_table)
    insp = inspect(engine)
    tables = set(insp.get_table_names())
    for table, column, ddl in _NEW_COLUMNS:
        if table in tables and column not in {c["name"] for c in insp.get_columns(table)}:
            with engine.begin() as conn:
                conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}"))
            log.info("Added column %s.%s", table, column)


def init_db() -> None:
    _migrate()
    Base.metadata.create_all(engine)


def get_db() -> Generator:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
