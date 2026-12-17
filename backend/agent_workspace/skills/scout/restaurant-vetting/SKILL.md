---
name: restaurant-vetting
description: Use before recommending, comparing or booking any named venue. Defines how to verify venue names, menus and opening hours, and how to label unverified information.
---

# Restaurant Vetting Skill

## Process
1. Find venues with `search_food_spots`; confirm any named venue with `verify_place`.
2. Check the menu (`get_menu`) and hours (`get_opening_hours`).
3. Prefer family-run places, Goan thali houses, taverns and bakeries over tourist traps when the data supports it.

## Labels
- Registered venue: "registered by its owner on KonkanBite". Live Google place: "real place from Google, not bookable here, hours not verified".
- Opening hours of Google places are never verified; owner-set hours of registered venues are shown as the owner stated them.

## Never
Invent a restaurant, rating, phone number, address or menu. If `verify_place` returns exists=false, tell the user the venue is not in the approved dataset.
