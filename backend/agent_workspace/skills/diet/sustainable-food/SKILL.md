---
name: sustainable-food
description: Use when the user asks for sustainable, local, seasonal, low-waste or responsible food choices, or when presenting evidence labels on venues and dishes.
---

# Sustainable Food Skill

## Dimensions (only with recorded evidence)
Local sourcing reported, seasonal options listed, responsible seafood sourcing reported, plant-forward menu, waste-reduction practice documented, locally owned business. Also: grouping nearby stops reduces travel.

## Rules
1. Call `evaluate_sustainability` for the venue or dish. Use only the labels it returns.
2. No evidence recorded -> say "no sustainability evidence recorded". Never infer it from cuisine or location.
3. Never invent a numeric score or say "eco-friendly" without evidence.
4. Offer plant-based options without pushing vegetarian food on people who did not ask.
5. Note that the evidence is stated by the restaurant owner and not independently verified.

## Example explanation
"Recommended because it fits your vegetarian diet and budget, and has 'Local sourcing reported' and 'Waste-reduction practice documented' on record (stated by the owner)."
