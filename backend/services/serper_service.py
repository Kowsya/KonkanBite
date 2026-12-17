"""Real Goan data from Google, through serper.dev (https://serper.dev).

* places(): restaurants, cafes, shacks ... in Goa, with address, rating, phone, website and map position.
* web_search(): ordinary Google results (recipes, local food guides).

Nothing here invents data. If the key is missing or Serper returns an error, SerperError carries an honest,
user-readable reason that the API and the chat show instead of silently switching to canned data.
"""
from __future__ import annotations

import logging
import threading
import time
from typing import Any
from urllib.parse import quote_plus
from urllib.parse import urlparse

import httpx

from ..config import settings

log = logging.getLogger("konkanbite.serper")
BASE_URL = "https://google.serper.dev"
GOA_BOX = (14.85, 15.82, 73.60, 74.40)  # lat_min, lat_max, lng_min, lng_max

_cache: dict[str, tuple[float, Any]] = {}
_lock = threading.Lock()
_last_error: dict[str, str | None] = {"message": None}


class SerperError(Exception):
    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.message, self.status = message, status


def configured() -> bool:
    return bool(settings.SERPER_API_KEY)


def status() -> dict:
    return {"configured": configured(), "last_error": _last_error["message"]}


def _post(endpoint: str, payload: dict) -> dict:
    if not configured():
        raise SerperError("SERPER_API_KEY is not set. Add it to your .env file to get real Goan places and recipes "
                          "(get a key at https://serper.dev).")
    key = endpoint + "|" + repr(sorted(payload.items()))
    now = time.monotonic()
    with _lock:
        hit = _cache.get(key)
        if hit and now - hit[0] < settings.SERPER_CACHE_SECONDS:
            return hit[1]
    try:
        r = httpx.post(f"{BASE_URL}/{endpoint}", json=payload, timeout=settings.SERPER_TIMEOUT_SECONDS,
                       headers={"X-API-KEY": settings.SERPER_API_KEY, "Content-Type": "application/json"})
    except httpx.HTTPError as exc:
        msg = f"Could not reach Serper ({type(exc).__name__}). Check the internet connection."
        _last_error["message"] = msg
        raise SerperError(msg) from exc
    if r.status_code in (401, 403):
        msg = "Serper rejected the API key (check SERPER_API_KEY in .env)."
    elif r.status_code == 429:
        msg = "Serper rate limit or credits exhausted. Top up credits at serper.dev."
    elif r.status_code >= 400:
        msg = f"Serper returned an error (HTTP {r.status_code})."
    else:
        msg = ""
    if msg:
        _last_error["message"] = msg
        raise SerperError(msg, r.status_code)
    data = r.json()
    _last_error["message"] = None
    with _lock:
        _cache[key] = (now, data)
        if len(_cache) > 400:
            for k in sorted(_cache, key=lambda k: _cache[k][0])[:100]:
                _cache.pop(k, None)
    return data


def _in_goa(p: dict) -> bool:
    lat, lng = p.get("lat"), p.get("lng")
    if isinstance(lat, (int, float)) and isinstance(lng, (int, float)):
        return GOA_BOX[0] <= lat <= GOA_BOX[1] and GOA_BOX[2] <= lng <= GOA_BOX[3]
    return "goa" in (p.get("address") or "").lower()


def _maps_url(p: dict) -> str:
    if p.get("cid"):
        return f"https://www.google.com/maps?cid={p['cid']}"
    return "https://www.google.com/maps/search/?api=1&query=" + quote_plus(f"{p.get('name', '')} {p.get('address', '')}")


def places(query: str, *, num: int = 10, goa_only: bool = True) -> list[dict]:
    """Search Google Places. The query should already mention the area, e.g. 'vegetarian restaurants in Panjim, Goa'."""
    q = query.strip()
    if "goa" not in q.lower():
        q += ", Goa, India"
    data = _post("places", {"q": q, "gl": "in", "hl": "en", "num": max(1, min(20, num))})
    out = []
    for item in data.get("places", []) or []:
        p = {
            "name": item.get("title", ""), "address": item.get("address", ""), "rating": item.get("rating"),
            "rating_count": item.get("ratingCount"), "category": item.get("category") or item.get("type", ""),
            "phone": item.get("phoneNumber", ""), "website": item.get("website", ""), "cid": str(item.get("cid", "") or ""),
            "lat": item.get("latitude"), "lng": item.get("longitude"), "thumbnail": item.get("thumbnailUrl", ""),
            "source": "Google (via Serper)",
        }
        if not p["name"] or (goa_only and not _in_goa(p)):
            continue
        p["maps_url"] = _maps_url(p)
        out.append(p)
    return out


def web_search(query: str, *, num: int = 8) -> dict:
    data = _post("search", {"q": query.strip(), "gl": "in", "hl": "en", "num": max(1, min(10, num))})
    results = []
    for item in data.get("organic", []) or []:
        link = item.get("link", "")
        results.append({"title": item.get("title", ""), "link": link, "snippet": item.get("snippet", ""),
                        "site": urlparse(link).netloc.removeprefix("www.")})
    answer = data.get("answerBox") or {}
    return {"results": results, "answer": answer.get("answer") or answer.get("snippet") or "", "source": "Google (via Serper)"}


# ---- convenience wrappers -------------------------------------------------------------------------------------------
def find_goa_places(*, kind: str = "restaurants", area: str = "", diet: str = "", cuisine: str = "Goan", num: int = 10) -> list[dict]:
    parts = [diet if diet and diet != "none" else "", cuisine, kind]
    where = f"in {area.replace('-', ' ').title()}, Goa" if area else "in Goa"
    return places(" ".join(p for p in parts if p) + " " + where, num=num)


def recipe_sources(ingredients: list[str] | None = None, dish: str = "", num: int = 6) -> dict:
    if dish:
        q = f"{dish} authentic Goan recipe"
    else:
        q = "Goan recipe using " + ", ".join(i.strip() for i in (ingredients or []) if i.strip())
    return web_search(q, num=num)
