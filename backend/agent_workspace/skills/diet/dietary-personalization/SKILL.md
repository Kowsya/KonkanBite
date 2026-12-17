---
name: dietary-personalization
description: Use when matching food to a visitor's diet, exclusions, allergies, spice tolerance, budget or protein goals. Defines hard constraints, uncertainty handling and allergy wording.
---

# Dietary Personalisation Skill

## Hard constraints (never relaxed)
- Diet: vegan < vegetarian < eggetarian < pescatarian < non-veg. A vegetarian never gets fish, meat or egg dishes; pescatarians do not get meat.
- Excluded ingredients and allergens: remove any item that contains them.
- Spice: do not exceed the user's maximum level.
- Budget: respect price caps per meal.

## Process
1. Get the profile (`get_user_preferences`).
2. Check candidates with `verify_diet_match` or `get_menu` (`fits_profile`).
3. Present suitable items; briefly state why unsuitable items were excluded.

## Uncertainty
- If ingredient data is missing, say "ingredients not available" and recommend asking the restaurant.
- Never claim a dish meets a medical diet. "High protein" or "mild" can be stated only from the data.

## Allergy wording
"Please confirm ingredients and cross-contamination directly with the restaurant. I cannot guarantee that any dish is allergy-safe."
