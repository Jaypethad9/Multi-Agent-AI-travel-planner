import ast
import asyncio
import json
import re
import logging
from typing import Any

from groq import APIConnectionError

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langgraph.types import interrupt

from aviation import airport_code, route_airlines
from config import get_llm
from mcp_client import weather_snapshot, tavily_search
from state import TravelState

llm = get_llm()

def _clip(value, limit: int) -> str:
    """Shorten long text so prompts stay under Groq's free-tier token limit."""
    text = str(value if value is not None else "")
    if len(text) <= limit:
        return text
    return text[:limit] + "\n...[truncated]"

def _parse_maybe(value):
    """Unwrap strings that are JSON or Python-repr of lists/dicts (MCP envelopes often are)."""
    for _ in range(4):  # may be double-encoded
        if not isinstance(value, str):
            return value
        text = value.strip()
        if not text or text[0] not in '[{"':
            return value
        try:
            value = json.loads(text)
            continue
        except ValueError:
            pass
        try:
            value = ast.literal_eval(text)
            continue
        except (ValueError, SyntaxError):
            return value
    return value


def _mcp_payload(value):
    """Return the real data inside an MCP adapter result (str, dict or list of blocks)."""
    value = _parse_maybe(value)
    if isinstance(value, tuple) and value:  # (content, artifact)
        value = value[0]
    if isinstance(value, list):
        items = []
        for item in value:
            if isinstance(item, dict) and item.get("type") == "text" and "text" in item:
                item = item["text"]
            items.append(_mcp_payload(item))
        return items[0] if len(items) == 1 else items
    return value


def _flatten(text, limit):
    """Collapse markdown headings/newlines in a snippet into one readable sentence."""
    text = re.sub(r"\\n|\n", " ", str(text or ""))
    text = re.sub(r"#+\s*", "", text)
    text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0] + "…"


def _format_search(payload, max_results=5, snippet=320) -> str:
    """Tavily results -> markdown bullets (title link + short snippet)."""
    if not isinstance(payload, dict) or "results" not in payload:
        return ""
    lines = []
    if payload.get("answer"):
        lines += [_flatten(payload["answer"], 500), ""]
    for item in (payload.get("results") or [])[:max_results]:
        title = _flatten(item.get("title") or "Result", 90)
        url = item.get("url", "")
        head = f"[{title}]({url})" if url.startswith("http") else title
        lines.append(f"- **{head}** — {_flatten(item.get('content'), snippet)}")
    return "\n".join(lines)


def _clean_mcp_result(value) -> str:
    """Turn MCP adapter envelopes into readable markdown before sending to the UI/LLM."""
    payload = _mcp_payload(value)
    if isinstance(payload, list):
        return "\n\n".join(p for p in (_clean_mcp_result(i) for i in payload) if p)
    if isinstance(payload, dict):
        search = _format_search(payload)
        if search:
            return search
        return "\n".join(f"- **{str(k).replace('_', ' ').title()}:** {v}" for k, v in payload.items())
    return str(payload)


def _format_weather(current, fc) -> str:
    """OpenWeather data -> markdown summary + forecast table."""
    cur, fc = _mcp_payload(current), _mcp_payload(fc)
    out = []
    if isinstance(cur, dict) and "temperature_c" in cur:
        out.append(
            f"**{cur.get('city', 'Destination')} right now:** {cur['temperature_c']}°C "
            f"(feels like {cur.get('feels_like_c', '–')}°C), {cur.get('condition', '')}"
        )
        out.append("")
        out.append(f"- Humidity: {cur.get('humidity', '–')}%")
        out.append(f"- Wind: {cur.get('wind_speed', '–')} m/s")
    else:
        out.append("Current weather unavailable.")
    if isinstance(fc, dict) and fc.get("forecast"):
        out += ["", "**Next forecast slots (UTC)**", "", "| Time | Temp | Conditions |", "|---|---|---|"]
        for f in fc["forecast"]:
            out.append(f"| {f.get('datetime', '')} | {f.get('temperature', '')}°C | {f.get('weather', '')} |")
    return "\n".join(out)


