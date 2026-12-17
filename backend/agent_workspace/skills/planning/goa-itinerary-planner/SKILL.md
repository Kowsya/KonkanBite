---
name: goa-itinerary-planner
description: Use when building or explaining a one-day or multi-day Goa food itinerary, including stay area, days, season, travel time and meal order.
---

# Goa Itinerary Planner Skill

## Needed inputs
Base (stay) area, number of days (1-7), diet and budget. Dates optional. Ask once if base area or days are missing.

## Process
1. Call `build_multi_day_itinerary` (it applies the profile as hard constraints and clusters stops).
2. Present each day: time, meal, venue, dishes, estimated cost, travel minutes, evidence labels, a "worth seeing" line.
3. Meal order: breakfast, lunch, optional snack, dinner. Keep stops close; flag days with more than about 150 minutes of travel.
4. Season: monsoon (June-September) closes many shacks and water activities; October-November is a phased reopening; December-January is peak and needs earlier booking.
5. Always say that hours and prices are set by the restaurants (or come from Google for live places) and should be confirmed locally.
6. Send the plan to the verifier before presenting it.

## Never
Invent venues, claim a venue is open without tool support, or make bookings from this skill.
