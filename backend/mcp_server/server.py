"""KonkanBite custom MCP server ("konkanbite-food").

Exposes the curated Goan food dataset through the Model Context Protocol so any MCP client (the Deep Agent,
Claude Desktop, other agents) can reuse it. Read-only: no bookings, no emails, no user data.

Run (stdio, used by the app when USE_MCP=true):   python -m backend.mcp_server.server
Run (HTTP, for other clients):                    python -m backend.mcp_server.server --http
"""
from __future__ import annotations

import sys

from mcp.server.fastmcp import FastMCP

from .. import data_loader as data
from ..services import diet, recipes, sustainability

mcp = FastMCP("konkanbite-food")


@mcp.tool()
def search_goan_dishes(query: str = "", ingredients: list[str] | None = None, diet_filter: str = "none",
                       spice_max: int = 5, category: str = "") -> dict:
    """Find Goan dishes by keyword, by ingredients you have, by diet (vegan, vegetarian, eggetarian, pescatarian, none),
    maximum spice level 1-5 and category (main, side, dessert, drink, breakfast)."""
    prof = {"diet": diet_filter, "spice_max": spice_max}
    if ingredients:
        return {"matches": recipes.find_dishes_by_ingredients(ingredients, prof, limit=5)}
    out = []
    q = query.lower()
    for d in data.dishes():
        item = {"name": d["name"], "diet": d["diet"], "spice": d["spice"], "allergens": d["allergens"],
                "ingredients": [i["name"] for i in d["ingredients"]]}
        if not diet.check_item(item, prof)["compatible"]:
            continue
        if category and d["category"] != category.lower():
            continue
        blob = " ".join([d["name"], d["local_name"], d["description"], *d.get("aliases", []), *item["ingredients"]]).lower()
        if q and not all(w in blob for w in q.split()):
            continue
        out.append({"dish_id": d["id"], "name": d["name"], "diet": d["diet"], "spice": d["spice"], "category": d["category"]})
    return {"count": len(out), "dishes": out[:15]}


@mcp.tool()
def get_dish_details(dish_name: str) -> dict:
    """Full recipe for a Goan dish: ingredients with quantities (4 servings), steps, origin, tip and allergens."""
    dish = data.find_dish(dish_name)
    if not dish:
        return {"error": f"'{dish_name}' is not in the dataset."}
    return recipes.recipe(dish)


@mcp.tool()
def search_sustainable_food(area: str = "", criterion: str = "") -> dict:
    """Venues with RECORDED sustainability evidence. criterion is optional: local_sourcing, seasonal, waste, seafood,
    plant_forward or local_business. Evidence is stated by the restaurant owners."""
    a = data.find_area(area) if area else None
    rows = []
    for v in data.venues():
        if a and v["area"] != a["id"]:
            continue
        labels = sustainability.venue_labels(v)
        if criterion:
            labels = [l for l in labels if l["criterion"] == criterion]
        if labels:
            rows.append({"venue_id": v["id"], "name": v["name"], "area": v["area"], "evidence": [l["label"] for l in labels]})
    return {"count": len(rows), "venues": rows}


@mcp.tool()
def search_local_food_spots(area: str = "", meal: str = "", diet_filter: str = "none", max_price: int = 0) -> dict:
    """Search the registered venues by area, meal (breakfast, lunch, snack, dinner), diet and max item price in INR."""
    a = data.find_area(area) if area else None
    prof = {"diet": diet_filter}
    rows = []
    for v in data.venues():
        if a and v["area"] != a["id"]:
            continue
        if meal and meal.lower() not in v["meals"]:
            continue
        items = diet.compatible_items(data.venue_items(v), prof, max_price or None)
        if items:
            rows.append({"venue_id": v["id"], "name": v["name"], "area": v["area"], "type": v["type"],
                         "suitable_items": [i["name"] for i in items[:4]]})
    return {"count": len(rows), "venues": rows[:10]}


@mcp.tool()
def get_food_spot_details(venue_id: str) -> dict:
    """Menu, prices, hours, closed days, meals served and sustainability evidence for one registered venue."""
    v = data.venue_by_id(venue_id)
    if not v:
        return {"error": f"Unknown venue '{venue_id}'."}
    return {"venue_id": v["id"], "name": v["name"], "area": v["area"], "type": v["type"],
            "hours": f"{v['open']}-{v['close']}", "closed_days": v["closed_days"], "meals": v["meals"],
            "menu": [{"name": i["name"], "price": i["price"], "diet": i["diet"], "spice": i["spice"], "allergens": i["allergens"]}
                     for i in data.venue_items(v)],
            "sustainability_evidence": sustainability.venue_labels(v)}


def main() -> None:
    if "--http" in sys.argv:
        mcp.run(transport="streamable-http")
    else:
        mcp.run()


if __name__ == "__main__":
    main()
