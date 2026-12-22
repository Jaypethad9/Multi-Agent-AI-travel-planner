import os
import httpx
from dotenv import load_dotenv
from langchain_groq import ChatGroq

load_dotenv()

TAVILY_API_KEY = os.getenv("TAVILY_API_KEY")
AVIATION_STACK_API_KEY = os.getenv("AVIATION_STACK_API_KEY")
OPENWEATHER_API_KEY = os.getenv("OPENWEATHER_API_KEY")
SQLITE_PATH = os.getenv("SQLITE_PATH") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "db.sqlite3")

def get_llm():
    model = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")

    kwargs = {
        "model": model,
        "max_retries": 0,
        "timeout": httpx.Timeout(90, connect=15, write=30, pool=15),
        # Room for a full itinerary. Without this, long answers get cut off.
        "max_tokens": int(os.getenv("GROQ_MAX_TOKENS", "4000")),
    }

    # gpt-oss models "think" before answering. Keep that short so the
    # token budget goes to the actual answer.
    if model.startswith("openai/gpt-oss"):
        kwargs["reasoning_effort"] = "low"

    return ChatGroq(**kwargs)
