# EventPilot — AI-Powered Event Planning Agent

**EventPilot** is a full-stack Python & Streamlit AI event planning application powered by **LangGraph**, **SQLite**, **Plotly**, **Pydantic**, and **ReportLab**. It helps individuals, families, student committees, and corporate organizers plan birthdays, weddings, corporate events, anniversaries, college festivals, and conferences in Indian Rupees (₹).

Designed with a clean separation between UI (`pages/`), multi-agent orchestration (`agents/`), backend business services (`services/`), and persistence (`database/`), EventPilot works out of the box both with live LLM + Google Places APIs and with a transparent, clearly labeled rule-based fallback engine when API keys are not configured.

---

## Key Features

- **6-Agent LangGraph Workflow (`StateGraph` + Conditional Routing)**
  - **Event Manager Agent** — analyzes requirements, classifies event scale and budget tier, defines priorities & risk factors.
  - **Budget Planning Agent** — generates an 8-category INR expense breakdown, identifies major cost drivers, and provides cost-reduction strategies.
  - **Venue Research Agent** — searches venues via Google Places API when configured or provides clearly labeled sample venue archetypes with real Google Maps search links.
  - **Vendor Planning Agent** — recommends catering, decoration, photography, entertainment, and transportation options with suitability explanations.
  - **Schedule Planning Agent** — dynamically builds preparation and event-day run-of-show timelines based on event category, guest count, duration, and requirements.
  - **Review Agent + Conditional Revision Loop** — audits estimated spend vs. total budget, checks for overlapping schedule slots, flags missing logistics, and automatically routes to a Revision Coordinator node if issues are found.
- **Interactive Budget Planner & AI Optimizer**
  - Covers all 8 standard categories (`Venue`, `Catering`, `Decoration`, `Photography`, `Entertainment`, `Transportation`, `Invitations`, `Miscellaneous`).
  - Consistent Indian Rupee formatting (`₹1,50,000`), over-budget warnings, inline editing, 3 interactive Plotly charts (Pie, Category Bar, Budget vs. Estimated Comparison), and one-click **Optimize My Budget**.
- **Trustworthy Venue & Vendor Research**
  - Integrates with Google Places API (New v1) when `GOOGLE_MAPS_API_KEY` is configured.
  - **Zero fabrication guarantee:** Never invents real business names, phone numbers, addresses, ratings, or vendor quotes. Clearly badges `Verified (Google Places API)` vs `Sample Reference (API Not Configured)`.
- **Dynamic Event Schedule & Timeline Visualizer**
  - Interactive `st.data_editor` table, automatic conflict detection, and Plotly timeline bar chart.
- **Context-Aware AI Event Assistant**
  - Ask follow-up questions grounded in the active event's saved budget, guest count, and schedule (e.g. *"How can I organize this event within ₹30,000?"*, *"What if the guest count increases to 100?"*).
- **Professional PDF Event Proposal Export (ReportLab)**
  - Clean, multi-section downloadable PDF with native `₹` rendering (via Unicode TrueType font detection with automatic `INR` fallback), event overview, budget tables, venues/vendors, timeline, AI review notes, and assumptions.
- **SQLite Persistence & Multi-Theme SaaS UI**
  - Full CRUD for saved events, chat history, and app settings across restarts.
  - Three tasteful visual themes: **Light**, **Dark**, and **Neutral Professional**.

---

## Technology Stack

| Layer | Technology |
| :--- | :--- |
| Frontend UI | Streamlit + Custom Scoped CSS |
| Multi-Agent Orchestration | LangGraph (`StateGraph` + conditional edges) |
| LLM Integration | Configurable REST client (`OpenAI`, `Google Gemini`, `Groq`, `OpenAI-compatible`, or `Fallback`) |
| Validation | Pydantic v2 |
| Data & Visualization | Pandas, Plotly |
| External Places Lookup | Google Places API (v1) via `requests` (optional) |
| Database | SQLite3 |
| PDF Generation | ReportLab |
| Configuration & Testing | `python-dotenv`, `pytest` |

---

## Architecture Overview

```mermaid
flowchart LR
    UI["Streamlit UI (app.py + 8 Pages)"] --> SVC["EventService (Backend Facade)"]
    SVC --> DB["SQLite DatabaseManager"]
    SVC --> PDF["ReportLab PDF Service"]
    SVC --> WF["LangGraph EventPilotWorkflow"]

    subgraph LangGraph Multi-Agent Workflow
        EM["Event Manager Agent"] --> BA["Budget Planning Agent"]
        BA --> VA["Venue Research Agent"]
        VA --> VDA["Vendor Planning Agent"]
        VDA --> SA["Schedule Planning Agent"]
        SA --> RA["Review Agent"]
        RA -- "Over Budget / Conflict" --> REV["Revise Plan Node"]
        REV --> RA
        RA -- "Approved" --> DONE["Final Structured Plan"]
    end

    VA --> PL["Google Places Service / Sample Fallback"]
    VDA --> PL
    WF --> LLM["LLM Service (OpenAI / Gemini / Groq / Fallback)"]
```