def connection_diagnostic(error):
    """Keep exception types and OS codes without logging URLs, prompts or keys."""
    causes = []
    while error is not None and len(causes) < 8:
        code = getattr(error, "winerror", None) or getattr(error, "errno", None)
        causes.append(type(error).__name__ + (f"({code})" if isinstance(code, int) else ""))
        error = error.__cause__ or error.__context__
    return " -> ".join(causes)


def _llm_text(system: str, prompt: str) -> str:
    if "flight" in prompt.lower() or "itinerary" in system.lower():
        system += (" Preserve provided airport codes. Keep airfare estimates clearly labeled. "
                   "Do not invent airlines, flight numbers, schedules, baggage rules or published prices.")
    messages = [SystemMessage(content=system), HumanMessage(content=prompt)]
    full_text = ""

    # If the model stops because it ran out of output tokens, ask it to
    # continue, so the answer is never left half written.
    for part in range(3):
        try:
            response = llm.invoke(messages)
        except APIConnectionError as exc:
            logging.getLogger(__name__).warning("Groq transport failure: %s", connection_diagnostic(exc))
            raise
        full_text += response.content or ""

        finish_reason = (response.response_metadata or {}).get("finish_reason")
        if finish_reason != "length":
            break

        messages = [
            SystemMessage(content=system),
            HumanMessage(content=prompt),
            AIMessage(content=full_text),
            HumanMessage(
                content=(
                    "Your reply was cut off. Continue exactly where you stopped. "
                    "Do not repeat anything and do not add an introduction."
                )
            ),
        ]

    return full_text


def _json_from_llm(text: str) -> dict:

    start = text.index("{")
    end = text.rindex("}") + 1

    json_text = text[start:end]


    return json.loads(json_text)


# with guardrail
def supervisor_agent(state: TravelState):
    query = state["user_query"]
    traveler_context = state.get("traveler_context", {"home_country": "India", "home_currency": "INR", "timezone": "Asia/Kolkata", "default_origin": "India"})
            
    # INPUT GUARDRAIL
    guardrail_prompt = f"""
    Determine whether the following request is a valid travel planning request.

    Return only JSON in this format:

    {{
        "allowed": true,
        "reason": ""
    }}

    Traveller context (apply these defaults unless the user explicitly overrides them):
    {traveler_context}

    User request:
    {query}
    """

    guardrail_raw = _llm_text(
        "You are an input validation guardrail. Return strict JSON only.",
        guardrail_prompt,
    )


    guardrail_result = _json_from_llm(guardrail_raw)


    if not guardrail_result.get("allowed", False):
        reason = guardrail_result.get(
            "reason",
            "Request rejected by input guardrail."
        )

        return {
            "selected_agents": [],
            "trip_constraints": {},
            "supervisor_reasoning": reason,
            "final_response": reason,
            "messages": [
                AIMessage(content=f"Guardrail blocked request: {reason}")
            ],
            "llm_calls": state.get("llm_calls", 0) + 1,
        }


    # supervisor logic is starting from here:

    prompt = f"""
You are the supervisor of a real-world multi-agent travel planning system.

Decide which specialist agents are needed for this user request.

Available agents:
- flight_agent: use when flights, airports, airlines, routes, or airfare guidance are needed
- hotel_agent: use when hotels, stays, neighborhoods, or accommodation are needed
- weather_agent: use when weather, climate, season, packing, or forecast is useful
- budget_agent: use when budget, affordability, cost, or price constraints are mentioned
- itinerary_agent: almost always needed to produce the travel plan

Keep destination as requested. For weather_city, give one real city where the
traveler will first stay, even for a whole country, island or multi-city trip.
Use its English city name and ISO two-letter country code, e.g. Tokyo,JP.
Exclude airport codes, regions, dates and commentary from weather_city.

Return only JSON with this schema:
{{
  "selected_agents": ["flight_agent", "hotel_agent", "weather_agent", "budget_agent", "itinerary_agent"],
  "trip_constraints": {{
    "destination": "",
    "weather_city": "",
    "origin": "India (ask for the departure city only if needed)",
    "duration": "",
    "budget": "",
    "travel_style": "",
    "special_preferences": []
  }},
  "reasoning": ""
}}

User request:
{query}
"""

 
    raw = _llm_text(
        "You route work to specialist agents. Return strict JSON only.",
        prompt,
    )


    parsed = _json_from_llm(raw)
   
    #parsed = json.loads(raw)
    
    
    
    selected = parsed["selected_agents"]    

    return {
        "selected_agents": selected,
        "trip_constraints": parsed["trip_constraints"],
        "supervisor_reasoning": parsed.get("reasoning", ""),
        "messages": [AIMessage(content="Supervisor created the agent plan.")],
        "llm_calls": state.get("llm_calls", 0) + 1,
    }


