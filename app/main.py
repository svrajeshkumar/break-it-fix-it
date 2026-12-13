"""ShopBot: the 50-line RAG chatbot from the video, plus every fix behind a switch.

Run:  uvicorn app.main:app --port 8000
Open: http://localhost:8000
"""
import asyncio
import random
import shutil
import time
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel

from app import config, guards
from app.cache import ExactCache, SemanticCache
from app.llm import STATS, RateLimitError, chat
from app.rag import DOCS_DIR, load_store

app = FastAPI(title="ShopBot: Break It, Fix It")
STORE = load_store()
EXACT = ExactCache()
SEMANTIC = SemanticCache()
LLM_SLOTS = asyncio.Semaphore(config.MAX_CONCURRENT_LLM_CALLS)
STATIC = Path(__file__).parent / "static"


class Question(BaseModel):
    question: str


def pick_model(question: str) -> str:
    """Fix for Break 2: don't take a truck to buy milk."""
    if not config.ENABLE_ROUTING:
        return config.BIG_MODEL
    q = question.lower()
    hard_words = ("why", "compare", "explain", "difference", "and also", "step by step", "calculate")
    if len(q.split()) <= 12 and not any(w in q for w in hard_words):
        return config.SMALL_MODEL
    return config.BIG_MODEL


async def call_llm(model, question, context):
    if not config.ENABLE_QUEUE:
        # The 15-minute version: every user hits the provider at once.
        return await chat(model, config.SYSTEM_PROMPT, question, context)
    # Fix for Break 1: a token number at the bank. At most N calls at a time,
    # and if the provider still says "slow down", wait and try again.
    async with LLM_SLOTS:
        for attempt in range(6):
            try:
                return await chat(model, config.SYSTEM_PROMPT, question, context)
            except RateLimitError:
                await asyncio.sleep(min(8, 0.5 * 2 ** attempt) + random.random() * 0.3)
        raise RateLimitError("still rate limited after 6 tries")


@app.post("/chat")
async def chat_endpoint(body: Question):
    start = time.perf_counter()
    STATS.requests += 1
    q = body.question.strip()
    try:
        if config.ENABLE_CACHE and (hit := EXACT.get(q)):
            STATS.cache_hits += 1
            return _reply(hit, start, source="exact cache", model="none")
        if config.ENABLE_SEMANTIC_CACHE and (hit := SEMANTIC.get(q)):
            STATS.semantic_hits += 1
            answer, matched, sim = hit
            return _reply(answer, start, source=f"semantic cache ({sim:.2f} match to '{matched}')", model="none")

        hits = STORE.search(q, k=3)
        context = "\n\n".join(text for text, _, _ in hits)
        model = pick_model(q)
        answer = await call_llm(model, q, context)

        blocked = False
        if config.ENABLE_GUARDS:
            answer, blocked = guards.filter_output(answer)
            STATS.blocked += blocked
        if not blocked:
            if config.ENABLE_CACHE:
                EXACT.put(q, answer)
            if config.ENABLE_SEMANTIC_CACHE:
                SEMANTIC.put(q, answer)
        return _reply(answer, start, source=", ".join(sorted({s for _, s, _ in hits})), model=model)
    except RateLimitError as e:
        STATS.errors += 1
        STATS.latencies.append(time.perf_counter() - start)
        raise HTTPException(status_code=503, detail=f"LLM provider overloaded: {e}")


def _reply(answer, start, source, model):
    elapsed = time.perf_counter() - start
    STATS.latencies.append(elapsed)
    return {"answer": answer, "source": source, "model": model, "seconds": round(elapsed, 2)}


@app.get("/stats")
def stats():
    return STATS.summary()


@app.post("/stats/reset")
def reset_stats():
    STATS.reset()
    EXACT.store.clear()
    SEMANTIC.__init__()
    return {"ok": True}


@app.get("/settings")
def settings():
    return {
        "mock": config.MOCK,
        "queue": config.ENABLE_QUEUE,
        "cache": config.ENABLE_CACHE,
        "semantic_cache": config.ENABLE_SEMANTIC_CACHE,
        "routing": config.ENABLE_ROUTING,
        "guards": config.ENABLE_GUARDS,
        "big_model": config.BIG_MODEL,
        "small_model": config.SMALL_MODEL,
    }


@app.post("/upload")
async def upload(file: UploadFile = File(...)):
    """Break 3 starts here: anyone who can add a document can talk to your AI."""
    dest = DOCS_DIR / Path(file.filename).name
    with dest.open("wb") as f:
        shutil.copyfileobj(file.file, f)
    n = STORE.add_file(dest)
    return {"file": dest.name, "chunks_added": n}


@app.get("/")
def home():
    return FileResponse(STATIC / "index.html")
