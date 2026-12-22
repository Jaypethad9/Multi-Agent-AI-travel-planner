# Atlas setup

Use Python 3.12. In a virtual environment install the Django dependencies with
`python -m pip install -r requirements-django.txt`. Copy .env.example to .env only if .env does not
already exist. Supply Groq, Tavily and OpenWeather keys. DATABASE_URL is ignored.

Groq provides estimated fares and recommendations. With AVIATION_STACK_API_KEY,
the agent makes at most one direct AviationStack /v1/flights request when both
airports resolve to single codes. Use explicit codes such as BOM and GOI for
ambiguous cities. Missing keys, empty data or failed lookups still allow estimates.
Observed carriers do not establish bookable prices or future availability.

Run `python manage.py migrate` and `python manage.py runserver` for
local use. Open http://127.0.0.1:8000/. The planner fetches current conditions and forecasts concurrently from OpenWeather. Tavily and the underlying provider APIs require network access.

## Storage

Django and LangGraph share db.sqlite3 or the absolute path in SQLITE_PATH.
Back up the file before upgrades using SQLite's backup interface. Existing plan
rows remain, but earlier PostgreSQL checkpoints are not imported. Start a fresh
request for drafts that relied on those checkpoints. The container excludes
local plans, environment files and virtual environments.

## Render configuration

The Blueprint runs one Free Docker service with automatic deploys disabled.
SQLite uses /tmp/db.sqlite3 and migrations run on startup. Spin-down, restarts
and redeploys erase saved trips, sessions and pending approvals. Export trips
before leaving. Local runs still use db.sqlite3 by default.

Set Groq, Tavily and OpenWeather secrets in Render. Supply an AviationStack
key for live flight lookups. Keep the generated Django secret stable.
Production trusts the Render HTTPS proxy and redirects HTTP except /health/.
HSTS lasts one hour. Do not expose Gunicorn directly to untrusted traffic.

## Planning limits

PLANNER_BROWSER_LIMIT defaults to 6 and PLANNER_SERVICE_LIMIT to 20 per
rolling hour. Both must be positive integers with browser <= service.
New plans, revisions and approvals each count once, including failed runs.
Each action can make multiple provider calls. Reading trips is unrestricted.
HTTP 429 includes Retry-After in seconds.

The browser limit uses the signed history cookie. Clearing cookies resets
that identity. The service limit spans all visitors in one Gunicorn worker.
Counters reset on worker restart. Keep one worker or move the counters to
shared storage. For strict quotas set provider limits or restrict access
before sharing publicly.