def _flight_summary(origin, destination, carriers, estimates):
    lines = [
        f"**{origin or 'Departure to confirm'} → {destination or 'Arrival to confirm'}**",
        ("Carriers in matching AviationStack records: " + ", ".join(carriers))
        if carriers else "No matching carrier data available. Check airlines for this route.",
        "Estimated fares only. AI estimates per adult in economy. No live prices or seat availability checked.",
    ]
    for field, label, unit in (("one_way", "One-way", "INR"), ("round_trip", "Round-trip", "INR"),
                               ("minutes", "Estimated journey time", "minutes")):
        pair = estimates.get(field)
        if (isinstance(pair, list) and len(pair) == 2
                and all(type(n) is int for n in pair)
                and 0 < pair[0] <= pair[1] <= (4320 if field == "minutes" else 10000000)):
            low, high = pair
            value = f"INR {low:,}–{high:,}" if unit == "INR" else f"{low}–{high} minutes"
            lines.append(f"- {label}: {value}")
        elif unit == "INR":
            lines.append(f"- {label}: estimate unavailable")
    tips = {
        "time": "Prioritize nonstop options if available to maximize time at your destination.",
        "cost": "Compare nearby dates and include baggage and airport transfers in the total.",
        "connections": "Compare total journey times and prefer protected connections on one ticket.",
    }
    lines.append(tips.get(str(estimates.get("priority")), "Compare total fares including baggage and transfers."))
    lines.append("Confirm schedules, baggage rules and final prices with the airline before booking.")
    return "\n\n".join(lines)


def flight_agent(state: TravelState):
    constraints = state["trip_constraints"]
    origin = airport_code(constraints.get("origin"))
    destination = airport_code(constraints.get("destination"))
    carriers = route_airlines(origin, destination)
    prompt = f"""
Trip request: {state['user_query']}
Constraints: {constraints}
Airport hints: {origin} to {destination}.
Carriers in route records: {json.dumps(carriers)}. These records do not supply fares.
Estimate economy fares in INR per adult one-way and round-trip, and typical
one-way journey duration in minutes. Use integer [low, high] pairs, or null
where the route is unclear. Choose a priority: time, cost or connections.
Return just JSON with keys one_way, round_trip, minutes, priority.
"""
    estimates = {}
    try:
        raw = _llm_text("You are a flight planning specialist. Return only JSON.", prompt)
        parsed = _json_from_llm(raw)
        if isinstance(parsed, dict):
            estimates = parsed
    except (APIConnectionError, ValueError):
        logging.getLogger(__name__).warning("Flight estimates unavailable")

    return {
        "flight_results": _flight_summary(origin or constraints.get("origin"),
                                          destination or constraints.get("destination"),
                                          carriers, estimates),
        "messages": [AIMessage(content="Flight agent completed.")],
        "llm_calls": state.get("llm_calls", 0) + 1,
    }


def _hotel_cards(result):
    """Keep individual search records alongside the text used by the other agents."""
    payload = _mcp_payload(result)
    cards = []
    seen = set()
    for block in payload if isinstance(payload, list) else [payload]:
        if not isinstance(block, dict):
            continue
        rows = block.get("results", [block])
        if not isinstance(rows, list):
            continue
        for row in rows:
            if not isinstance(row, dict) or not row.get("title"):
                continue
            url = str(row.get("url") or "").strip()
            title = _flatten(row["title"], 110)
            key = url or title.casefold()
            if key in seen:
                continue
            seen.add(key)
            card = {"title": title, "url": url,
                    "description": _flatten(row.get("content") or row.get("description"), 320)}
            for field in ("location", "rating", "price_per_night", "amenities"):
                value = row.get(field)
                if isinstance(value, list):
                    value = ", ".join(str(item) for item in value[:5])
                if isinstance(value, (str, int, float)) and value:
                    card[field] = _flatten(value, 110)
            cards.append(card)
            if len(cards) == 5:
                return cards
    return cards


