"""Venue discovery tools: registered KonkanBite venues (bookable) and live Google places through Serper (real, not bookable)."""
from __future__ import annotations

from langchain_core.runnables import RunnableConfig
from langchain_core.tools import tool

from .. import data_loader as data
from ..services import diet, serper_service, sustainability
from ..services.itinerary import WEEKDAYS
from .context import get_ctx


def _profile(ctx, diet_override: str = "") -> dict:
    p = dict(ctx.profile)
    if diet_override:
        p["diet"] = diet_override
    return p


@tool
def search_food_spots(config: RunnableConfig, area: str = "", meal: str = "", diet_filter: str = "", max_price: int = 0,
                      sustainable_only: bool = False, limit: int = 6) -> dict:
    """Find venues (restaurants, bakeries, thali houses, cloud kitchens, cafes). Filter by area id/name (e.g. 'panjim'), meal
    (breakfast, lunch, snack, dinner), diet (vegan, vegetarian, eggetarian, pescatarian, none), max price per item in INR (0 = no limit)
    and sustainable_only (requires recorded evidence). The user's saved profile is applied automatically. Results are restaurants registered on KonkanBite (bookable). For other real places call search_live_goa_places."""
    ctx = get_ctx(config)
    prof = _profile(ctx, diet_filter)
    a = data.find_area(area) if area else None
    if area and not a:
        return {"error": f"Unknown area '{area}'. Areas: " + ", ".join(x["id"] for x in data.areas())}
    rows = []
    for v in data.venues():
        if a and v["area"] != a["id"]:
            continue
        if meal and meal.lower() not in v["meals"]:
            continue
        labels = sustainability.venue_labels(v)
        if sustainable_only and not labels:
            continue
        all_items = data.venue_items(v)
        items = diet.compatible_items(all_items, prof, max_price or prof.get("budget_per_meal"))
        if all_items and not items:
            continue
        rows.append({"venue_id": v["id"], "name": v["name"], "area": v["area"], "type": v["type"], "address": v.get("address", ""), "bookable": v.get("accepting_bookings", True),
                     "hours": f"{v['open']}-{v['close']}", "closed_days": v["closed_days"], "price_range_inr": v["price_range"],
                     "suitable_items": [{"name": i["name"], "price": i["price"]} for i in items[:4]],
                     "sustainability_evidence": [l["label"] for l in labels], "_rank": len(labels)})
    rows.sort(key=lambda r: (-r["_rank"], r["name"]))
    for r in rows:
        r.pop("_rank")
    return {"count": len(rows), "venues": rows[:limit], "note": "Registered KonkanBite venues. Hours and prices are set by the owners."}


@tool
def get_menu(venue_id: str, config: RunnableConfig, diet_filter: str = "") -> dict:
    """Get a venue's menu with price, diet type, spice level, allergens and whether each item fits the user's profile."""
    ctx = get_ctx(config)
    v = data.venue_by_id(venue_id)
    if not v:
        return {"error": f"Unknown venue '{venue_id}'."}
    prof = _profile(ctx, diet_filter)
    items = []
    for i in data.venue_items(v):
        chk = diet.check_item(i, prof)
        items.append({"name": i["name"], "price": i["price"], "diet": i["diet"], "spice": i["spice"], "allergens": i["allergens"],
                      "fits_profile": chk["compatible"], "why_not": chk["reasons"]})
    return {"venue": v["name"], "items": items, "note": "" if items else "The owner has not added a menu yet."}


@tool
def verify_place(name_or_id: str) -> dict:
    """Check whether a venue is registered on KonkanBite (bookable). Use before booking any named place.
    exists=false means it cannot be booked here; it may still be a real place found with search_live_goa_places."""
    q = name_or_id.lower().strip()
    for v in data.venues():
        if q in (v["id"], v["name"].lower()) or q in v["name"].lower():
            return {"exists": True, "venue_id": v["id"], "name": v["name"],
                    "verification_status": "registered by its owner on KonkanBite"}
    return {"exists": False, "message": "Not registered on KonkanBite, so it cannot be booked here."}


@tool
def get_opening_hours(venue_id: str) -> dict:
    """Get a registered venue's opening hours, closed days and the meals it serves."""
    v = data.venue_by_id(venue_id)
    if not v:
        return {"error": f"Unknown venue '{venue_id}'."}
    return {"venue": v["name"], "open": v["open"], "close": v["close"], "closed_days": v["closed_days"], "meals": v["meals"],
            "last_seating": "45 minutes before closing", "status": "set by the restaurant owner"}


@tool
def search_live_goa_places(query: str, area: str = "", diet_filter: str = "") -> dict:
    """REAL places in Goa from Google (restaurants, cafes, shacks, bakeries, thali houses), with address, rating, phone and map link.
    Use this for any question about real restaurants or where to eat, e.g. query='seafood restaurants', area='candolim'.
    These are not bookable on KonkanBite unless they also appear in search_food_spots. Opening hours are not verified."""
    a = data.find_area(area) if area else None
    where = f"in {a['name']}, Goa" if a else "in Goa"
    diet_word = diet_filter if diet_filter and diet_filter != "none" else ""
    try:
        found = serper_service.places(f"{diet_word} {query} {where}".strip(), num=8)
    except serper_service.SerperError as e:
        return {"error": e.message}
    return {"count": len(found), "source": "Google via Serper", "places": [
        {k: p.get(k) for k in ("name", "address", "rating", "rating_count", "category", "phone", "website", "maps_url")} for p in found]}


@tool
def search_goa_web(query: str) -> dict:
    """Google web search for real information about Goan food: recipes, local specialities, food guides, festivals.
    Cite the site names you use. Add 'Goa' or 'Goan' to the query if missing."""
    try:
        return serper_service.web_search(query if "goa" in query.lower() else query + " Goa", num=6)
    except serper_service.SerperError as e:
        return {"error": e.message}