Because `agents/`, `services/`, `database/`, and `utils/` contain **zero Streamlit imports**, the exact same backend can later be exposed through a FastAPI server with a React frontend without rewriting core AI or database logic.

---

## Project Folder Structure

```text
EventPilot/
├── app.py                      # Streamlit entrypoint & custom SaaS sidebar navigation
├── config.py                   # Environment config & domain constants (UI-independent)
├── requirements.txt            # Python dependencies
├── README.md                   # Documentation
├── .env.example                # Environment variable template
├── .gitignore                  # Protects .env, venv, local SQLite DBs
├── .streamlit/
│   └── config.toml             # Disables duplicate auto-nav & telemetry
├── pages/
│   ├── dashboard.py            # Live KPIs, category & budget charts, recent events
│   ├── create_event.py         # Validated event intake form -> LangGraph workflow
│   ├── ai_planner.py           # Full plan view, Review Agent trace, AI Chat Assistant
│   ├── budget_planner.py       # 8-category INR editor, 3 Plotly charts, AI Optimizer
│   ├── venue_vendor.py         # Venue & vendor research (Google Places / transparent samples)
│   ├── event_schedule.py       # Dynamic schedule generator, timeline chart & editor
│   ├── saved_events.py         # SQLite event manager (open, edit, PDF export, delete)
│   └── settings.py             # Theme switcher, secret-safe API status, DB utilities
├── agents/
│   ├── state.py                # Shared LangGraph EventPlannerState TypedDict
│   ├── event_manager.py        # Event Manager Agent
│   ├── budget_agent.py         # Budget Planning, Rebalancing & Optimization Agent
│   ├── venue_agent.py          # Venue Research Agent
│   ├── vendor_agent.py         # Vendor Planning Agent
│   ├── schedule_agent.py       # Schedule Planning & Conflict Resolution Agent
│   ├── review_agent.py         # Plan Audit & Quality Review Agent
│   └── workflow.py             # Compiled LangGraph StateGraph with conditional loop
├── services/
│   ├── llm_service.py          # Multi-provider LLM HTTP client with graceful fallback
│   ├── places_service.py       # Google Places v1 client + non-fabricated sample fallback
│   ├── pdf_service.py          # ReportLab PDF proposal builder with INR support
│   └── event_service.py        # Application service facade + context-aware AI assistant
├── database/
│   ├── schema.sql              # SQLite schema (events, chat_messages, app_settings)
│   └── db.py                   # DatabaseManager CRUD + live dashboard analytics
├── utils/
│   ├── validators.py           # Pydantic v2 input/budget/schedule validators
│   ├── currency.py             # Indian Rupee (₹) Indian-numbering formatter
│   ├── helpers.py              # Time parsing, conflict detection, JSON extraction
│   └── ui_theme.py             # Light, Dark & Neutral Professional SaaS theme engine
├── assets/
│   └── logo.svg                # Brand icon
└── tests/
    ├── test_budget.py          # Budget math, INR formatting, optimization tests
    ├── test_database.py        # SQLite CRUD & persistence across restarts tests
    ├── test_validators.py      # Input & schedule validation + conflict detection tests
    └── test_workflow_and_pdf.py# End-to-end LangGraph, Chat & PDF export tests
```

---

## Application Screenshots

> Capture screenshots of your local run and place them in `assets/screenshots/` to showcase them on GitHub:
>
> - **Dashboard (Light / Dark / Neutral Professional Themes):** `assets/screenshots/dashboard.png`
> - **AI Event Planner & LangGraph Agent Trace:** `assets/screenshots/ai_planner.png`
> - **Budget Planner & Plotly Analytics:** `assets/screenshots/budget_planner.png`
> - **Event Schedule & Timeline View:** `assets/screenshots/schedule.png`
> - **Generated PDF Event Proposal:** `assets/screenshots/pdf_proposal.png`

---

## Installation & Execution (Windows)

### 1. Create and Activate a Virtual Environment

```powershell
python -m venv venv
venv\Scripts\activate
```

### 2. Install Dependencies

```powershell
pip install -r requirements.txt
```

### 3. Configure Environment Variables (Free & Optional APIs)

