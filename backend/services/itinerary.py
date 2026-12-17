"""Deterministic multi-day food itinerary planner plus an independent verifier.

The planner only ever uses registered venues and their menu items, applies the
dietary profile as hard constraints, groups stops geographically and estimates travel.
The AI agents call this planner as a tool, so plans are grounded even when a model is unavailable.
"""
from __future__ import annotations

import uuid
from collections import OrderedDict
from datetime import date, datetime, timedelta

from .. import data_loader as data
from . import diet, sustainability, travel

MEAL_TIMES = {"breakfast": "08:30", "lunch": "13:00", "snack": "16:30", "dinner": "20:00"}
MEAL_WINDOWS = {"breakfast": ("07:30", "10:30"), "lunch": ("12:00", "14:30"),
                "snack": ("15:30", "17:30"), "dinner": ("19:00", "21:00")}
MEAL_CATEGORIES = {
    "breakfast": {"breakfast", "other", "drink", "side", "dessert"},
    "snack": {"dessert", "breakfast", "drink", "other", "side"},
    "lunch": {"main", "side", "drink", "dessert", "other"},
    "dinner": {"main", "side", "drink", "dessert", "other"},
}
PRIMARY_CATEGORIES = {"breakfast": {"breakfast", "other"}, "snack": {"dessert", "breakfast", "other"},
                      "lunch": {"main", "other"}, "dinner": {"main", "other"}}
WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
DISCLAIMER = ("Stops come from restaurants registered on KonkanBite (hours and prices set by the owners). "
              "Places marked 'live' come from Google and are not verified: confirm hours before going.")

_PLAN_CACHE: "OrderedDict[str, dict]" = OrderedDict()


def _minutes(t: str) -> int:
    h, m = t.split(":")
    return int(h) * 60 + int(m)


def _fmt(mins: int) -> str:
    return f"{mins // 60:02d}:{mins % 60:02d}"


def slot_time(venue: dict, meal: str, weekday: str | None) -> str | None:
    """Return a serving time inside both the meal window and the venue's opening hours, else None."""
    if weekday and weekday in venue.get("closed_days", []):
        return None
    if meal not in venue["meals"]:
        return None
    lo, hi = (_minutes(x) for x in MEAL_WINDOWS[meal])
    v_open, v_close = _minutes(venue["open"]), _minutes(venue["close"]) - 45
    start, end = max(lo, v_open), min(hi, v_close)
    if start > end:
        return None
    target = _minutes(MEAL_TIMES[meal])
    return _fmt(min(max(target, start), end))


def venue_open_at(venue: dict, time_str: str, weekday: str | None = None) -> bool:
    if weekday and weekday in venue.get("closed_days", []):
        return False
    return _minutes(venue["open"]) <= _minutes(time_str) <= _minutes(venue["close"])


def get_plan(plan_id: str) -> dict | None:
    return _PLAN_CACHE.get(plan_id)


def store_plan(plan: dict) -> None:
    _PLAN_CACHE[plan["plan_id"]] = plan
    while len(_PLAN_CACHE) > 300:
        _PLAN_CACHE.popitem(last=False)


def _clusters(base_id: str, days: int) -> list[str]:
    with_venues = {v["area"] for v in data.venues()}
    def dist(a: str) -> float:
        d = travel.distance_km(base_id, a)
        return 999.0 if d is None else d

    ordered = sorted(with_venues, key=lambda a: (dist(a), a))
    if not ordered:
        return [base_id] * days
    return [ordered[i % len(ordered)] for i in range(days)]


_LIVE_KIND = {"breakfast": "breakfast cafes bakeries", "lunch": "restaurants for lunch", "snack": "snack cafes tea stalls",
              "dinner": "restaurants for dinner"}


def _live_suggestions(meals: list[str], area_id: str, diet_name: str) -> list[dict]:
    """Real places from Google for meals no registered venue could fill. Silent if Serper is not configured."""
    from . import serper_service
    if not serper_service.configured():
        return []
    out = []
    for meal in meals:
        try:
            found = serper_service.find_goa_places(kind=_LIVE_KIND[meal], area=area_id, diet=diet_name, num=4)
        except serper_service.SerperError:
            return out
        if found:
            out.append({"meal": meal, "places": [{k: p.get(k) for k in ("name", "address", "rating", "phone", "website", "maps_url")}
                                                 for p in found[:3]]})
    return out


def _season_warnings(when: date) -> list[str]:
    m = when.month
    if 6 <= m <= 9:
        return ["Monsoon season: many beach shacks and water activities are closed or limited, and fish supply "
                "is restricted during the fishing ban. Prefer town restaurants, cafes and thali houses."]
    if m in (10, 11):
        return ["Post-monsoon: shacks reopen in phases through October and November, so confirm before going."]
    if m in (12, 1):
        return ["Peak season: popular places fill up quickly, so book ahead and allow extra travel time."]
    return []


