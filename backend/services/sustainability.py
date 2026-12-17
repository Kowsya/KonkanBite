"""Evidence-based sustainability labels. A label appears ONLY if a recorded evidence entry exists.
No numeric score is invented; scoring is a later enhancement once a methodology is defined."""
from __future__ import annotations

from .. import data_loader as data


def venue_labels(venue: dict) -> list[dict]:
    names = data.sustainability_labels()
    out = []
    for e in venue.get("sustainability", []):
        out.append({
            "criterion": e["criterion"],
            "label": names.get(e["criterion"], e["criterion"].replace("_", " ").title()),
            "evidence": e["evidence"],
            "source": e["source"],
            "verified": bool(e.get("verified", False)),
        })
    return out


def evaluate(venue_id: str | None = None, dish_id: str | None = None) -> dict:
    if venue_id:
        venue = data.venue_by_id(venue_id)
        if not venue:
            return {"error": f"Unknown venue '{venue_id}'."}
        labels = venue_labels(venue)
        return {
            "venue_id": venue_id, "name": venue["name"], "labels": labels,
            "summary": ("Evidence recorded for: " + ", ".join(l["label"] for l in labels)) if labels
            else "No sustainability evidence recorded; do not claim this venue is sustainable.",
            "caveat": "Evidence is stated by the restaurant owner and not independently verified.",
        }
    if dish_id:
        dish = data.dish_by_id(dish_id)
        if not dish:
            return {"error": f"Unknown dish '{dish_id}'."}
        return {
            "dish_id": dish_id, "name": dish["name"], "notes": dish.get("sustainability", []),
            "basis": "General ingredient knowledge, not venue-specific evidence.",
        }
    return {"error": "Provide venue_id or dish_id."}
