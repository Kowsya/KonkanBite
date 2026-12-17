# KonkanBite: Evaluation

Run the automated suite: `python -m pytest backend/tests -v` (no API keys, SMTP or internet needed; Serper and SMTP are mocked).

| Area | How it is checked | Test |
|---|---|---|
| Diet constraints | A vegetarian 4-day plan has no meat/fish/egg and respects spice <= 2 | `test_vegetarian_never_gets_meat` |
| Allergy and budget | Cashew-allergic vegan plan under Rs 300 excludes cashew dishes | `test_allergy_and_budget` |
| Grounding | Tampered plans (fake venue, off-menu dish) FAIL the verifier | `test_verifier_catches_tampering` |
| Booking | Confirmation required, idempotent double click, validation, capacity, ownership | `test_booking_lifecycle_and_owner_site` |
| Booking reaches the owner | A tourist booking appears on the owner site, only for that venue's owner; accept/decline updates the tourist | `test_booking_lifecycle_and_owner_site` |
| Owner registration | A new owner registers a place and it is immediately in the booking list | `test_owner_registration_and_booking_picker` |
| Two websites | Owner API is not exposed on the visitor site and vice versa | `test_sites_are_separate` |
| PDF by email | Booking email to the visitor has a PDF attached; owner email has none | `test_pdf_is_attached_and_status_is_truthful` |
| Email honesty | No SMTP: `logged_only`, never `sent`; SMTP error: `failed` with the reason | `test_smtp_failure_is_reported_and_retried` |
| Real Goan data | Serper places are filtered to Goa; errors are explained; chat and cook page use live data | `test_serper_*`, `test_live_places_and_cook_endpoints_use_serper`, `test_chat_uses_real_data_when_ai_is_down` |
| Model fallback | Wrong model name tries the next name; quota on all providers falls back to live data with the real error shown | `test_wrong_model_name_tries_next_model`, `test_router_*` |
| Migration | An old database is upgraded in place (table renamed, columns added) | `test_old_database_is_migrated` |
| Wording | The old placeholder word appears nowhere in the project | `test_no_placeholder_wording_anywhere_in_the_project` |
| Memory, privacy | Consent, deletion, users cannot read each other's data | several |

## Not verified here
Calls to Serper, Gemini, Grok and a real SMTP server were not possible while building (no keys, no internet). They are covered by mocks. After adding your keys, run `python -m backend.email_check you@example.com` and open `/api/health` to confirm each service.
