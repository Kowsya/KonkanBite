"""Assistant used when every AI provider is unavailable (or no AI key works).

It answers from REAL data: registered KonkanBite venues, live Google results through Serper (places and web),
and the Goan recipe database. It never invents places and never creates bookings (those need the explicit
confirmation flow in the app).
"""
from __future__ import annotations

import re

from sqlalchemy.orm import Session

from .. import data_loader as data
from . import diet, itinerary, memory_service, recipes, serper_service, sustainability

NUMBER_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7}
DIET_WORDS = [("vegan", "vegan"), ("plant-based", "vegan"), ("plant based", "vegan"), ("pescatarian", "pescatarian"),
              ("eggetarian", "eggetarian"), ("vegetarian", "vegetarian"), ("veggie", "vegetarian")]


def _days(text: str) -> int | None:
    m = re.search(r"(\d+)[- ]*(?:day|days)", text) or re.search(r"\b(" + "|".join(NUMBER_WORDS) + r")[- ]*(?:day|days)", text)
    if not m:
        return None
    v = m.group(1)
    return int(v) if v.isdigit() else NUMBER_WORDS[v]


def _diet_in(text: str) -> str | None:
    t = text.lower()
    if re.search(r"\bnon[- ]?veg", t):
        return "none"
    for word, d in DIET_WORDS:
        if word in t:
            return d
    return None


def _plan_markdown(p: dict) -> str:
    out = [f"## {p['title']}", f"*Profile: {p['profile_summary']}*", ""]
    for d in p["days"]:
        out.append(f"### Day {d['day']}: {d['theme']}" + (f" ({d['weekday']})" if d["weekday"] else ""))
        if d["highlights"]:
            out.append("Worth seeing: " + "; ".join(d["highlights"][:2]) + ".")
        for s in d["stops"]:
            items = ", ".join(i["name"] for i in s["items"])
            labels = f" - {', '.join(s['labels'][:2])}" if s["labels"] else ""
            out.append(f"- **{s['time']} {s['meal'].title()}:** {s['venue']['name']} ({s['venue']['area'].replace('-', ' ').title()}), {items}. "
                       f"About Rs {s['est_cost']} per person, ~{s['travel']['minutes']} min travel{labels}.")
        for m in d["unfilled"]:
            out.append(f"- *No registered venue matched {m}.*")
        for ls in d.get("live_suggestions", []):
            names = "; ".join(f"{x['name']}" + (f" ({x['rating']}★)" if x.get("rating") else "") for x in ls["places"])
            out.append(f"- *Live from Google, {ls['meal']}:* {names} (hours not verified).")
        out.append("")
    out.append(f"**Estimated food cost per person:** Rs {p['totals']['est_food_cost_per_person']} over {p['days_count']} days.")
    for w in p["warnings"]:
        out.append(f"- Note: {w}")
    out.append(f"- Check: {p['verification']['verdict']}. {p['disclaimer']}")
    return "\n".join(out)


