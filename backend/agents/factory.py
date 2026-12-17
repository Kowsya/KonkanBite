"""Builds the KonkanBite Deep Agent: one orchestrator plus six specialist subagents, tools and skills."""
from __future__ import annotations

import logging
from typing import Any

from deepagents import create_deep_agent
from deepagents.backends import FilesystemBackend
from deepagents.middleware.filesystem import FilesystemPermission
from langchain_core.language_models.chat_models import BaseChatModel

from .. import tools as T
from ..config import settings
from .prompts_loader import load_prompt

log = logging.getLogger("konkanbite.agents")


def build_subagents(extra_food_tools: list | None = None) -> list[dict[str, Any]]:
    food_tools = list(T.FOOD_TOOLS) + list(extra_food_tools or [])
    return [
        {"name": "food-recipe-agent",
         "description": "Goan recipes, dish ingredients with quantities, cooking steps, and 'what can I cook with these ingredients'.",
         "system_prompt": load_prompt("food_recipe_agent"), "tools": food_tools, "skills": ["/skills/food/"]},
        {"name": "diet-sustainability-agent",
         "description": "Matches dishes and venues to the visitor's diet, exclusions, allergies and spice limit, and reports recorded sustainability evidence.",
         "system_prompt": load_prompt("diet_sustainability_agent"), "tools": T.DIET_TOOLS,
         "skills": ["/skills/diet/"]},
        {"name": "food-scout-agent",
         "description": "Finds registered KonkanBite venues (bookable) and real Goan places from Google, with menus and opening hours.",
         "system_prompt": load_prompt("food_scout_agent"), "tools": T.SCOUT_TOOLS, "skills": ["/skills/scout/"]},
        {"name": "itinerary-logistics-agent",
         "description": "Builds one-day or multi-day food itineraries, estimates travel time between Goa areas, and can email a plan.",
         "system_prompt": load_prompt("itinerary_logistics_agent"), "tools": T.ITINERARY_TOOLS, "skills": ["/skills/planning/"]},
        {"name": "booking-agent",
         "description": "Creates, checks and cancels table reservations at restaurants registered on KonkanBite. Requires explicit user confirmation before creating one.",
         "system_prompt": load_prompt("booking_agent"), "tools": T.BOOKING_TOOLS, "skills": ["/skills/booking/"]},
        {"name": "verifier-agent",
         "description": "Independent PASS/FAIL check of itineraries, diet matches, venue claims and booking status. Use before presenting a plan.",
         "system_prompt": load_prompt("verifier_agent"), "tools": T.VERIFIER_TOOLS},
    ]


def build_agent(model: BaseChatModel, extra_food_tools: list | None = None):
    """Create the orchestrator Deep Agent for one model provider."""
    backend = FilesystemBackend(root_dir=str(settings.WORKSPACE_DIR), virtual_mode=True)
    return create_deep_agent(
        model=model,
        tools=T.ORCHESTRATOR_TOOLS,
        system_prompt=load_prompt("orchestrator"),
        subagents=build_subagents(extra_food_tools),
        skills=["/skills/orchestrator/"],
        backend=backend,
        # The workspace only holds read-only skill files. Block any write from the model.
        permissions=[FilesystemPermission(operations=["write"], paths=["/**"], mode="deny")],
        name="konkanbite-orchestrator",
    )
