"""Food knowledge tools (recipes and ingredient matching)."""
from __future__ import annotations

from langchain_core.runnables import RunnableConfig
from langchain_core.tools import tool

from .. import data_loader as data
from ..services import diet, recipes
from .context import get_ctx


@tool
def get_recipe(dish_name: str) -> dict:
    """Get the full recipe (ingredients with quantities for 4 servings, steps, origin, tip, allergens) for a named Goan dish.
    Use this before answering any 'what goes into X' or 'how do I make X' question. Returns an error if the dish is not in the dataset."""
    dish = data.find_dish(dish_name)
    if not dish:
        known = ", ".join(d["name"] for d in data.dishes())
        return {"error": f"'{dish_name}' is not in the Goan dishes dataset. Do not invent a recipe. Known dishes: {known}"}
    return recipes.recipe(dish)


@tool
def find_dishes_by_ingredients(ingredients: list[str], config: RunnableConfig) -> dict:
    """Given ingredients the user has (e.g. ['prawns','coconut','tamarind']), return the best matching Goan dishes with the ingredients
    they already have and what is missing. The user's dietary profile is applied automatically."""
    ctx = get_ctx(config)
    profile = ctx.profile if (ctx.profile.get("diet") or ctx.profile.get("exclusions") or ctx.profile.get("allergies")) else None
    found = recipes.find_dishes_by_ingredients(ingredients, profile, limit=4)
    if not found:
        return {"matches": [], "note": "No close Goan dish matches. Suggest what to buy rather than inventing a dish."}
    return {"matches": found, "profile_applied": diet.describe_profile(ctx.profile) if profile else "none"}


@tool
def search_local_food(query: str = "", diet_filter: str = "", spice_max: int = 5, category: str = "") -> dict:
    """Search the Goan dishes dataset by keyword, diet (vegan, vegetarian, eggetarian, pescatarian, none), max spice level 1-5
    and category (main, side, dessert, drink, breakfast). Returns a short list of dishes."""
    prof = {"diet": diet_filter or "none", "spice_max": spice_max}
    out = []
    q = (query or "").lower()
    for d in data.dishes():
        item = {"name": d["name"], "diet": d["diet"], "spice": d["spice"], "allergens": d["allergens"], "ingredients": [i["name"] for i in d["ingredients"]]}
        if not diet.check_item(item, prof)["compatible"]:
            continue
        if category and d["category"] != category.lower():
            continue
        blob = " ".join([d["name"], d["local_name"], d["description"], *d.get("aliases", []), *item["ingredients"]]).lower()
        if q and not all(w in blob for w in q.split()):
            continue
        out.append({"dish_id": d["id"], "name": d["name"], "diet": d["diet"], "spice": d["spice"], "category": d["category"], "description": d["description"]})
    return {"count": len(out), "dishes": out[:10]}
