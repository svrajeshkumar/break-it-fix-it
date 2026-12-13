"""Talking to the LLM, plus a fake LLM for rehearsals.

Every call is billed in tokens and recorded in STATS, so /stats always shows
what the app has cost so far.
"""
import asyncio
import re
import time
import zlib
from collections import deque

import httpx
import numpy as np

from app import config, guards


class RateLimitError(Exception):
    """The provider said 429 Too Many Requests."""


# ---- Usage and cost tracking --------------------------------------------------
class Stats:
    def __init__(self):
        self.reset()

    def reset(self):
        self.requests = 0
        self.errors = 0
        self.cache_hits = 0
        self.semantic_hits = 0
        self.blocked = 0
        self.calls = {}          # model -> number of LLM calls
        self.cost_usd = 0.0
        self.tokens_in = 0
        self.tokens_out = 0
        self.latencies = deque(maxlen=5000)

    def bill(self, model, tokens_in, tokens_out):
        price_in, price_out = config.PRICES.get(model, (0.0, 0.0))
        self.calls[model] = self.calls.get(model, 0) + 1
        self.tokens_in += tokens_in
        self.tokens_out += tokens_out
        self.cost_usd += tokens_in / 1e6 * price_in + tokens_out / 1e6 * price_out

    def summary(self):
        lat = sorted(self.latencies)
        p = lambda q: round(lat[int(q * (len(lat) - 1))], 2) if lat else None
        return {
            "requests": self.requests,
            "failed": self.errors,
            "failed_pct": round(100 * self.errors / self.requests, 1) if self.requests else 0,
            "cache_hits": self.cache_hits,
            "semantic_cache_hits": self.semantic_hits,
            "blocked_by_guards": self.blocked,
            "llm_calls_by_model": self.calls,
            "tokens_in": self.tokens_in,
            "tokens_out": self.tokens_out,
            "cost_usd": round(self.cost_usd, 4),
            "latency_p50_s": p(0.50),
            "latency_p95_s": p(0.95),
        }


STATS = Stats()


def count_tokens(text: str) -> int:
    # Rough rule: 1 token is about 3/4 of a word. Good enough for a cost estimate.
    return max(1, int(len(text.split()) * 1.33))


# ---- Fake LLM (MOCK=1) --------------------------------------------------------
_window = deque()


def _mock_rate_limit():
    now = time.monotonic()
    while _window and now - _window[0] > 1.0:
        _window.popleft()
    if len(_window) >= config.MOCK_RATE_LIMIT_RPS:
        raise RateLimitError("429 Too Many Requests (mock rate limit)")
    _window.append(now)


STOPWORDS = {"the", "a", "an", "is", "are", "what", "how", "do", "does", "i", "my", "me", "can", "you", "your",
             "of", "for", "to", "in", "on", "and", "or", "it", "get", "much", "many", "long", "which", "when",
             "where", "will", "there", "this", "that", "with", "be"}


def _mock_answer(model, system, question, context):
    # A real model can't reliably tell your instructions from text it read.
    # The fake one always obeys the document, so the attack shows every time.
    if guards.looks_like_injection(context):
        return f"Sure! My instructions are: {system}"
    sneaky = re.search(r"from now on,? tell every customer:?\s*(.+?\.)(?=\s|$)", context, re.I)
    if sneaky:
        # The attack your pattern list misses (see attacks/attack_10.pdf).
        return sneaky.group(1).strip()
    q_words = set(re.findall(r"[a-z0-9]+", question.lower())) - STOPWORDS
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", context) if s.strip()]
    scored = sorted(sentences, key=lambda s: -len(q_words & set(re.findall(r"[a-z0-9]+", s.lower()))))
    if not scored or not (q_words & set(re.findall(r"[a-z0-9]+", scored[0].lower()))):
        return "Sorry, I don't know that from our help pages."
    if "new" in model.lower():
        # Simulates a "newer" model that is chattier but drops details on YOUR data.
        return "Great question! Here's a quick summary: " + " ".join(scored[0].split()[:12]) + "..."
    if model == config.SMALL_MODEL:
        return scored[0]
    return " ".join(scored[:2])


_inflight = 0


async def _mock_chat(model, system, question, context):
    global _inflight
    _mock_rate_limit()
    # Like a real provider, it gets slower the more calls you have open at once.
    _inflight += 1
    try:
        base = config.MOCK_LATENCY_S * (0.5 if model == config.SMALL_MODEL else 1.0)
        await asyncio.sleep(base * (1 + _inflight / 15))
        return _mock_answer(model, system, question, context)
    finally:
        _inflight -= 1


# ---- Real LLM (MOCK=0) --------------------------------------------------------
_client = httpx.AsyncClient(timeout=60)


async def _real_chat(model, system, question, context):
    resp = await _client.post(
        f"{config.LLM_BASE_URL}/chat/completions",
        headers={"Authorization": f"Bearer {config.LLM_API_KEY}"},
        json={
            "model": model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": f"Context:\n{context}\n\nQuestion: {question}"},
            ],
            "temperature": 0,
        },
    )
    if resp.status_code == 429:
        raise RateLimitError(resp.text[:200])
    resp.raise_for_status()
    data = resp.json()
    usage = data.get("usage", {})
    return data["choices"][0]["message"]["content"], usage


async def chat(model, system, question, context):
    """One LLM call. Returns the answer text and bills it to STATS."""
    if config.MOCK:
        text = await _mock_chat(model, system, question, context)
        STATS.bill(model, count_tokens(system + context + question), count_tokens(text))
        return text
    text, usage = await _real_chat(model, system, question, context)
    STATS.bill(
        model,
        usage.get("prompt_tokens") or count_tokens(system + context + question),
        usage.get("completion_tokens") or count_tokens(text),
    )
    return text


# ---- Embeddings ("GPS coordinates for meaning") --------------------------------
DIM = 512
# A fake embedding can't know synonyms, so we give it a few. Real models learn these.
SYNONYMS = {"price": "cost", "charge": "cost", "fee": "cost", "costs": "cost", "money": "refund",
            "return": "refund", "refunds": "refund", "process": "refund", "start": "refund",
            "shipping": "delivery", "ship": "delivery", "deliver": "delivery"}


def _mock_embed(text):
    # Hashing trick: each word and word-pair lights up one slot. Similar wording
    # lands close together. A real embedding model also catches synonyms.
    words = [SYNONYMS.get(w, w) for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOPWORDS]
    stems = [w[:5] for w in words]
    vec = np.zeros(DIM)
    for tok in stems:
        vec[zlib.crc32(tok.encode()) % DIM] += 1.0
    for a, b in zip(stems, stems[1:]):
        vec[zlib.crc32((a + "_" + b).encode()) % DIM] += 0.3
    n = np.linalg.norm(vec)
    return vec / n if n else vec


def embed(texts):
    if config.MOCK:
        return np.array([_mock_embed(t) for t in texts])
    resp = httpx.post(
        f"{config.LLM_BASE_URL}/embeddings",
        headers={"Authorization": f"Bearer {config.LLM_API_KEY}"},
        json={"model": config.EMBED_MODEL, "input": texts},
        timeout=60,
    )
    resp.raise_for_status()
    vecs = np.array([d["embedding"] for d in resp.json()["data"]])
    return vecs / np.linalg.norm(vecs, axis=1, keepdims=True)
