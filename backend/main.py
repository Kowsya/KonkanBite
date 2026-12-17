"""KonkanBite FastAPI applications.

Two websites, one backend and one database:
  * tourist website  (default http://127.0.0.1:8000)  - visitors discover food, plan and book tables
  * owner website    (default http://127.0.0.1:8001)  - restaurant owners register places and manage bookings
"""
from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from . import data_loader as data
from .api import auth, bookings, catalog, chat, itinerary as itinerary_api, owner, profile
from .config import settings
from .database import SessionLocal, init_db
from .services import email_service, serper_service
from .services.model_router import router as model_router

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("konkanbite")


async def _email_worker() -> None:
    """Background retry queue: delivers queued emails and retries failed ones every minute."""
    while True:
        try:
            await asyncio.get_running_loop().run_in_executor(None, email_service.deliver_pending)
        except Exception as exc:  # never let the worker die
            log.warning("Email worker error: %s", exc)
        await asyncio.sleep(60)


def _startup_warnings() -> None:
    if settings.SECRET_KEY.startswith("change-me"):
        log.warning("SECRET_KEY is the default. Set a long random SECRET_KEY in .env before any real deployment.")
    if not model_router.configured_providers():
        log.warning("No GOOGLE_API_KEY / XAI_API_KEY set: the chat will answer from live Goa data and the recipe database only.")
    if not serper_service.configured():
        log.warning("SERPER_API_KEY is not set: real Goan places and recipes from Google are switched off.")
    st = email_service.smtp_status()
    if not st["configured"]:
        log.warning("Email is NOT configured (%s). Booking emails are recorded but not delivered. "
                    "Run: python -m backend.email_check you@example.com", "; ".join(st["problems"]) or "unknown")


def create_app(site: str) -> FastAPI:
    assert site in ("tourist", "owner", "all")  # "all" = both sites' APIs on one port (tests, single-port hosting)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        init_db()
        _startup_warnings()
        task = asyncio.create_task(_email_worker())
        yield
        task.cancel()

    app = FastAPI(title="KonkanBite" + (" Owners" if site == "owner" else ""), version="2.0.0", lifespan=lifespan)
    routers = {"owner": [auth.router, catalog.router, owner.router],
               "tourist": [auth.router, catalog.router, itinerary_api.router, bookings.router, profile.router, chat.router],
               "all": [auth.router, catalog.router, itinerary_api.router, bookings.router, profile.router, chat.router, owner.router]}[site]
    for r in routers:
        app.include_router(r)

    @app.get("/api/health", tags=["system"])
    def health():
        db_ok, venues = True, 0
        try:
            with SessionLocal() as db:
                db.execute(text("SELECT 1"))
            venues = len(data.venues())
        except Exception:
            db_ok = False
        return {"status": "ok" if db_ok else "degraded", "site": site, "database": db_ok,
                "email": email_service.smtp_status(), "serper": serper_service.status(),
                "datasets": {"dishes": len(data.dishes()), "registered_venues": venues, "areas": len(data.areas())},
                "models": model_router.status()}

    @app.get("/api/site", tags=["system"])
    def site_info():
        return {"site": site, "owner_url": settings.OWNER_SITE_URL, "tourist_url": settings.TOURIST_SITE_URL}

    @app.post("/api/health/test-email", tags=["system"])
    def test_email(to: str):
        """Sends one real email so you can see exactly why delivery works or fails. Local use only."""
        if settings.HOST not in ("127.0.0.1", "localhost"):
            raise HTTPException(403, "Disabled when the server is not bound to localhost.")
        return email_service.send_test_email(to)

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
            "font-src 'self' https://fonts.gstatic.com; img-src 'self' data:; script-src 'self'; connect-src 'self'")
        return response

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc: Exception):
        log.exception("Unhandled error on %s", request.url.path)
        return JSONResponse({"detail": "Something went wrong on our side. Please try again."}, status_code=500)

    folder = settings.OWNER_FRONTEND_DIR if site == "owner" else settings.FRONTEND_DIR
    app.mount("/", StaticFiles(directory=str(folder), html=True), name="frontend")
    return app


app = create_app("tourist")
