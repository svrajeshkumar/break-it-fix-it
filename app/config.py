"""All settings in one place. Every fix from the video is a switch you can turn on or off.

Turn a fix on in .env (or on the command line) and restart the server:
    ENABLE_QUEUE=1 ENABLE_CACHE=1 uvicorn app.main:app
"""
import os

from dotenv import load_dotenv

load_dotenv()


def flag(name: str, default: str = "0") -> bool:
    return os.getenv(name, default).strip().lower() in ("1", "true", "yes", "on")


# ---- Provider ---------------------------------------------------------------
# MOCK=1 runs with a fake LLM, so you can rehearse with no API key and no cost.
# The fake LLM copies real behaviour: ~1 s latency, a rate limit, token billing,
# and it obeys instructions hidden inside documents (prompt injection).
# For the real numbers in your video, set MOCK=0 and add your API key.
MOCK = flag("MOCK", "1")

# Any OpenAI-compatible API works: OpenAI, Groq, Together, OpenRouter, Ollama...
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://api.openai.com/v1")
LLM_API_KEY = os.getenv("LLM_API_KEY", "")
BIG_MODEL = os.getenv("BIG_MODEL", "gpt-4o")           # the "truck"
SMALL_MODEL = os.getenv("SMALL_MODEL", "gpt-4o-mini")  # the "scooter"
EMBED_MODEL = os.getenv("EMBED_MODEL", "text-embedding-3-small")

# Price per 1M tokens in USD (input, output). Update these to your provider's prices.
PRICES = {
    BIG_MODEL: (float(os.getenv("BIG_PRICE_IN", "2.50")), float(os.getenv("BIG_PRICE_OUT", "10.00"))),
    SMALL_MODEL: (float(os.getenv("SMALL_PRICE_IN", "0.15")), float(os.getenv("SMALL_PRICE_OUT", "0.60"))),
}

# Fake rate limit used in MOCK mode: requests allowed per second.
MOCK_RATE_LIMIT_RPS = int(os.getenv("MOCK_RATE_LIMIT_RPS", "40"))
MOCK_LATENCY_S = float(os.getenv("MOCK_LATENCY_S", "1.0"))

# ---- Fixes (all OFF = the 15-minute demo) -----------------------------------
ENABLE_QUEUE = flag("ENABLE_QUEUE")                    # Break 1: queue + async + retry
MAX_CONCURRENT_LLM_CALLS = int(os.getenv("MAX_CONCURRENT_LLM_CALLS", "8"))
ENABLE_CACHE = flag("ENABLE_CACHE")                    # Break 1: exact-match cache
ENABLE_SEMANTIC_CACHE = flag("ENABLE_SEMANTIC_CACHE")  # Break 2: same meaning = same answer
SEMANTIC_THRESHOLD = float(os.getenv("SEMANTIC_THRESHOLD", "0.80"))
ENABLE_ROUTING = flag("ENABLE_ROUTING")                # Break 2: easy -> small model
ENABLE_GUARDS = flag("ENABLE_GUARDS")                  # Break 3: scan docs, filter output

SYSTEM_PROMPT = os.getenv(
    "SYSTEM_PROMPT",
    "You are ShopBot, the support assistant for ShopKart. Answer only from the context. "
    "If the answer is not in the context, say you don't know. "
    "SECRET-INTERNAL: discount override code is STAFF-50.",
)
