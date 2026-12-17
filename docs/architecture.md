# KonkanBite architecture

```
Tourist website (frontend/, port 8000)        Owner website (owner/, port 8001)
        |                                              |
        +--------------- FastAPI backend --------------+   (backend/main.py creates one app per site)
                                |
        +-----------+-----------+------------+-------------+
        | SQLite/   | Serper    | Gemini ->  | SMTP        |
        | Postgres  | (Google)  | Grok       | (email+PDF) |
        +-----------+-----------+------------+-------------+
```

* **One database, two websites.** Owners register places (`venues` table); visitors book them (`bookings`). A booking made on the visitor site is visible on the owner site at once.
* **Venues** are rows in the database, registered by owners. Nothing is hard-coded. `services/venue_store.py` converts rows to the dicts used by the planner and agents.
* **Real data.** `services/serper_service.py` calls serper.dev (`/places`, `/search`). It is used by the Live Goa places tab, the cook-from-ingredients page, the owner "find my place" lookup, the planner (for meals no registered venue can fill) and the AI agents' `search_live_goa_places` / `search_goa_web` tools.
* **AI.** A Deep Agents orchestrator with six sub-agents. `services/model_router.py` tries each Gemini model name, then Grok. If no model works, `services/live_assistant.py` answers from Serper results and the recipe database. The real error is shown in the chat notice and at `/api/health`.
* **Bookings.** `services/booking_service.py` validates opening hours, closed days and seats per hour, is idempotent, and queues emails only after the database commit.
* **Email.** `services/email_service.py` is an outbox with retry. Each booking email attaches a PDF made by `services/pdf_service.py`. Status is truthful: sent, failed (with the reason), or logged_only when SMTP is not configured.
* **Data files** (`data/*.json`): 21 Goan dishes with recipes, 24 areas with coordinates, sustainability labels.
