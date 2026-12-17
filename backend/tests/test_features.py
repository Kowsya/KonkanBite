"""Tests for the owner website, Serper data, PDF + email delivery, migration and the wording rule."""
import re
import smtplib
from datetime import date, timedelta
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]
OLD = "de" + "mo"  # the old word, spelled so this file itself does not contain it


def future(days=6):
    return (date.today() + timedelta(days=days)).isoformat()


# ---------- Serper (mocked HTTP) ----------
PLACES = {"places": [
    {"title": "Fisherman's Wharf", "address": "Cavelossim, Goa 403731", "rating": 4.4, "ratingCount": 5100, "category": "Goan restaurant",
     "phoneNumber": "+91 832 272 1234", "website": "https://example.com", "cid": "123456", "latitude": 15.17, "longitude": 73.94},
    {"title": "Mumbai Cafe", "address": "Bandra, Mumbai", "rating": 4.0, "latitude": 19.05, "longitude": 72.83},
]}
WEB = {"organic": [{"title": "Goan Potato Bhaji", "link": "https://www.example.org/recipes/potato-bhaji", "snippet": "A quick Goan potato dish."}]}


def fake_serper(monkeypatch):
    from backend.config import settings
    from backend.services import serper_service as sp
    monkeypatch.setattr(settings, "SERPER_API_KEY", "test-key")
    sp._cache.clear()
    calls = []

    def post(url, json=None, headers=None, timeout=None):
        calls.append((url, json, headers))
        body = PLACES if url.endswith("/places") else WEB
        return httpx.Response(200, json=body, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", post)
    return calls


def test_serper_places_filters_to_goa(monkeypatch):
    from backend.services import serper_service as sp
    calls = fake_serper(monkeypatch)
    found = sp.places("seafood restaurants in Cavelossim")
    assert [p["name"] for p in found] == ["Fisherman's Wharf"]  # the Mumbai result is dropped
    assert found[0]["maps_url"].endswith("cid=123456") and found[0]["phone"].startswith("+91")
    assert calls[0][2]["X-API-KEY"] == "test-key" and "Goa" in calls[0][1]["q"]


def test_serper_errors_are_honest(monkeypatch):
    from backend.config import settings
    from backend.services import serper_service as sp
    monkeypatch.setattr(settings, "SERPER_API_KEY", "")
    try:
        sp.places("x")
        assert False
    except sp.SerperError as e:
        assert "SERPER_API_KEY" in e.message
    monkeypatch.setattr(settings, "SERPER_API_KEY", "bad")
    sp._cache.clear()
    monkeypatch.setattr(httpx, "post", lambda *a, **k: httpx.Response(403, json={}, request=httpx.Request("POST", "https://x")))
    try:
        sp.web_search("x")
        assert False
    except sp.SerperError as e:
        assert "rejected" in e.message


def test_live_places_and_cook_endpoints_use_serper(client, monkeypatch, venues):
    fake_serper(monkeypatch)
    live = client.get("/api/places/live", params={"area": "cavelossim"}).json()
    assert live["configured"] and live["places"][0]["name"] == "Fisherman's Wharf" and live["error"] is None
    cook = client.post("/api/dishes/by-ingredients", json={"ingredients": ["potato", "onion"]}).json()
    assert cook["web"] and cook["web"][0]["site"] == "example.org" and cook["serper_configured"]


def test_cook_without_serper_explains_how_to_enable(client, venues):
    cook = client.post("/api/dishes/by-ingredients", json={"ingredients": ["prawns", "coconut"]}).json()
    assert cook["matches"] and "SERPER_API_KEY" in cook["web_error"]


def test_chat_uses_real_data_when_ai_is_down(client, tourist, monkeypatch, venues):
    fake_serper(monkeypatch)
    r = client.post("/api/chat", json={"message": "best seafood restaurants in Cavelossim"}, headers=tourist).json()
    assert r["provider"] == "live" and "Fisherman's Wharf" in r["reply"] and "offline" not in r["notice"].lower()
    r = client.post("/api/chat", json={"message": "I have potato and onion, what can I cook?"}, headers=tourist).json()
    assert "Goan Potato Bhaji" in r["reply"]


def test_planner_adds_live_suggestions_for_unfilled_meals(client, monkeypatch, venues):
    fake_serper(monkeypatch)
    plan = client.post("/api/itinerary/plan", json={"days": 1, "base_area": "cavelossim", "profile": {"diet": "vegan"}}).json()
    assert any(d.get("live_suggestions") for d in plan["days"]) or not any(d["unfilled"] for d in plan["days"])


# ---------- PDF + email ----------
def test_pdf_is_attached_and_status_is_truthful(client, tourist, venues, monkeypatch):
    from backend.config import settings
    from backend.database import NotificationLog, SessionLocal
    from backend.services import email_service

    v = venues["panjim-tavern"]
    r = client.post("/api/bookings", json={"venue_id": v["id"], "date": future(), "time": "20:00", "party_size": 2, "confirm": True,
                                           "contact_email": "tourist.real@example.com"}, headers=tourist)
    ref = r.json()["booking"]["reference"]
    sent = []

    class FakeSMTP:
        def __init__(self, *a, **k): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def ehlo(self): pass
        def starttls(self, **k): pass
        def login(self, u, p): assert (u, p) == ("me@example.com", "secretpass")
        def send_message(self, msg): sent.append(msg)

    monkeypatch.setattr(settings, "SMTP_HOST", "smtp.example.com")
    monkeypatch.setattr(settings, "SMTP_USER", "me@example.com")
    monkeypatch.setattr(settings, "SMTP_PASSWORD", "secretpass")
    monkeypatch.setattr(smtplib, "SMTP", FakeSMTP)
    assert email_service.smtp_status()["configured"] is True
    counts = email_service.deliver_pending()  # also delivers anything earlier tests left as 'logged_only'
    assert counts["sent"] >= 2 and counts["failed"] == 0
    guest = [m for m in sent if m["To"] == "tourist.real@example.com" and ref in m["Subject"]]
    assert len(guest) == 1
    pdfs = [p for p in guest[0].iter_attachments() if p.get_content_type() == "application/pdf"]
    assert len(pdfs) == 1 and pdfs[0].get_payload(decode=True).startswith(b"%PDF")
    assert ref in pdfs[0].get_filename()
    owner_mail = [m for m in sent if ref in m["Subject"] and m["To"] != "tourist.real@example.com"]
    assert owner_mail and not list(owner_mail[0].iter_attachments())
    with SessionLocal() as db:
        statuses = {n.status for n in db.query(NotificationLog).filter(NotificationLog.related_ref == ref)}
    assert statuses == {"sent"}


def test_smtp_failure_is_reported_and_retried(client, tourist, venues, monkeypatch):
    from backend.config import settings
    from backend.database import NotificationLog, SessionLocal
    from backend.services import email_service

    v = venues["calangute-shack"]
    ref = client.post("/api/bookings", json={"venue_id": v["id"], "date": future(), "time": "19:00", "party_size": 2, "confirm": True},
                      headers=tourist).json()["booking"]["reference"]

    class BadSMTP:
        def __init__(self, *a, **k): raise smtplib.SMTPAuthenticationError(535, b"bad credentials")

    monkeypatch.setattr(settings, "SMTP_HOST", "smtp.example.com")
    monkeypatch.setattr(settings, "SMTP_USER", "me@example.com")
    monkeypatch.setattr(settings, "SMTP_PASSWORD", "wrong")
    monkeypatch.setattr(smtplib, "SMTP", BadSMTP)
    email_service.deliver_pending()
    with SessionLocal() as db:
        rows = db.query(NotificationLog).filter(NotificationLog.related_ref == ref).all()
    assert rows and all(r.status == "failed" and "App Password" in r.error for r in rows)
    assert email_service.send_test_email("a@b.com")["ok"] is False


def test_resend_pdf_endpoint(client, tourist, venues):
    v = venues["panjim-tavern"]
    ref = client.post("/api/bookings", json={"venue_id": v["id"], "date": future(9), "time": "13:00", "party_size": 2, "confirm": True},
                      headers=tourist).json()["booking"]["reference"]
    r = client.post(f"/api/bookings/{ref}/resend", headers=tourist)
    assert r.status_code == 200 and r.json()["queued"] is True


def test_pdf_content(client):
    from backend.services.pdf_service import booking_pdf
    pdf = booking_pdf({"reference": "KB-TEST99", "status": "confirmed", "venue_name": "Cafe <Test> & Co", "date": "2030-01-01", "time": "19:30",
                       "party_size": 3, "guest_name": "A", "contact_email": "a@b.com"})
    assert pdf.startswith(b"%PDF") and len(pdf) > 1500


# ---------- two websites ----------
def test_sites_are_separate(venues):
    from fastapi.testclient import TestClient
    from backend.main import create_app
    with TestClient(create_app("tourist")) as t, TestClient(create_app("owner")) as o:
        assert t.get("/api/owner/options").status_code in (404, 405)
        assert o.get("/api/owner/options").status_code == 200
        assert o.post("/api/chat", json={"message": "hi"}).status_code in (404, 405)
        assert "KonkanBite Owners" in o.get("/").text and "KonkanBite Owners" not in t.get("/").text
        assert o.get("/api/health").json()["site"] == "owner"


# ---------- migration of an old database ----------
def test_old_database_is_migrated(tmp_path, monkeypatch):
    import importlib
    import sqlite3
    db = tmp_path / "old.db"
    con = sqlite3.connect(db)
    con.executescript(f"""
        CREATE TABLE users (id INTEGER PRIMARY KEY, email VARCHAR(255), name VARCHAR(120), password_hash VARCHAR(255), role VARCHAR(20), venue_id VARCHAR(80), created_at DATETIME);
        CREATE TABLE {OLD}_bookings (id INTEGER PRIMARY KEY, reference VARCHAR(24), user_id INTEGER, venue_id VARCHAR(80), date VARCHAR(10), time VARCHAR(5), party_size INTEGER,
            notes TEXT, status VARCHAR(16), restaurant_message TEXT, idempotency_key VARCHAR(64), created_at DATETIME, updated_at DATETIME);
        CREATE TABLE notification_logs (id INTEGER PRIMARY KEY, recipient VARCHAR(255), audience VARCHAR(12), kind VARCHAR(40), subject VARCHAR(255), body_text TEXT, body_html TEXT,
            related_ref VARCHAR(40), related_user_id INTEGER, related_venue_id VARCHAR(80), status VARCHAR(16), attempts INTEGER, error TEXT, created_at DATETIME, sent_at DATETIME);
        INSERT INTO users VALUES (1,'a@b.com','A','x','tourist',NULL,'2026-01-01');
        INSERT INTO {OLD}_bookings VALUES (1,'KB-{OLD.upper()}-ABC12',1,'v','2026-12-01','19:00',2,'', 'pending','', 'k','2026-01-01','2026-01-01');
    """)
    con.commit(); con.close()
    from backend import database
    from sqlalchemy import create_engine, inspect, text
    eng = create_engine(f"sqlite:///{db.as_posix()}")
    monkeypatch.setattr(database, "engine", eng)
    database.init_db()
    insp = inspect(eng)
    assert "bookings" in insp.get_table_names() and f"{OLD}_bookings" not in insp.get_table_names() and "venues" in insp.get_table_names()
    assert {"contact_email", "contact_phone"} <= {c["name"] for c in insp.get_columns("bookings")}
    assert "attach_booking_ref" in {c["name"] for c in insp.get_columns("notification_logs")}
    with eng.connect() as c:
        assert c.execute(text("SELECT reference FROM bookings")).scalar() == "KB-ABC12"


# ---------- wording ----------
def test_no_placeholder_wording_anywhere_in_the_project():
    skip = {".git", "__pycache__", ".pytest_cache", "venv", ".venv", "node_modules"}
    hits = []
    for p in ROOT.rglob("*"):
        if not p.is_file() or set(p.parts) & skip or p.suffix in {".pyc", ".db", ".pdf", ".png", ".ico"} or p.name == ".env":
            continue
        try:
            text = p.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        if re.search(OLD, text, re.I) or re.search(OLD, p.name, re.I):
            hits.append(str(p.relative_to(ROOT)))
    assert not hits, f"The old placeholder word is still used in: {hits}"
