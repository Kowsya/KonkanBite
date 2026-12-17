"""Public catalogue endpoints: dishes, registered venues, areas, live Goan places and ingredient matching."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from .. import data_loader as data
from ..services import diet, recipes, serper_service, sustainability

router = APIRouter(prefix="/api", tags=["catalog"])


def _dish_card(d: dict) -> dict:
    return {"id": d["id"], "name": d["name"], "local_name": d["local_name"], "category": d["category"], "diet": d["diet"],
            "spice": d["spice"], "protein": d["protein"], "description": d["description"], "allergens": d["allergens"],
            "sustainability": d.get("sustainability", [])}


@router.get("/areas")
def get_areas():
    return data.areas()


@router.get("/dishes")
def list_dishes(q: str = "", diet_filter: str = Query("none", alias="diet"), spice_max: int = 5, category: str = "",
                exclude: str = "", allergies: str = ""):
    prof = {"diet": diet_filter, "spice_max": spice_max, "exclusions": exclude, "allergies": allergies}
    out = []
    ql = q.lower().strip()
    for d in data.dishes():
        item = {"name": d["name"], "diet": d["diet"], "spice": d["spice"], "allergens": d["allergens"],
                "ingredients": [i["name"] for i in d["ingredients"]]}
        if not diet.check_item(item, prof)["compatible"]:
            continue
        if category and d["category"] != category:
            continue
        blob = " ".join([d["name"], d["local_name"], d["description"], *d.get("aliases", []), *item["ingredients"]]).lower()
        if ql and not all(w in blob for w in ql.split()):
            continue
        out.append(_dish_card(d))
    return {"count": len(out), "dishes": out}


class IngredientsIn(BaseModel):
    ingredients: list[str] = Field(min_length=1, max_length=25)
    profile: dict | None = None


@router.post("/dishes/by-ingredients")
def dishes_by_ingredients(body: IngredientsIn):
    """Module 1, cook from what you have: matching Goan dishes from the recipe database plus real recipes from the web."""
    prof = body.profile if body.profile and (body.profile.get("diet") not in (None, "", "none") or body.profile.get("exclusions")) else None
    cleaned = [i.strip()[:60] for i in body.ingredients if i.strip()]
    matches = recipes.find_dishes_by_ingredients(cleaned, prof, limit=6)
    web, web_error = None, None
    if serper_service.configured():
        try:
            web = serper_service.recipe_sources(cleaned, num=6)
        except serper_service.SerperError as e:
            web_error = e.message
    else:
        web_error = "Add SERPER_API_KEY to .env to also see real Goan recipes from the web."
    return {"matches": matches, "web": (web or {}).get("results", []), "web_error": web_error,
            "serper_configured": serper_service.configured()}


@router.get("/dishes/{dish_id}")
def dish_detail(dish_id: str):
    d = data.dish_by_id(dish_id)
    if not d:
        raise HTTPException(404, "Dish not found.")
    return recipes.recipe(d)


def _venue_card(v: dict, prof: dict | None, max_price: int | None = None) -> dict:
    items = data.venue_items(v)
    suitable = diet.compatible_items(items, prof, max_price)
    return {
        "id": v["id"], "name": v["name"], "area": v["area"], "type": v["type"], "cuisines": v["cuisines"], "meals": v["meals"],
        "open": v["open"], "close": v["close"], "closed_days": v["closed_days"], "price_range": v["price_range"],
        "description": v["description"], "address": v.get("address", ""), "phone": v.get("phone", ""), "website": v.get("website", ""),
        "rating": v.get("rating"), "accepting_bookings": v.get("accepting_bookings", True), "labels": sustainability.venue_labels(v),
        "suitable_items": [{"name": i["name"], "price": i["price"], "diet": i["diet"]} for i in suitable[:5]],
        "suitable_count": len(suitable), "menu_count": len(items),
    }


def _restricted(prof: dict) -> bool:
    p = diet.normalize_profile(prof)
    return p["diet"] != "none" or bool(p["exclusions"]) or bool(p["allergies"]) or p["spice_max"] < 5


@router.get("/venues")
def list_venues(area: str = "", meal: str = "", diet_filter: str = Query("none", alias="diet"), q: str = "", sustainable: bool = False,
                max_price: int = 0, spice_max: int = 5, exclude: str = "", allergies: str = ""):
    """Every place registered by a restaurant owner. Places without a menu are always listed."""
    prof = {"diet": diet_filter, "spice_max": spice_max, "exclusions": exclude, "allergies": allergies}
    a = data.find_area(area) if area else None
    ql = q.lower().strip()
    out = []
    for v in data.venues():
        if a and v["area"] != a["id"]:
            continue
        if meal and meal not in v["meals"]:
            continue
        card = _venue_card(v, prof, max_price or None)
        if card["menu_count"] and card["suitable_count"] == 0 and (_restricted(prof) or max_price):
            continue
        if sustainable and not card["labels"]:
            continue
        if ql and ql not in (v["name"] + " " + v["description"] + " " + " ".join(v["cuisines"]) + " " + v["type"] + " " + v.get("address", "")).lower():
            continue
        out.append(card)
    out.sort(key=lambda c: (-len(c["labels"]), c["name"]))
    return {"count": len(out), "venues": out}


@router.get("/venues/options")
def venue_options():
    """Compact list for the booking form: every place a visitor can book."""
    return [{"id": v["id"], "name": v["name"], "area": v["area"], "type": v["type"], "address": v.get("address", ""),
             "accepting_bookings": v.get("accepting_bookings", True), "open": v["open"], "close": v["close"], "closed_days": v["closed_days"]}
            for v in data.venues()]


@router.get("/venues/{venue_id}")
def venue_detail(venue_id: str, diet_filter: str = Query("none", alias="diet"), spice_max: int = 5, exclude: str = "", allergies: str = ""):
    v = data.venue_by_id(venue_id)
    if not v:
        raise HTTPException(404, "Venue not found.")
    prof = {"diet": diet_filter, "spice_max": spice_max, "exclusions": exclude, "allergies": allergies}
    menu = []
    for i in data.venue_items(v):
        chk = diet.check_item(i, prof)
        menu.append({"name": i["name"], "price": i["price"], "diet": i["diet"], "spice": i["spice"], "allergens": i["allergens"],
                     "fits_profile": chk["compatible"], "why_not": chk["reasons"], "dish_id": i["dish_id"]})
    return {**_venue_card(v, prof), "menu": menu, "lat": v.get("lat"), "lng": v.get("lng"),
            "disclaimer": "Opening hours and prices are provided by the restaurant. For allergies, always confirm with them directly."}


@router.get("/places/live")
def live_places(area: str = "", kind: str = "restaurants", diet_filter: str = Query("none", alias="diet"), q: str = ""):
    """Real places in Goa from Google (through Serper). Not bookable here unless the owner registered on KonkanBite."""
    if not serper_service.configured():
        return {"configured": False, "places": [], "error": "SERPER_API_KEY is not set in .env, so live Goa places are switched off."}
    a = data.find_area(area) if area else None
    try:
        if q.strip():
            found = serper_service.places(f"{q.strip()} {a['name'] if a else ''} Goa", num=12)
        else:
            found = serper_service.find_goa_places(kind=kind, area=a["id"] if a else "", diet=diet_filter)
    except serper_service.SerperError as e:
        return {"configured": True, "places": [], "error": e.message}
    registered = {v["name"].lower() for v in data.venues()}
    for p in found:
        p["registered"] = p["name"].lower() in registered
    return {"configured": True, "places": found, "error": None}
