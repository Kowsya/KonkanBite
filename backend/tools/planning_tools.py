"""Planning tools: travel estimates, multi-day itineraries, sustainability evidence."""
from __future__ import annotations

from langchain_core.runnables import RunnableConfig
from langchain_core.tools import tool

from .. import data_loader as data
from ..services import diet, itinerary, sustainability, travel
from .context import get_ctx


@tool
def estimate_travel(from_area: str, to_area: str, mode: str = "scooter") -> dict:
    """Estimate travel time between two Goa areas (ids: panjim, old-goa, mapusa, calangute, candolim, anjuna, ponda, margao, colva, palolem).
    mode: scooter, taxi, walking or bus. Returns minutes and km (estimate only)."""
    a, b = data.find_area(from_area), data.find_area(to_area)
    if not a or not b:
        return {"error": "Unknown area. Use: " + ", ".join(x["id"] for x in data.areas())}
    return travel.estimate(a["id"], b["id"], mode)


def compact_plan(p: dict) -> dict:
    return {
        "plan_id": p["plan_id"], "title": p["title"], "profile_applied": p["profile_summary"],
        "verification": p["verification"]["verdict"], "assumptions": p["assumptions"], "warnings": p["warnings"],
        "est_food_cost_per_person_inr": p["totals"]["est_food_cost_per_person"],
        "days": [{"day": d["day"], "weekday": d["weekday"], "area": d["theme"], "highlights": d["highlights"][:2],
                  "stops": [{"time": s["time"], "meal": s["meal"], "venue": s["venue"]["name"], "venue_id": s["venue"]["id"],
                             "area": s["venue"]["area"], "items": [f"{i['name']} (Rs {i['price']})" for i in s["items"]],
                             "est_cost_inr": s["est_cost"], "travel_min": s["travel"]["minutes"], "evidence": s["labels"][:2]} for s in d["stops"]],
                  "unfilled": d["unfilled"]} for d in p["days"]],
        "disclaimer": p["disclaimer"],
    }


@tool
def build_multi_day_itinerary(days: int, base_area: str, config: RunnableConfig, start_date: str = "", budget_per_meal: int = 0,
                              transport: str = "scooter", diet_filter: str = "", include_snacks: bool = True) -> dict:
    """Build a grounded food itinerary (breakfast, lunch, optional snack, dinner per day) for 1-7 days from the venue dataset.
    base_area is the area where the visitor is staying. start_date is YYYY-MM-DD (optional, enables weekday/season checks).
    The user's profile (diet, exclusions, allergies, spice, budget) is applied as hard constraints. Returns a plan_id; use verify_itinerary
    before presenting. Ask the user for base_area/days if unknown instead of guessing."""
    ctx = get_ctx(config)
    prof = dict(ctx.profile)
    if diet_filter:
        prof["diet"] = diet_filter
    p = itinerary.plan(days=days, base_area=base_area, profile=prof, start_date=start_date or None,
                       budget_per_meal=budget_per_meal or None, transport=transport, include_snacks=include_snacks, user_id=ctx.user_id)
    ctx.plans.append(p["plan_id"])
    return compact_plan(p)


@tool
def evaluate_sustainability(venue_id: str = "", dish_id: str = "") -> dict:
    """Return the recorded sustainability evidence for a venue or dish. Only label something sustainable if evidence is returned;
    otherwise say that no evidence is recorded. Never invent a sustainability score."""
    return sustainability.evaluate(venue_id=venue_id or None, dish_id=dish_id or None)
