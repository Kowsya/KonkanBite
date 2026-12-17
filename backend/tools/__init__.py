"""All LangChain tools, grouped by the subagent that uses them."""
from .booking_tools import (cancel_booking, check_availability, create_booking, get_my_bookings,
                            send_itinerary_email)
from .discovery_tools import get_menu, get_opening_hours, search_food_spots, search_goa_web, search_live_goa_places, verify_place
from .food_tools import find_dishes_by_ingredients, get_recipe, search_local_food
from .personalization_tools import get_previous_visits, get_user_preferences, update_user_preferences
from .planning_tools import build_multi_day_itinerary, estimate_travel, evaluate_sustainability
from .verification_tools import validate_booking, verify_diet_match, verify_itinerary

FOOD_TOOLS = [get_recipe, find_dishes_by_ingredients, search_local_food, search_goa_web]
DIET_TOOLS = [get_user_preferences, verify_diet_match, evaluate_sustainability, get_menu]
SCOUT_TOOLS = [search_food_spots, search_live_goa_places, get_menu, verify_place, get_opening_hours]
ITINERARY_TOOLS = [build_multi_day_itinerary, estimate_travel, get_opening_hours, send_itinerary_email]
BOOKING_TOOLS = [check_availability, create_booking, cancel_booking, get_my_bookings]
VERIFIER_TOOLS = [verify_itinerary, verify_diet_match, validate_booking, verify_place]
ORCHESTRATOR_TOOLS = [get_user_preferences, update_user_preferences, get_previous_visits]

ALL_TOOLS = [
    get_recipe, find_dishes_by_ingredients, search_local_food, get_user_preferences, update_user_preferences,
    get_previous_visits, search_food_spots, get_menu, verify_place, get_opening_hours, estimate_travel,
    build_multi_day_itinerary, evaluate_sustainability, check_availability, create_booking,
    search_live_goa_places, search_goa_web, cancel_booking, get_my_bookings, send_itinerary_email, verify_itinerary, verify_diet_match, validate_booking,
]