def hotel_agent(state: TravelState):
    query = ("Recommend individual hotels matching this trip with property names, "
             "neighborhoods, amenities and indicative nightly prices if listed: "
             + state["user_query"])
    try:
        result = asyncio.run(asyncio.wait_for(tavily_search(query), timeout=15))
        cards = _hotel_cards(result)
    except Exception as exc:
        logging.getLogger(__name__).warning("Hotel search failed: %s", type(exc).__name__)
        result, cards = "Hotel search unavailable. Verify accommodation separately.", []
    return {
        "hotel_cards": cards,
        "hotel_results": _clip(_clean_mcp_result(result), 4000) or "No accommodation results found.",
        "messages": [AIMessage(content="Hotel agent completed.")],
    }


def weather_location(constraints):
    from planner.places import CITY_BY_CODE

    raw = constraints.get("weather_city") or constraints.get("destination") or ""
    if not isinstance(raw, str):
        return ""
    parts = re.sub(r"\([^)]*\)", "", raw).split(",")
    city = re.split(r"\s*(?:→|->|/|;|\n)\s*", parts[0])[0].strip()
    if not city:
        return ""
    city = CITY_BY_CODE.get(city.casefold(), city)
    defaults = {"japan": "Tokyo,JP", "bali": "Denpasar,ID", "maldives": "Male,MV",
                "thailand": "Bangkok,TH", "singapore": "Singapore,SG"}
    if city.casefold() in defaults:
        return defaults[city.casefold()]
    if len(parts) == 2 and re.fullmatch("[a-zA-Z]{2}", parts[1].strip()):
        return f"{city},{parts[1].strip().upper()}"
    return city


def weather_agent(state: TravelState):
    city = weather_location(state["trip_constraints"])
    current, forecast = asyncio.run(weather_snapshot(city))
    result = _format_weather(current, forecast)
    if not forecast or not forecast.get("forecast"):
        result += "\nForecast unavailable."
        if not current:
            result = f"Weather unavailable for {city or 'this destination'}. Try a specific city name."
    elif not current:
        result = f"Forecast for {city} (current conditions unavailable)\n" + result

    return {
        "weather_results": result,
        "messages": [AIMessage(content="Weather agent completed.")],
    }


def budget_agent(state: TravelState):


    prompt = f"""
Analyze whether this trip plan is realistic for the user's budget.

User request:
{state['user_query']}

Constraints:
{state.get('trip_constraints', {})}

Flight results:
{_clip(state.get('flight_results', ''), 2500)}

Hotel results:
{_clip(state.get('hotel_results', ''), 3500)}

Weather results:
{_clip(state.get('weather_results', ''), 1500)}

Return a concise budget assessment for an Indian traveller. Use INR (₹) throughout, never USD. Include approximate INR ranges and note that actual prices vary by dates and departure city. Return:
1. estimated cost categories
2. risk areas
3. money-saving suggestions
4. whether the plan seems feasible
"""

    try:
        result = _llm_text(
            "You are a practical travel budget analyst.",
            prompt,
        )
    except APIConnectionError:
        result = (
            "Budget analysis unavailable due to a connection problem. "
            "Trip affordability is unverified. Check transport, lodging, meals "
            "and activity costs against your budget before booking."
        )


    return {
        "budget_results": result,
        "messages": [AIMessage(content="Budget agent completed.")],
        "llm_calls": state.get("llm_calls", 0) + 1,
    }


