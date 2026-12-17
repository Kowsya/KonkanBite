"""Loads the Goan dish and area datasets, and gives access to the registered venues."""
from __future__ import annotations

import difflib
import json
import re
from functools import lru_cache
from typing import Any

from .config import settings


@lru_cache(maxsize=None)
def _load(name: str) -> Any:
    with open(settings.DATA_DIR / f"{name}.json", encoding="utf-8") as fh:
        return json.load(fh)


def dishes() -> list[dict]:
    return _load("goan_dishes")


def areas() -> list[dict]:
    return _load("areas")


def venues() -> list[dict]:
    """All bookable venues, i.e. places registered by restaurant owners (stored in the database)."""
    from .services import venue_store
    return venue_store.all_venues()


def sustainability_labels() -> dict[str, str]:
    return _load("sustainability_labels")


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9 ]+", " ", (text or "").lower()).strip()


def dish_by_id(dish_id: str) -> dict | None:
    return next((d for d in dishes() if d["id"] == dish_id), None)


def find_dish(query: str) -> dict | None:
    """Find a dish by id, name, local name or alias. Falls back to fuzzy matching."""
    q = _norm(query)
    if not q:
        return None
    table: dict[str, dict] = {}
    for d in dishes():
        for key in [d["id"].replace("-", " "), d["name"], d["local_name"], *d.get("aliases", [])]:
            table[_norm(key)] = d
    if q in table:
        return table[q]
    # whole-word containment, longest key first (e.g. "recipe for pork vindaloo please")
    for key in sorted(table, key=len, reverse=True):
        if len(key) >= 4 and re.search(rf"\b{re.escape(key)}\b", q):
            return table[key]
    close = difflib.get_close_matches(q, list(table), n=1, cutoff=0.78)
    return table[close[0]] if close else None


def venue_by_id(venue_id: str) -> dict | None:
    from .services import venue_store
    return venue_store.get_venue(venue_id)


def area_by_id(area_id: str) -> dict | None:
    return next((a for a in areas() if a["id"] == area_id), None)


def find_area(text: str) -> dict | None:
    """Match an area id or name (or a word inside a sentence) to an area record."""
    q = _norm(text)
    if not q:
        return None
    for a in areas():
        keys = {a["id"].replace("-", " "), _norm(a["name"]), _norm(a["name"].split("(")[0])}
        if "panjim" in keys or a["id"] == "panjim":
            keys |= {"panaji", "panjim"}
        if a["id"] == "margao":
            keys |= {"madgaon"}
        if any(k and re.search(rf"\b{re.escape(k)}\b", q) for k in keys):
            return a
    return None


def normalize_item(entry: dict) -> dict:
    """Turn a venue menu entry (dish reference or custom item) into one uniform dict."""
    if "dish_id" in entry:
        dish = dish_by_id(entry["dish_id"]) or {}
        return {
            "name": dish.get("name", entry["dish_id"]),
            "local_name": dish.get("local_name", ""),
            "price": entry["price"],
            "diet": dish.get("diet", "non_veg"),
            "spice": dish.get("spice", 3),
            "protein": dish.get("protein", "medium"),
            "allergens": dish.get("allergens", []),
            "ingredients": [i["name"] for i in dish.get("ingredients", [])],
            "dish_id": entry["dish_id"],
            "category": dish.get("category", "main"),
            "meals": None,
        }
    return {
        "name": entry["name"], "local_name": "", "price": entry["price"], "diet": entry["diet"],
        "spice": entry.get("spice", 2), "protein": entry.get("protein", "medium"),
        "allergens": entry.get("allergens", []), "ingredients": entry.get("ingredients", []),
        "dish_id": None, "category": entry.get("category", "other"), "meals": entry.get("meals"),
    }


def venue_items(venue: dict) -> list[dict]:
    return [normalize_item(e) for e in venue["menu"]]