def respond(db: Session | None, user, message: str, profile: dict | None) -> dict:
    """Returns {'text': markdown, 'plan': dict|None}."""
    text = message.strip()
    low = text.lower()
    prof = dict(profile or {})
    d = _diet_in(low)
    if d:
        prof["diet"] = d
    mentioned_area = data.find_area(low)
    n_days = _days(low)

    # 1. multi-day / full-day plan
    if n_days or re.search(r"\b(plan|itinerary|food journey|full day|whole day)\b", low):
        days = n_days or 1
        p = itinerary.plan(days=days, base_area=(mentioned_area or {}).get("id") or prof.get("base_area") or "panjim",
                           profile=prof, budget_per_meal=prof.get("budget_per_meal"), user_id=getattr(user, "id", None))
        note = ""
        if not mentioned_area and not prof.get("base_area"):
            note = "\n\n*I assumed you are staying in Panjim. Tell me your stay area and I will re-plan.*"
        return {"text": _plan_markdown(p) + note, "plan": p}

    # 2. saved / previous
    if db is not None and user is not None and re.search(r"\b(saved|previous|last trip|last time|my favou?rites|history|remember)\b", low):
        w = memory_service.welcome(db, user)
        favs = memory_service.list_favorites(db, user.id)
        visits = memory_service.previous_visits(db, user.id)
        lines = [w["message"], ""]
        if favs:
            lines += ["**Saved spots**"] + [f"- {f['name']} ({f['area'].replace('-', ' ').title()})" for f in favs] + [""]
        if visits:
            lines += ["**Previous trips**"] + [f"- {v['title']} (saved {v['saved_on']})" for v in visits]
        return {"text": "\n".join(lines).strip(), "plan": None}

    # 3. booking intent
    if re.search(r"\b(book|reserve|reservation|table)\b", low):
        return {"text": ("I can help you reserve a table. Open **Book a table**, choose any restaurant registered on KonkanBite, pick the "
                         "date, time and number of guests and confirm. The restaurant owner then accepts or declines, and a PDF with "
                         "your booking details is emailed to you."), "plan": None, "source": "local"}

    # 4. recipe by dish name
    dish = data.find_dish(low)
    if dish and not re.search(r"\b(i have|ingredients i|what can i (cook|make))\b", low):
        if re.search(r"\b(ingredient|recipe|how (do|to)|make|what goes|steps|cook|prepare)\b", low) or len(low.split()) <= 5:
            return {"text": recipes.recipe_markdown(dish) + "\n\n" + "*Quantities are for 4 servings.*", "plan": None}

    # 5. cook from ingredients
    if re.search(r"\b(i have|i've got|got|ingredients|what can i (cook|make)|cook with|make with)\b", low):
        tokens = recipes.parse_ingredient_list(text)
        found = recipes.find_dishes_by_ingredients(tokens, prof if (prof.get("diet") or prof.get("exclusions")) else None, 3)
        out = []
        if found:
            out += [f"With **{', '.join(tokens)}**, these Goan dishes are good matches:", ""]
            for f in found:
                dish_ = data.dish_by_id(f["dish_id"])
                out += [f"#### {f['name']} ({f['local_name']})", f"{f['description']}",
                        f"- You already have: {', '.join(f['you_have'][:6]) or 'a few key items'}",
                        f"- Still needed: {', '.join(f['missing'][:8]) or 'nothing else'}", f"- First steps: {dish_['steps'][0]}", ""]
        used_web = False
        if serper_service.configured():
            try:
                web = serper_service.recipe_sources(tokens, num=5)["results"][:4]
                if web:
                    used_web = True
                    out += ["**Real Goan recipes online for these ingredients:**"] + [f"- [{w['title']}]({w['link']}) ({w['site']}): {w['snippet']}" for w in web]
            except serper_service.SerperError as e:
                out.append(f"*Live recipe search unavailable: {e.message}*")
        if not out:
            out = ["I could not find a close Goan dish for those ingredients. Goan cooking usually needs coconut, red chillies, tamarind or "
                   "kokum, garlic and a main ingredient such as fish, prawns, vegetables or pulses. Tell me what else you have."]
        return {"text": "\n".join(out), "plan": None, "source": "live" if used_web else "local"}

    # 6. venue search: registered venues first, then live Google places
    if re.search(r"\b(restaurant|restaurants|eat|food spot|cafe|cafes|lunch|dinner|breakfast|snack|bakery|shack|where|best)\b", low):
        meal = next((m for m in ("breakfast", "lunch", "dinner", "snack") if m in low), None)
        want_sustain = bool(re.search(r"sustainab|local|waste|green|eco", low))
        area_id = (mentioned_area or {}).get("id")
        rows = []
        for v in data.venues():
            if area_id and v["area"] != area_id:
                continue
            if meal and meal not in v["meals"]:
                continue
            items = data.venue_items(v)
            if items and (prof.get("diet") or prof.get("exclusions")):
                items = diet.compatible_items(items, prof, prof.get("budget_per_meal"))
                if not items:
                    continue
            labels = sustainability.venue_labels(v)
            if want_sustain and not labels:
                continue
            rows.append((len(labels), v, items, labels))
        rows.sort(key=lambda r: (-r[0], r[1]["name"]))
        out, used_web = [], False
        if rows:
            out += ["**Restaurants registered on KonkanBite (you can book these):**"]
            for _, v, items, labels in rows[:5]:
                out.append(f"- **{v['name']}** ({v['area'].replace('-', ' ').title()}, {v['type']})" + (": " + ", ".join(i["name"] for i in items[:3]) if items else "")
                           + (f". Evidence: {', '.join(l['label'] for l in labels[:2])}." if labels else "."))
            out.append("")
        if serper_service.configured():
            try:
                where = f"in {mentioned_area['name']}, Goa" if mentioned_area else "in Goa"
                kind = {"breakfast": "breakfast cafes", "lunch": "restaurants for lunch", "dinner": "restaurants for dinner", "snack": "snack cafes"}.get(meal, "restaurants")
                found = serper_service.places(f"{prof.get('diet') if prof.get('diet') not in (None, 'none') else ''} Goan {kind} {where}".strip(), num=6)
                if found:
                    used_web = True
                    out += ["**Real places in Goa from Google:**"] + [
                        f"- **{p['name']}**" + (f" ({p['rating']}★)" if p.get("rating") else "") + f", {p['address']}" + (f", {p['phone']}" if p.get("phone") else "")
                        + f" [map]({p['maps_url']})" for p in found[:6]]
                    out.append("\n*Google listings are not bookable here unless the owner registers on KonkanBite. Confirm opening hours before you go.*")
            except serper_service.SerperError as e:
                out.append(f"*Live place search unavailable: {e.message}*")
        if not out:
            out = ["No registered restaurant matches that yet, and live Google search is not available. Try the Discover page or set SERPER_API_KEY."]
        return {"text": "\n".join(out), "plan": None, "source": "live" if used_web else "local"}

    # 7. anything else about Goan food: search the web for real answers
    if serper_service.configured() and len(low.split()) >= 2:
        try:
            res = serper_service.web_search(f"{text} Goa food", num=5)
            if res["results"] or res["answer"]:
                out = ["Here is what I found on the web (Google results):", ""]
                if res["answer"]:
                    out += [res["answer"], ""]
                out += [f"- [{r['title']}]({r['link']}) ({r['site']}): {r['snippet']}" for r in res["results"][:5]]
                return {"text": "\n".join(out), "plan": None, "source": "live"}
        except serper_service.SerperError as e:
            return {"text": f"I could not search the web right now: {e.message}", "plan": None, "source": "local"}

    return {"text": ("Hello! I'm KonkanBite, your Goan food companion. The AI model is not reachable at the moment, so I'm using my recipe database"
                     + (" and live Google data" if serper_service.configured() else " (add SERPER_API_KEY to .env for live Goa places and recipes)") + ". I can:\n\n"
                     "- Suggest Goan dishes from **ingredients you have** (e.g. *I have prawns, coconut and tamarind*)\n"
                     "- Give **ingredients and steps** for a dish (e.g. *what goes into xacuti?*)\n"
                     "- Plan a **multi-day food journey** (e.g. *plan 3 days in South Goa, vegetarian*)\n"
                     "- Find **venues** by area, meal and diet\n"), "plan": None}
