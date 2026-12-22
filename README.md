<h1 align="center">✦ atlas.</h1>

<p align="center"><strong>A travel planner for the second draft.</strong><br>
Start with dates and a budget. Change your mind about day three.</p>

<p align="center">
  <a href="https://atlas-travel-planner.onrender.com/"><strong>Open Atlas ↗</strong></a>
  &nbsp; · &nbsp; <a href="#run-it-locally">Run locally</a>
  &nbsp; · &nbsp; <a href="#inside-the-planner">Architecture</a>
  &nbsp; · &nbsp; <a href="README-DJANGO.md">Deployment guide</a>
</p>

[![Atlas showing a sample five-day trip from Mumbai to Tokyo, with the first evening in Asakusa expanded](docs/tokyo.png)](https://atlas-travel-planner.onrender.com/)

## Five days in Tokyo

Two people, four nights, ₹2,00,000 between them. They want to eat well, spend an evening in Shibuya and get out of the city for a day. Atlas puts a hike on Mount Takao on day three.

Then someone looks at the early train.

> Can we keep the hike, leave after breakfast and move the evening plans to tomorrow?

Type that into the review box and **Approve & finalize** changes to **Revise draft**. Atlas picks up the existing trip, so you can keep working on it without filling out the form again.

Open a day on the map to see how far apart the stops are. Check the group airfare against the budget, look through the hotel cards, or use a quick suggestion like **Slow the pace**. Once the plan feels right, save it as a PDF, download the text or add it to your calendar.

> [!NOTE]
> The [live demo](https://atlas-travel-planner.onrender.com/) runs on Render Free and may take a moment to wake up. Download a copy before you leave. Saved trips disappear when the service spins down, restarts or redeploys.

## Inside the planner

Atlas is a Django app with a LangGraph workflow. The supervisor reads the trip request and picks the specialists it needs. Django streams each step to the browser as it runs.

```mermaid
flowchart LR
    A[Trip details] --> B[Supervisor]
    B --> C[Selected specialists]
    C --> D[Draft itinerary]
    D --> E{Your review}
    E -->|Changes| F[Revise draft]
    F --> E
    E -->|Approve| G[Final itinerary]
    classDef pine fill:#173c32,color:#fffefa,stroke:#173c32
    classDef peach fill:#f8d3aa,color:#173c32,stroke:#dbac76
    class A,G pine
    class E peach
```

| Section | Where the information comes from |
| --- | --- |
| Flights | AviationStack supplies route observations when both airports resolve. Groq estimates fares. Open Google Flights to check bookable prices. |
| Hotels | Tavily finds accommodation pages. Each card links back to its source when available. |
| Weather | OpenWeather supplies current conditions and a short forecast for one city. For a trip months away, this is a snapshot of today’s weather. |
| Budget | Groq estimates costs in Indian rupees using the trip details and specialist results. |
| Map | Atlas matches place names against local data and plots them with Leaflet. Lines connect stops in itinerary order and may differ from actual travel routes. |

The review step is a pause in the workflow. Django saves the trip and LangGraph saves its checkpoint in the same SQLite file. Reopening a draft in the same browser resumes the conversation while the data is available.

<details>
<summary><strong>Where to start reading the code</strong></summary>

- [graph.py](graph.py) defines the order of the agents and the review loop.
- [agents.py](agents.py) contains the prompts and the logic for each specialist.
- [planner/views.py](planner/views.py) streams progress, saves drafts and handles approvals.
- [planner/places.py](planner/places.py) turns itinerary text into map markers.
- [templates/dashboard.html](templates/dashboard.html) and [static/js](static/js) handle the planner interface.

</details>

## Run it locally

Use Python 3.12. From the repository root in PowerShell, create a virtual environment and install the dependencies.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-django.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
```

Open `.env` and set `GROQ_API_KEY`, `TAVILY_API_KEY` and `OPENWEATHER_API_KEY`. Add `AVIATION_STACK_API_KEY` for optional flight lookups. Keep your keys in the local file and leave the [example](.env.example) free of credentials.

```powershell
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py runserver
```

Visit [localhost:8000](http://127.0.0.1:8000/). The first command creates the local SQLite tables. Creating, revising and approving trips uses provider quota.

---

[Live demo](https://atlas-travel-planner.onrender.com/) · [Render Blueprint](render.yaml) · [Storage and rate limits](README-DJANGO.md#planning-limits) · [Map data credits](planner/data/README.md)
