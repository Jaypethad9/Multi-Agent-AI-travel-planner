# Atlas · AI Travel Planner

**Plan a trip, review it day by day, and refine it before you pack.**

Atlas turns dates, a group budget and travel preferences into an editable itinerary. Watch the agents work, explore stops on a map, and ask for changes before approving your plan.

[Quick start](#quick-start) · [How it works](#how-it-works) · [Render setup](README-DJANGO.md#render-configuration)

## Try a trip

> Mumbai to Singapore for five days, two travelers, ₹100,000 total. Keep mornings relaxed, include hawker centres and gardens, and leave one evening free.

| View | What you can explore |
| --- | --- |
| Itinerary | Expand each day and request changes to the pace or activities. |
| Flights | Compare estimated group fares and open a Google Flights search. |
| Hotels | Browse accommodation cards and follow source links. |
| Weather | Review short-term conditions and packing tips in IST. |
| Budget | Check estimated costs in INR against your group budget. |
| Map | Filter approximate stops by day on a Leaflet map. |

After approval, copy your plan, print it to PDF, or download the itinerary and calendar file.

## How it works

```mermaid
flowchart LR
  A[Trip form] --> B[Supervisor]
  B --> C[Selected specialists]
  C --> D[Itinerary draft]
  D --> E{Review}
  E -->|Revise| F[Feedback]
  F --> D
  E -->|Approve| G[Final plan and exports]
```

Django streams progress to the browser. LangGraph coordinates the agents and saves checkpoints alongside trip history in SQLite. Groq generates recommendations, Tavily supports hotel search, and OpenWeather supplies weather data. Optional AviationStack lookups provide airline context. Fares are estimates. Verify prices, schedules and mapped locations before booking.

## Quick start

Use Python 3.12. From the repository root in PowerShell, run:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-django.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
```

Set `GROQ_API_KEY`, `TAVILY_API_KEY` and `OPENWEATHER_API_KEY` in your local `.env`. Add `AVIATION_STACK_API_KEY` if available. Keep credentials out of Git.

```powershell
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py runserver
```

Open [Atlas locally](http://127.0.0.1:8000/). Generating or revising plans and approving drafts consumes provider quota.

## Hosting

The [Render Blueprint](render.yaml) uses a free Docker service with automatic deploys disabled. See the [deployment guide](README-DJANGO.md) for environment variables and rate limits.

> **Save a copy before leaving.** On Render Free, SQLite history and unfinished drafts disappear when the service spins down, restarts or redeploys. Locally, trips stay in your SQLite file.