def _pick_items(items: list[dict], prof: dict, meal: str, cap: int | None, used_items: set[str]) -> list[dict]:
    usable = [i for i in items if i["category"] in MEAL_CATEGORIES[meal] and (not i.get("meals") or meal in i["meals"])]
    if cap is not None:
        usable = [i for i in usable if i["price"] <= cap]
    if not usable:
        return []
    protein_rank = {"high": 2, "medium": 1, "low": 0}

    def key(i: dict):
        return (
            i["name"] in used_items,                       # variety across days
            i["category"] not in PRIMARY_CATEGORIES[meal],  # primary dish first
            -(protein_rank.get(i.get("protein", "medium"), 1) if prof["protein_priority"] else 0),
            -1 if i.get("dish_id") else 0,                  # prefer documented Goan dishes
            i["price"],
        )

    ordered = sorted(usable, key=key)
    primary = [i for i in ordered if i["category"] in PRIMARY_CATEGORIES[meal]]
    if not primary:  # a venue must offer a proper dish for this meal, not just a drink or side
        return []
    chosen = [primary[0]]
    total = chosen[0]["price"]
    for extra in sorted(ordered, key=lambda i: (i["name"] in used_items, i["price"])):
        if len(chosen) >= 2 or extra in chosen:
            continue
        if extra["category"] in {"drink", "side"} and (cap is None or total + extra["price"] <= cap):
            chosen.append(extra)
            total += extra["price"]
    return chosen


def plan(days: int = 3, base_area: str = "panjim", profile: dict | None = None, start_date: str | None = None,
         budget_per_meal: int | None = None, transport: str = "scooter", include_snacks: bool = True,
         user_id: int | None = None) -> dict:
    days = max(1, min(7, int(days or 1)))
    prof = diet.normalize_profile(profile)
    if budget_per_meal:
        prof["budget_per_meal"] = int(budget_per_meal)
    assumptions: list[str] = []
    base = data.find_area(base_area) or data.find_area(prof["base_area"])
    if not base:
        base = data.area_by_id("panjim")
        assumptions.append("No recognised stay area was given, so Panjim was used as the base.")
    try:
        start = date.fromisoformat(start_date) if start_date else None
    except ValueError:
        start, assumptions = None, assumptions + ["The start date could not be read, so weekday closures were not applied."]
    if not start_date:
        assumptions.append("No start date given, so weekday closures and season were not checked.")
    meals = ["breakfast", "lunch"] + (["snack"] if include_snacks else []) + ["dinner"]

    all_venues = data.venues()
    used_venues: set[str] = set()
    used_items: set[str] = set()
    plan_days: list[dict] = []
    warnings: list[str] = list(_season_warnings(start or date.today()))
    if prof["allergies"]:
        warnings.append(diet.ALLERGY_NOTE)

    for idx, cluster in enumerate(_clusters(base["id"], days)):
        day_date = start + timedelta(days=idx) if start else None
        weekday = WEEKDAYS[day_date.weekday()] if day_date else None
        prev_area = base["id"]
        day_venues: set[str] = set()
        stops: list[dict] = []
        unfilled: list[str] = []
        for meal in meals:
            cap = prof["budget_per_meal"]
            if cap and meal == "snack":
                cap = int(cap * 0.6)
            best = None
            anchor = prev_area if stops else cluster
            for radius, allow_used in ((15, False), (15, True), (30, False), (30, True), (80, False), (80, True)):
                scored = []
                for v in all_venues:
                    if v["id"] in day_venues or (v["id"] in used_venues and not allow_used):
                        continue
                    t = slot_time(v, meal, weekday)
                    if not t:
                        continue
                    dist = travel.distance_km(v["area"], anchor)
                    if dist is None or dist > radius:
                        continue
                    avail = diet.compatible_items(data.venue_items(v), prof)
                    picked = _pick_items(avail, prof, meal, cap, used_items)
                    if not picked:
                        continue
                    labels = sustainability.venue_labels(v)
                    score = len(labels) * (4 if prof["sustainability_priority"] else 2)
                    score += 3 if v["area"] == cluster else 0
                    score -= dist / 3
                    score += 1 if any(l["criterion"] == "local_business" for l in labels) else 0
                    score += sum(1 for c in prof["cuisines"] if c in [x.lower() for x in v["cuisines"]])
                    if prof["protein_priority"] and picked[0].get("protein") == "high":
                        score += 1.5
                    scored.append((score, v["id"], v, t, picked, labels))
                if scored:
                    scored.sort(key=lambda s: (-s[0], s[1]))
                    best = scored[0]
                    break
            if not best:
                unfilled.append(meal)
                continue
            _, _, v, t, picked, labels = best
            hop = travel.estimate(prev_area, v["area"], transport)
            prev_area = v["area"]
            used_venues.add(v["id"])
            day_venues.add(v["id"])
            for it in picked:
                used_items.add(it["name"])
            stops.append({
                "meal": meal, "time": t,
                "venue": {"id": v["id"], "name": v["name"], "area": v["area"], "type": v["type"],
                          "verification": "registered by the restaurant owner", "price_range": v["price_range"],
                          "open": v["open"], "close": v["close"]},
                "items": [{"name": i["name"], "price": i["price"], "diet": i["diet"], "spice": i["spice"],
                           "dish_id": i.get("dish_id")} for i in picked],
                "est_cost": sum(i["price"] for i in picked),
                "travel": {"minutes": hop["minutes"], "mode": hop["mode"], "from": hop.get("from"), "distance_km": hop.get("distance_km")},
                "labels": [l["label"] for l in labels],
                "note": "Confirm opening hours, prices and availability before going.",
            })
        a = data.area_by_id(cluster)
        highlights = list(a["highlights"]) if a else []
        for s in stops:
            sa = data.area_by_id(s["venue"]["area"])
            if sa and sa["id"] != cluster:
                highlights += [h for h in sa["highlights"][:1] if h not in highlights]
        if unfilled:
            warnings.append(f"Day {idx + 1}: no registered venue matched {', '.join(unfilled)} "
                            "(check diet, budget, opening hours or weekday).")
        plan_days.append({
            "day": idx + 1, "date": day_date.isoformat() if day_date else None, "weekday": weekday,
            "area": cluster, "theme": f"{a['name'] if a else cluster} and nearby", "highlights": highlights[:4],
            "stops": stops, "unfilled": unfilled, "live_suggestions": _live_suggestions(unfilled, cluster, prof["diet"]) if unfilled else [],
            "est_food_cost": sum(s["est_cost"] for s in stops),
            "travel_minutes": sum(s["travel"]["minutes"] for s in stops),
        })

    result = {
        "plan_id": uuid.uuid4().hex[:12],
        "title": f"{days}-day food journey from {base['name']}",
        "days_count": days, "base_area": {"id": base["id"], "name": base["name"]},
        "profile": prof, "profile_summary": diet.describe_profile(prof), "transport": transport,
        "days": plan_days, "warnings": warnings, "assumptions": assumptions, "disclaimer": DISCLAIMER,
        "totals": {"est_food_cost_per_person": sum(d["est_food_cost"] for d in plan_days),
                   "travel_minutes": sum(d["travel_minutes"] for d in plan_days)},
        "owner_user_id": user_id,
    }
    result["verification"] = verify(result)
    store_plan(result)
    return result


