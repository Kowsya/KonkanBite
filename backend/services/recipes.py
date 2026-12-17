"""Recipe lookup and ingredient matching over the curated Goan dishes dataset."""
from __future__ import annotations

import re

from .. import data_loader as data
from . import diet

STAPLES = {"salt", "oil", "coconut oil", "water", "sugar", "warm water", "oil for frying", "oil for shallow frying",
           "cooked rice, to serve", "ghee for greasing"}
SYNONYMS = {"shrimp": "prawn", "shrimps": "prawn", "chili": "chilly", "chilli": "chilly", "chilies": "chilly", "chillies": "chilly",
            "chilis": "chilly", "kokam": "kokum", "garbanzo": "chickpea", "tomatoes": "tomato", "potatoes": "potato"}
VEG_WORDS = ["pumpkin", "sweet potato", "cabbage", "tendli", "mushroom", "banana", "drumstick", "peas"]


def _stem(word: str) -> str:
    w = SYNONYMS.get(word, word)
    if w.endswith("ies"):
        w = w[:-3] + "y"
    elif w.endswith("es") and len(w) > 4:
        w = w[:-2]
    elif w.endswith("s") and len(w) > 3:
        w = w[:-1]
    return SYNONYMS.get(w, w)


def _words(text: str) -> set[str]:
    return {_stem(w) for w in re.findall(r"[a-z]+", text.lower()) if len(w) > 2}


def parse_ingredient_list(text: str) -> list[str]:
    text = re.sub(r"(?i)^.*?\b(i have|i've got|i got|got|have|with|using|ingredients(?: are)?|from)\b[: ]*", "", text, count=1) if re.search(
        r"(?i)\b(i have|i've got|i got|ingredients|using|with)\b", text) else text
    text = re.split(r"(?i)[.?!]|\bwhat\b|\bcan i\b|\bsuggest\b|\bwhich\b", text)[0]
    parts = re.split(r",|;|\band\b|\bplus\b|\n", text, flags=re.I)
    return [p.strip(" .") for p in parts if p.strip(" .")]


def _matches(token: str, ingredient_name: str) -> bool:
    tw = _words(token)
    if not tw:
        return False
    if token.lower().strip() in {"vegetables", "veggies", "vegetable", "veg"}:
        return any(v in ingredient_name.lower() for v in VEG_WORDS)
    return tw <= _words(ingredient_name)


def find_dishes_by_ingredients(ingredients: list[str], profile: dict | None = None, limit: int = 5) -> list[dict]:
    tokens = [t for t in (i.strip() for i in ingredients) if t]
    if not tokens:
        return []
    results = []
    for dish in data.dishes():
        if profile is not None and not diet.check_item({"name": dish["name"], "diet": dish["diet"], "spice": dish["spice"],
                "allergens": dish.get("allergens", []), "ingredients": [i["name"] for i in dish["ingredients"]]}, profile)["compatible"]:
            continue
        core = [i for i in dish["ingredients"] if i["name"].lower() not in STAPLES]
        have, missing = [], []
        for ing in core:
            (have if any(_matches(t, ing["name"]) for t in tokens) else missing).append(ing["name"])
        matched_tokens = [t for t in tokens if any(_matches(t, i["name"]) for i in core)]
        non_staple = [t for t in tokens if t.lower() not in STAPLES]
        if len(matched_tokens) < max(1, min(2, len(non_staple))):
            continue
        hero = any(_matches(t, dish["ingredients"][0]["name"]) for t in tokens)
        results.append({
            "hero_matched": hero, "dish_id": dish["id"], "name": dish["name"], "local_name": dish["local_name"], "diet": dish["diet"],
            "spice": dish["spice"], "description": dish["description"], "you_have": have, "missing": missing,
            "matched_inputs": matched_tokens, "match_fraction": round(len(have) / max(len(core), 1), 2),
            "missing_count": len(missing),
        })
    results.sort(key=lambda r: (not r["hero_matched"], -len(r["matched_inputs"]), -r["match_fraction"], r["missing_count"], r["name"]))
    for r in results:
        r.pop("hero_matched", None)
    return results[:limit]


def recipe(dish: dict) -> dict:
    return {
        "dish_id": dish["id"], "name": dish["name"], "local_name": dish["local_name"], "category": dish["category"],
        "diet": dish["diet"].replace("_", "-"), "spice_level": f"{dish['spice']}/5", "protein": dish["protein"],
        "description": dish["description"], "origin": dish["origin"], "tip": dish["tip"], "allergens": dish["allergens"],
        "season_note": dish["season"], "servings": 4,
        "main_ingredients": [f"{i['qty']} {i['name']}" for i in dish["ingredients"] if i["group"] == "main"],
        "spices_and_masala": [f"{i['qty']} {i['name']}" for i in dish["ingredients"] if i["group"] == "masala"],
        "steps": dish["steps"], "sustainability_notes": dish.get("sustainability", []),
    }


def recipe_markdown(dish: dict) -> str:
    r = recipe(dish)
    lines = [f"### {r['name']} ({r['local_name']})", f"*{r['diet'].title()} - spice {r['spice_level']} - serves {r['servings']}*", "",
             r["description"], "", f"**Where it comes from:** {r['origin']}", "", "**Main ingredients**"]
    lines += [f"- {x}" for x in r["main_ingredients"]] + ["", "**Spices and masala**"] + [f"- {x}" for x in r["spices_and_masala"]]
    lines += ["", "**Method**"] + [f"{n}. {s}" for n, s in enumerate(r["steps"], 1)]
    lines += ["", f"**Tip:** {r['tip']}"]
    if r["allergens"]:
        lines.append(f"**Contains:** {', '.join(r['allergens'])}")
    return "\n".join(lines)
