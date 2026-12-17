"""Dietary matching. Rules are deterministic so the AI never decides safety on its own."""
from __future__ import annotations

from typing import Any

ALLOWED_BY_DIET: dict[str, set[str]] = {
    "vegan": {"vegan"},
    "vegetarian": {"vegan", "vegetarian"},
    "eggetarian": {"vegan", "vegetarian", "eggetarian"},
    "pescatarian": {"vegan", "vegetarian", "eggetarian", "pescatarian"},
    "none": {"vegan", "vegetarian", "eggetarian", "pescatarian", "non_veg"},
}
DIET_ALIASES = {
    "veg": "vegetarian", "vegetarian": "vegetarian", "vegan": "vegan", "plant based": "vegan",
    "plant-based": "vegan", "pescatarian": "pescatarian", "pescetarian": "pescatarian",
    "eggetarian": "eggetarian", "egg": "eggetarian", "non veg": "none", "non-veg": "none",
    "non_veg": "none", "omnivore": "none", "none": "none", "any": "none", "": "none",
}
ALLERGY_NOTE = ("Allergy note: ingredient data here may be incomplete and cross-contamination cannot be "
                "judged from a menu. Always confirm directly with the establishment.")


def _as_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        value = [v for v in value.replace(";", ",").split(",")]
    return [str(v).strip().lower() for v in value if str(v).strip()]


def normalize_profile(profile: dict | None) -> dict:
    p = dict(profile or {})
    diet = DIET_ALIASES.get(str(p.get("diet", "none")).strip().lower(), "none")
    try:
        spice_max = int(p.get("spice_max", 5))
    except (TypeError, ValueError):
        spice_max = 5
    budget = p.get("budget_per_meal")
    try:
        budget = int(budget) if budget not in (None, "", 0) else None
    except (TypeError, ValueError):
        budget = None
    return {
        "diet": diet,
        "exclusions": _as_list(p.get("exclusions")),
        "allergies": _as_list(p.get("allergies")),
        "spice_max": max(1, min(5, spice_max)),
        "budget_per_meal": budget,
        "cuisines": _as_list(p.get("cuisines")),
        "protein_priority": bool(p.get("protein_priority", False)),
        "sustainability_priority": bool(p.get("sustainability_priority", False)),
        "base_area": str(p.get("base_area", "") or "").strip().lower(),
    }


def check_item(item: dict, profile: dict | None) -> dict:
    """Return {'compatible': bool, 'reasons': [...], 'warnings': [...]} for one menu item or dish."""
    p = normalize_profile(profile)
    reasons: list[str] = []
    warnings: list[str] = []
    allowed = ALLOWED_BY_DIET[p["diet"]]
    if item.get("diet", "non_veg") not in allowed:
        reasons.append(f"Not {p['diet']}-friendly (this item is {item.get('diet', 'unknown').replace('_', '-')}).")
    ingredients = [str(i).lower() for i in item.get("ingredients", [])]
    name = str(item.get("name", "")).lower()
    for ex in p["exclusions"]:
        if ex in name or any(ex in ing or (len(ing) > 3 and ing in ex) for ing in ingredients):
            reasons.append(f"Contains or is made with '{ex}', which you excluded.")
    allergens = [a.lower() for a in item.get("allergens", [])]
    for al in p["allergies"]:
        if any(al in a or a in al for a in allergens) or any(al in ing for ing in ingredients):
            reasons.append(f"May contain '{al}' (allergy).")
    if int(item.get("spice", 1)) > p["spice_max"]:
        reasons.append(f"Spicier (level {item['spice']}/5) than your preference (max {p['spice_max']}/5).")
    if p["allergies"]:
        warnings.append(ALLERGY_NOTE)
    if not ingredients:
        warnings.append("Ingredient list is not available for this item.")
    return {"compatible": not reasons, "reasons": reasons, "warnings": warnings}


def compatible_items(items: list[dict], profile: dict | None, max_price: int | None = None) -> list[dict]:
    out = []
    for it in items:
        res = check_item(it, profile)
        if not res["compatible"]:
            continue
        if max_price is not None and it.get("price") is not None and it["price"] > max_price:
            continue
        out.append({**it, "warnings": res["warnings"]})
    return out


def describe_profile(profile: dict | None) -> str:
    p = normalize_profile(profile)
    bits = [f"diet: {p['diet']}"]
    if p["exclusions"]:
        bits.append("excludes " + ", ".join(p["exclusions"]))
    if p["allergies"]:
        bits.append("allergies: " + ", ".join(p["allergies"]))
    if p["spice_max"] < 5:
        bits.append(f"spice up to {p['spice_max']}/5")
    if p["budget_per_meal"]:
        bits.append(f"budget about Rs {p['budget_per_meal']} per meal")
    return "; ".join(bits)
