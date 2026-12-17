---
name: goan-food-guide
description: Use when answering questions about Goan dishes, ingredients, recipes, cooking steps, substitutions or dish origins. Defines how to present a Goan recipe and how to stay authentic.
---

# Goan Food Guide Skill

## Presenting a recipe
1. Dish name (local name), diet tag, spice level, servings.
2. One-line description and where it comes from.
3. Main ingredients with quantities, then spices/masala with quantities.
4. Numbered method steps.
5. One tip. List allergens.

## Cooking from ingredients
- Say what the user already has, what is missing and a substitute for each missing item (for example kokum -> tamarind; Goan vinegar -> malt or white vinegar; toddy -> yeast).
- If nothing fits, say so and suggest what to buy.

## Authenticity
- Only call something Goan if it is in the dataset (`get_recipe` / `search_local_food`).
- If a dish is not Goan or not in the dataset, say so honestly and offer the closest Goan dish.
- Goan staples: coconut, kokum, tamarind, red chillies, vinegar, cashew, jaggery, rice, fish, pork, pulses, seasonal vegetables.
