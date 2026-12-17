"""Personalisation and long-term memory tools. Preferences are stored ONLY with user consent."""
from __future__ import annotations

from langchain_core.runnables import RunnableConfig
from langchain_core.tools import tool

from ..database import SessionLocal
from ..services import memory_service
from .context import get_ctx


@tool
def get_user_preferences(config: RunnableConfig) -> dict:
    """Get the current user's food profile (diet, exclusions, allergies, spice limit, budget, cuisines).
    Combines saved (consented) preferences with anything the user set in this session."""
    ctx = get_ctx(config)
    with SessionLocal() as db:
        saved = memory_service.get_preferences(db, ctx.user_id)
    return {"saved_with_consent": saved["saved"], "saved_profile": saved["profile"] if saved["saved"] else None,
            "session_profile": ctx.profile or None}


@tool
def update_user_preferences(updates: dict, config: RunnableConfig) -> dict:
    """Save preference changes the user has EXPLICITLY stated (keys: diet, exclusions, allergies, spice_max, budget_per_meal,
    cuisines, protein_priority, sustainability_priority, base_area). Only works if the user enabled 'Remember my preferences'.
    Never call this for guesses; tell the user what you saved."""
    ctx = get_ctx(config)
    with SessionLocal() as db:
        result = memory_service.merge_preferences(db, ctx.user_id, updates or {})
    if result.get("saved"):
        ctx.profile.update(result["profile"])
    return result


@tool
def get_previous_visits(config: RunnableConfig) -> dict:
    """Get the user's saved trips and favourite venues so you can welcome them back. Returns only this user's records."""
    ctx = get_ctx(config)
    with SessionLocal() as db:
        return {"visits": memory_service.previous_visits(db, ctx.user_id), "favorites": memory_service.list_favorites(db, ctx.user_id)}
