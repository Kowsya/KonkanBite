"""Travel-time estimates between Goa areas (great-circle distance with a road factor)."""
from __future__ import annotations

import math

from .. import data_loader as data

SPEEDS_KMH = {"scooter": 28.0, "taxi": 25.0, "walking": 4.5, "bus": 18.0}
ROAD_FACTOR = 1.35


def _haversine(a: dict, b: dict) -> float:
    r = 6371.0
    p1, p2 = math.radians(a["lat"]), math.radians(b["lat"])
    dphi = p2 - p1
    dl = math.radians(b["lng"] - a["lng"])
    h = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


def distance_km(from_area: str, to_area: str) -> float | None:
    a, b = data.area_by_id(from_area), data.area_by_id(to_area)
    if not a or not b:
        return None
    return _haversine(a, b) * ROAD_FACTOR


def estimate(from_area: str, to_area: str, mode: str = "scooter") -> dict:
    mode = mode if mode in SPEEDS_KMH else "scooter"
    km = distance_km(from_area, to_area)
    if km is None:
        return {"error": "Unknown area. Use one of: " + ", ".join(a["id"] for a in data.areas())}
    if from_area == to_area:
        minutes, km = 10, 2.0
    else:
        if mode == "walking" and km > 3:
            mode = "scooter"
        minutes = km / SPEEDS_KMH[mode] * 60 + (15 if mode == "bus" else 5)
    minutes = int(5 * round(minutes / 5)) or 5
    return {
        "from": from_area, "to": to_area, "mode": mode, "distance_km": round(km, 1), "minutes": minutes,
        "note": "Estimate only. Traffic in peak season and monsoon roads can add significant time.",
    }