EventPilot works out of the box with **100% Free, Zero-Key APIs**:
- **OpenStreetMap (Nominatim + Overpass API)** — live local venue and vendor lookup (`PLACES_PROVIDER=auto` or `openstreetmap`, no API key required).
- **Open-Meteo Weather API** — live 15-day event-date weather forecasts & outdoor risk advisories (`ENABLE_WEATHER_API=true`, no API key required).

To enable live AI reasoning with a **Free-Tier LLM API** (no credit card required), copy `.env.example` to `.env`:

```powershell
copy .env.example .env
```

Choose any free or paid provider in `.env`:

```ini
# Option 1: Google Gemini Free Tier (https://aistudio.google.com/apikey)
LLM_PROVIDER=gemini
GEMINI_API_KEY=your_free_gemini_key

# Option 2: Groq Free Tier - Fast Llama 3.3 (https://console.groq.com/keys)
# LLM_PROVIDER=groq
# GROQ_API_KEY=your_free_groq_key

# Option 3: OpenRouter Free Models (https://openrouter.ai/keys)
# LLM_PROVIDER=openrouter
# OPENROUTER_API_KEY=your_free_openrouter_key
# LLM_MODEL=meta-llama/llama-3.3-70b-instruct:free

# Option 4: Hugging Face Inference Router Free Tier (https://huggingface.co/settings/tokens)
# LLM_PROVIDER=huggingface
# HUGGINGFACE_API_KEY=your_free_hf_token

# Option 5: Ollama 100% Free Local LLM (no key needed)
# LLM_PROVIDER=ollama
# OLLAMA_BASE_URL=http://localhost:11434/v1

# Option 6: OpenAI + Optional Google Places API
# LLM_PROVIDER=openai
# OPENAI_API_KEY=your_openai_api_key
# GOOGLE_MAPS_API_KEY=your_google_maps_api_key
```

> **Running offline / without keys:** EventPilot never crashes when API keys are omitted or when offline. It automatically uses free OpenStreetMap + Open-Meteo when online, and clearly indicates **Rule-Based Fallback Mode** and **Sample Reference Mode** whenever external APIs are unavailable.

### 4. Run the Application

```powershell
streamlit run app.py
```

Open the local URL displayed in the terminal (typically `http://localhost:8501`).

### 5. Run Automated Tests

```powershell
pytest -v
```

---

## Example Event Workflow

1. Open **Create New Event** and enter:
   - Event Name: *Aarav's 25th Birthday Celebration*
   - Category: *Birthday* | Location: *Pune, Maharashtra* | Guests: *60* | Budget: *₹75,000*
   - Style: *Modern* | Venue Preference: *Indoor* | Duration: *5 hours*
2. Click **Generate My Event Plan**. Watch all 6 LangGraph agents execute in sequence (`Event Manager` → `Budget` → `Venue` → `Vendor` → `Schedule` → `Review`).
3. Review the executive brief, audit report, and execution trace on **AI Event Planner**.
4. Ask the **AI Chat Assistant**: *"What if the guest count increases to 100?"* or *"How can I organize this event within ₹50,000?"*.
5. Open **Budget Planner** to adjust category estimates and click **Optimize My Budget** to compare and apply cost savings.
6. Refine timings in **Event Schedule** and export a polished proposal via **Download PDF**.
7. Restart Streamlit and visit **My Saved Events** or **Dashboard** to confirm all plans remain saved in SQLite.

---

## Known Limitations

- Venue and vendor date availability and real-time pricing are not verified automatically; users must confirm quotes and dates directly with venues/vendors.
- No live booking, ticketing, or payment gateway integration in v1.
- Live external venue/vendor results require a valid `GOOGLE_MAPS_API_KEY` with Places API (New) enabled; without it, clearly labeled sample archetypes and Google Maps search links are shown.

---

## Future Enhancements

- FastAPI REST backend + React/Next.js frontend reusing the existing `agents/`, `services/`, and `database/` modules.
- Multi-user authentication and collaborative event sharing.
- Guest RSVP tracking, seating chart builder, and vendor quote comparison table.
- Automated WhatsApp/Email invitation dispatch and checklist reminders.

---

## GitHub Setup Instructions

1. Ensure `.env` and local `data/*.db` files are ignored (already listed in `.gitignore`).
2. Verify no secrets are staged:
   ```powershell
   git status
   ```
3. Initialize and push to GitHub:
   ```powershell
   git init
   git add .
   git commit -m "Initial commit: EventPilot AI-Powered Event Planning Agent"
   git branch -M main
   git remote add origin https://github.com/<your-username>/EventPilot.git
   git push -u origin main
   ```
