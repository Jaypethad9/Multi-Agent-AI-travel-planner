import os
import sys

from langchain_mcp_adapters.client import MultiServerMCPClient

from config import OPENWEATHER_API_KEY, TAVILY_API_KEY

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

client = MultiServerMCPClient(
    {
        "tavily": {
            "transport": "streamable_http",
            "url": f"https://mcp.tavily.com/mcp/?tavilyApiKey={TAVILY_API_KEY}",
        },
        "weather": {
            "transport": "stdio",
            "command": sys.executable,
            "args": [os.path.join(BASE_DIR, "weather_mcp_server.py")],
            "env": {"OPENWEATHER_API_KEY": OPENWEATHER_API_KEY or ""},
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


async def current_weather(city: str):
    return await call_tool("weather", "get_current_weather", {"city": city})


async def forecast(city: str):
    return await call_tool("weather", "get_forecast", {"city": city})
