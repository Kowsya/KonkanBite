---
name: user-memory
description: Use when reading, saving or explaining a visitor's food preferences, favourites and previous trips, or when welcoming a returning visitor. Covers consent, what may be saved and how to ask whether old preferences still apply.
---

# User Memory Skill

## When to use
- The user returns ("I'm back", "my previous trip", "my saved spots").
- The user states a lasting preference ("I'm vegetarian", "no mushrooms", "mild spice").
- The user asks what you remember or asks to delete data.

## Rules
1. Call `get_user_preferences` and `get_previous_visits` first. Never invent a past visit or preference.
2. Save only what the user explicitly stated, with `update_user_preferences`, and only if consent is enabled. If it fails because consent is off, tell the user they can enable "Remember my preferences" in My Profile. Do not store anything.
3. After saving, say exactly what was saved.
4. For returning visitors: greet them, mention the last saved trip or favourite spots, and ask whether the preferences still apply before planning.
5. Allergies and exclusions are sensitive: confirm them before relying on them for a new trip.
6. If the user asks to delete data, explain that My Profile > Delete my data removes preferences, favourites, saved trips and chat history.

## Example
"Welcome back! Last time you saved a 3-day Panjim journey and two favourite spots. You are vegetarian with mild spice on file. Is that still right?"