def verify(plan_obj: dict, profile: dict | None = None) -> dict:
    """Independent re-check of a plan against the dataset, the profile and basic practicality."""
    prof = diet.normalize_profile(profile or plan_obj.get("profile"))
    issues: list[dict] = []

    def add(sev: str, msg: str):
        issues.append({"severity": sev, "message": msg})

    for d in plan_obj.get("days", []):
        seen: set[str] = set()
        for s in d.get("stops", []):
            v = data.venue_by_id(s["venue"]["id"])
            if not v:
                add("error", f"Day {d['day']} {s['meal']}: venue '{s['venue']['id']}' is is not a registered venue (not grounded).")
                continue
            if v["id"] in seen:
                add("warning", f"Day {d['day']}: {v['name']} appears more than once.")
            seen.add(v["id"])
            if not venue_open_at(v, s["time"], d.get("weekday")):
                add("error", f"Day {d['day']} {s['meal']}: {v['name']} is not open at {s['time']}.")
            known = {i["name"]: i for i in data.venue_items(v)}
            for it in s.get("items", []):
                real = known.get(it["name"])
                if not real:
                    add("error", f"Day {d['day']}: '{it['name']}' is not on the menu of {v['name']}.")
                    continue
                res = diet.check_item(real, prof)
                if not res["compatible"]:
                    add("error", f"Day {d['day']} {s['meal']}: {it['name']} conflicts with the profile: " + " ".join(res["reasons"]))
            cap = prof["budget_per_meal"]
            if cap and s.get("est_cost", 0) > (int(cap * 0.6) if s["meal"] == "snack" else cap):
                add("error", f"Day {d['day']} {s['meal']}: estimated cost Rs {s['est_cost']} exceeds the budget.")
        if d.get("travel_minutes", 0) > 150:
            add("warning", f"Day {d['day']}: about {d['travel_minutes']} minutes of travel; consider a closer base.")
        if d.get("unfilled"):
            add("warning", f"Day {d['day']}: unfilled meals: {', '.join(d['unfilled'])}.")
    errors = [i for i in issues if i["severity"] == "error"]
    return {"verdict": "FAIL" if errors else "PASS", "issues": issues, "error_count": len(errors)}


def plan_text(plan_obj: dict) -> str:
    """Plain-text rendering of a plan, used for emails."""
    lines = [plan_obj["title"], f"Profile: {plan_obj.get('profile_summary', '')}", ""]
    for d in plan_obj["days"]:
        lines.append(f"DAY {d['day']}" + (f" ({d['date']})" if d.get("date") else "") + f" - {d['theme']}")
        for s in d["stops"]:
            lines.append(f"  {s['time']} {s['meal'].title()}: {s['venue']['name']} - "
                         + ", ".join(i["name"] for i in s["items"]) + f" (about Rs {s['est_cost']})")
        lines.append("")
    lines.append(f"Estimated food cost per person: Rs {plan_obj['totals']['est_food_cost_per_person']}")
    lines.append(plan_obj.get("disclaimer", DISCLAIMER))
    return "\n".join(lines)