def itinerary_agent(state: TravelState):


    prompt = f"""
Create a clear draft travel itinerary.

The traveller is based in India. Use IST (Asia/Kolkata) for times, INR (₹) for all costs, and Indian departure airports/entry considerations. Never present USD unless you also convert it to INR; prefer INR only.

User request:
{state['user_query']}

Trip constraints:
{state.get('trip_constraints', {})}

Flight results:
{_clip(state.get('flight_results', ''), 2500)}

Hotel results:
{_clip(state.get('hotel_results', ''), 3500)}

Weather results:
{_clip(state.get('weather_results', ''), 1500)}

Budget results:
{_clip(state.get('budget_results', ''), 2000)}

Formatting rules:
- Use a compact day-by-day list, NOT a table and NOT <br> tags.
- For each day: a heading like "Day 1 - City", then short bullets for
  Morning, Lunch, Afternoon, Evening and Stay (one line each).
- Include every day of the trip, from the first to the last day.
- Finish with a short "Estimated cost summary" section.
- Keep the whole answer under about 900 words.

Make the output practical and ready for human review.
"""

    result = _llm_text(
        "You are an expert itinerary planner.",
        prompt,
    )


    approval_request = f"""
Please review this draft travel plan.

{result}

Reply with approval or feedback.
"""

    return {
        "itinerary": result,
        "approval_request": approval_request,
        "messages": [AIMessage(content="Draft itinerary created for human review.")],
        "llm_calls": state.get("llm_calls", 0) + 1,
    }


def human_approval_agent(state: TravelState):
    feedback = interrupt(
        {
            "question": "Do you approve this itinerary?",
            "draft_itinerary": state.get("itinerary", ""),
            "approval_request": state.get("approval_request", ""),
            "expected_response": {
                "approved": True,
                "feedback": "Optional feedback for revision",
            },
        }
    )

    approved = feedback["approved"]
    human_feedback = feedback["feedback"]

    return {
        "approved": approved,
        "human_feedback": human_feedback,
        "messages": [AIMessage(content="Human approval step completed.")],
    }


def revise_itinerary_agent(state: TravelState):
    """Rewrites the draft using the human's feedback, then goes back to approval."""


    prompt = f"""
The human reviewed the draft travel itinerary and asked for changes.
Revise the itinerary so it follows the feedback.

Original user request:
{state['user_query']}

Trip constraints:
{state.get('trip_constraints', {})}

Current draft itinerary:
{_clip(state.get('itinerary', ''), 3500)}

Human feedback (must be addressed):
{_clip(state.get('human_feedback', ''), 1500)}

Flight notes:
{_clip(state.get('flight_results', ''), 800)}

Hotel notes:
{_clip(state.get('hotel_results', ''), 1200)}

Weather notes:
{_clip(state.get('weather_results', ''), 500)}

Budget notes:
{_clip(state.get('budget_results', ''), 1000)}

Return the COMPLETE revised itinerary (all days, nothing skipped).

Formatting rules:
- Use a compact day-by-day list, NOT a table and NOT <br> tags.
- For each day: a heading like "Day 1 - City", then short bullets for
  Morning, Lunch, Afternoon, Evening and Stay (one line each).
- Include every day of the trip, from the first to the last day.
- Finish with a short "Estimated cost summary" section.
- Keep the whole answer under about 900 words.
"""

    result = _llm_text(
        "You are an expert itinerary planner who revises plans based on feedback.",
        prompt,
    )


    approval_request = f"""
Please review this REVISED travel plan.

{result}

Reply with approval or feedback.
"""

    return {
        "itinerary": result,
        "approval_request": approval_request,
        "revision_count": state.get("revision_count", 0) + 1,
        "messages": [AIMessage(content="Itinerary revised based on human feedback.")],
        "llm_calls": state.get("llm_calls", 0) + 1,
    }


def final_response_agent(state: TravelState):


    if state.get("approved"):
        prompt = f"""
The human approved this draft itinerary.

Format all costs in INR (₹) for the Indian traveller and use Asia/Kolkata/IST for times.

Produce the final polished travel plan.

Draft itinerary:
{_clip(state.get('itinerary', ''), 5000)}

Budget notes:
{_clip(state.get('budget_results', ''), 2000)}
"""
    else:
        prompt = f"""
The human did not approve the draft.

Original user request:
{state['user_query']}

Draft itinerary:
{_clip(state.get('itinerary', ''), 5000)}

Human feedback:
{_clip(state.get('human_feedback', ''), 1500)}

Budget notes:
{_clip(state.get('budget_results', ''), 2000)}
"""

    result = _llm_text(
        "You produce final user-ready travel plans.",
        prompt,
    )


    return {
        "final_response": result,
        "messages": [AIMessage(content=result)],
        "llm_calls": state.get("llm_calls", 0) + 1,
    }
