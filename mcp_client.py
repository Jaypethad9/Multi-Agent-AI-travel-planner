import asyncio
import logging

import httpx
from langchain_mcp_adapters.client import MultiServerMCPClient

from config import OPENWEATHER_API_KEY, TAVILY_API_KEY

logger = logging.getLogger(__name__)

client = MultiServerMCPClient(
    {
        "tavily": {
            "transport": "streamable_http",
            "url": f"https://mcp.tavily.com/mcp/?tavilyApiKey={TAVILY_API_KEY}",
        },
    }
)


async def call_tool(server: str, tool_name: str, args: dict):
    # Discover only the selected provider so a different outage cannot block it.
    tools = await client.get_tools(server_name=server)
    tool = next(
        (tool for tool in tools if tool.name == tool_name),
        None,
    )

    if tool is None:
        raise ValueError(f"Tool '{tool_name}' not found")

    return await tool.ainvoke(args or {})


# ------------------------
# Tavily MCP Tools
# ------------------------



async def tavily_search(query: str):
    return await call_tool("tavily", "tavily_search", {"query": query})


async def weather_snapshot(city):
    """Fetch independent readings together without launching MCP subprocesses."""
    if not city or not OPENWEATHER_API_KEY:
        return None, None

    async def fetch(client, endpoint):
        try:
            response = await client.get(endpoint)
            response.raise_for_status()
            data = response.json()
            if endpoint == "weather":
                return {
                    "city": data["name"], "temperature_c": data["main"]["temp"],
                    "feels_like_c": data["main"]["feels_like"],
                    "condition": data["weather"][0]["description"],
                    "humidity": data["main"]["humidity"], "wind_speed": data["wind"]["speed"],
                }
            return {"forecast": [
                {"datetime": item["dt_txt"], "temperature": item["main"]["temp"],
                 "weather": item["weather"][0]["description"]}
                for item in data["list"][:5]
            ]}
        except (httpx.HTTPError, ValueError, KeyError, TypeError, IndexError) as exc:
            status = getattr(getattr(exc, "response", None), "status_code", None)
            logger.warning("OpenWeather %s failed: %s status=%s", endpoint, type(exc).__name__, status)
            return None

    async with httpx.AsyncClient(
        base_url="https://api.openweathermap.org/data/2.5/",
        params={"q": city, "appid": OPENWEATHER_API_KEY, "units": "metric"},
        timeout=8,
    ) as client:
        return await asyncio.gather(fetch(client, "weather"), fetch(client, "forecast"))
