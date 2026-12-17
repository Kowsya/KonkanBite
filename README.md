# KonkanBite

**A Multi-Agent AI System for Goa's Culinary Tourism**

KonkanBite is a conversational culinary-tourism prototype that brings Goan food discovery, recipe exploration, dietary-aware trip planning, restaurant discovery and registered-venue booking into one platform. It includes a tourist-facing website and a separate restaurant-owner portal backed by a shared FastAPI application layer and database.

> This is an academic team project and a prototype. It is not a commercial reservation network. Venue information, opening hours, prices and sustainability claims may depend on owner-entered or external data and should be confirmed before travel.

## Project features

- **Goan food discovery:** browse curated Goan dishes, ingredients and recipes.
- **Cook from available ingredients:** explore recipe suggestions using ingredients on hand.
- **Dietary personalisation:** consider dietary preferences, exclusions, allergies, spice level and budget.
- **Restaurant discovery:** distinguish owner-registered platform venues from places discovered through live search.
- **Food itinerary planning:** create one- to seven-day culinary plans with estimated travel between areas.
- **Restaurant booking:** validate registered venues, opening hours, capacity and booking details before creating a reservation; user confirmation is required.
- **Restaurant-owner portal:** owners can register venues, manage venue details and accept or decline booking requests.
- **AI assistant:** a Deep Agents orchestrator delegates tasks to six specialist subagents. Gemini is the primary model provider, with Grok configured as a fallback.
- **Memory with consent:** profile preferences and trip history are stored with user control and deletion support.
- **Model Context Protocol (MCP):** an optional custom, read-only FastMCP server exposes curated Goan food knowledge.

## Architecture at a glance

```text
Tourist Website (port 8000)       Restaurant Owner Portal (port 8001)
             \                           /
              \                         /
                 FastAPI application
                          |
       +------------------+------------------+
       |                  |                  |
   Agent system       Application        Database
 (orchestrator +       services       (SQLite locally;
  6 subagents)       booking, diet,      PostgreSQL
       |             itinerary, etc.)   optional)
       |
  Typed tools, skills, prompts,
  model router, verifier and MCP
```

### Specialist agents

1. **Food recipe agent** – dish information, ingredients and cooking guidance.
2. **Diet sustainability agent** – dietary suitability, exclusions, spice and evidence-based sustainability information.
3. **Food scout agent** – restaurant and place discovery, including the distinction between registered and externally discovered venues.
4. **Itinerary logistics agent** – multi-day food plans and travel estimates.
5. **Booking agent** – availability checks and booking workflows for registered venues.
6. **Verifier agent** – independent checks of plans, dietary constraints, venue claims and booking state.

The orchestrator coordinates these specialists. Deterministic application services enforce important business rules; the language model does not independently write booking records.

## Technology stack

- **Language:** Python
- **Backend/API:** FastAPI, Uvicorn, Pydantic
- **Agent framework:** LangChain Deep Agents, LangGraph
- **Model providers:** Google Gemini and xAI Grok (provider configuration/fallback)
- **Database/ORM:** SQLAlchemy, SQLite; optional PostgreSQL
- **MCP:** FastMCP and LangChain MCP adapters
- **Frontend:** HTML, CSS and JavaScript
- **Testing:** pytest

## Repository structure

```text
KonkanBite/
├── backend/
│   ├── agents/             # Orchestrator, agent factory and MCP client
│   ├── agent_workspace/    # Reusable agent skills
│   ├── api/                # Tourist and owner API routes
│   ├── mcp_server/         # Custom read-only food-data MCP server
│   ├── services/           # Booking, model routing, memory, recipes, etc.
│   ├── tests/              # Automated tests
│   ├── tools/              # Typed tools exposed to agents
│   ├── config.py
│   ├── database.py
│   ├── main.py
│   └── owner_main.py
├── data/                   # Curated Goan dishes, areas and labels
├── docs/                   # Architecture, evaluation and project report
├── frontend/               # Tourist website
├── owner/                  # Restaurant-owner portal
├── prompts/                # Orchestrator and specialist prompts
├── .env.example            # Safe configuration template
├── requirements.txt
└── run.py
```

## Getting started

### 1. Requirements

- Python 3.11 or newer (the project report/repository notes Python 3.12 was used for testing).
- pip.
- API keys for optional live place search and AI model providers.

### 2. Create and activate a virtual environment

**Windows (PowerShell):**

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

**Windows (Command Prompt):**

```bat
python -m venv .venv
.venv\Scripts\activate
```

**macOS/Linux:**

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3. Install dependencies

```bash
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### 4. Configure environment variables

Copy the example file:

```bash
# Windows
copy .env.example .env

# macOS/Linux
cp .env.example .env
```

Open `.env` and add your own credentials. Do not commit `.env`, paste API keys into source code, or share credentials in screenshots.

Configuration can include:

- `SECRET_KEY` – a long, random application secret.
- `GOOGLE_API_KEY` – Google Gemini access.
- `XAI_API_KEY` – Grok access/fallback.
- `SERPER_API_KEY` – live search and place discovery.
- `SMTP_*` – optional email delivery configuration.

The app can run with some integrations unavailable, but live search, model responses and email delivery depend on valid configuration. Email status should be interpreted as reported by the application (`sent`, `failed` or `logged_only`).

### 5. Run the application

```bash
python run.py
```

Open these local addresses:

- Tourist website: <http://127.0.0.1:8000>
- Restaurant-owner portal: <http://127.0.0.1:8001>
- API health endpoint: <http://127.0.0.1:8000/api/health>
- API documentation: <http://127.0.0.1:8000/docs>

The two websites use separate route groups and share the application data layer.

## Run tests

From the project root:

```bash
python -m pytest backend/tests -v
```

The repository's evaluation notes state that external Serper, Gemini, Grok and SMTP calls are mocked in the automated suite. Passing local tests therefore does not establish that live third-party integrations or a production deployment are working.

See [`docs/evaluation.md`](docs/evaluation.md) for the test areas and known evaluation limitations.

## Documentation

- [`docs/architecture.md`](docs/architecture.md) – high-level architecture and service responsibilities.
- [`docs/evaluation.md`](docs/evaluation.md) – automated test coverage and evaluation limitations.
- [`docs/KonkanBite_Project_Report.pdf`](docs/KonkanBite_Project_Report.pdf) – academic project report, including architecture diagrams and application screenshots.

## Current limitations and future work

The project report identifies several areas for further development:

- Execute and publish a fixed benchmark suite and structured human evaluation.
- Expand and periodically review the Goan food, area and venue data.
- Add richer memory such as a reviewed knowledge-graph/vector-store layer.
- Extend MCP capabilities carefully with access control, observability and tests.
- Improve tracing, replay and monitoring for agent runs.
- Evaluate fine-tuning approaches on held-out tasks.

The prototype does not claim production-grade load/security certification, a complete reservation network across Goa, guaranteed live opening hours, or independently verified sustainability claims for venues without evidence.

## Academic project

**Project:** KonkanBite – Multi-Agent AI System for Goa's Culinary Tourism  
**Course:** Agentic AI  
**Programme:** MSc Artificial Intelligence  
**Report date:** October 2026

This is a collaborative academic project. Please refer to the project report and repository history for the implementation details. Individual contributions should be described accurately by each contributor.

## Security and data note

- `.env` and local database files are excluded from version control.
- Never upload API keys, SMTP passwords, JWT/application secrets, user records or real booking data.
- Use `.env.example` only as a template with blank or placeholder values.
- Before public release, review the repository history and rotate any credentials that may previously have been exposed.
