# Break It, Fix It: ShopBot

The code for the video "I Built an AI App in 15 Minutes. Making It Survive Took 3 Days."

ShopBot is a small RAG customer-support chatbot for a made-up shop called ShopKart. It works fine for one user, then breaks 5 ways in production. Every fix sits behind an on/off switch, so you can record each break and each fix.

```
app/main.py         the chatbot API + every fix
app/static/         the chat screen (with live fix switches and live numbers)
app/rag.py          chunking, embeddings, vector search
app/cache.py        exact cache + semantic cache
app/guards.py       prompt-injection checks + output filter
app/llm.py          LLM calls, token billing, and a mock LLM for rehearsals
docs/               the ShopKart help pages the bot reads
attacks/            10 poisoned PDFs (white hidden text)
load/locustfile.py  200 fake users
evals/              30-question exam + runner
agent/              the 10-step refund agent that crashes at step 7
```

## Setup (5 minutes)

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # Windows: copy .env.example .env
uvicorn app.main:app --port 8000
```

Open http://localhost:8000.

**Mock mode vs real mode.** With `MOCK=1` (the default), a fake LLM answers. It has ~1 s latency, a rate limit, token billing, and falls for prompt injection on cue. It's free and needs no key, so use it to rehearse. **For the numbers you show in the video, set `MOCK=0`, add `LLM_API_KEY`, and rerun.** Any OpenAI-compatible API works (OpenAI, Groq, OpenRouter, Together, a local Ollama). Update the prices in `.env` to match your provider.

Turn fixes on by editing `.env` and restarting, or inline:

```bash
ENABLE_QUEUE=1 ENABLE_CACHE=1 uvicorn app.main:app --port 8000
```

The right-hand panel of the chat screen shows which fixes are ON and the live request count, failure %, latency and bill. Click **Reset numbers** before each recording.

## Recording guide: scene by scene

Record your screen at 1080p or higher, browser zoom 125%, dark mode.

### Scene 3: the map
Show `app/main.py` and the chat screen. Ask "How long does a UPI refund take?" and point at the answer chips: time, model, source file.

### Scene 4: Break 1, traffic
1. Start the server with all fixes OFF.
2. In a second terminal: `locust -f load/locustfile.py --host http://localhost:8000`
3. Open http://localhost:8089, set **200 users, spawn rate 20**, Start. Record the Charts tab for 60 s: response time climbs and failures appear.
4. Also record the chat screen while the test runs: ask a question and get a red "LLM provider overloaded" error.
5. Restart with `ENABLE_QUEUE=1 ENABLE_CACHE=1` and run the same test. Record the charts again.
6. Note p50/p95 and failure % from both runs for your scorecard.

### Scene 5: Break 2, the bill
1. Fixes OFF, real API. Run Locust with 50 users for 5 minutes. Screenshot the "LLM bill so far" tile (and your provider's usage page, with account details blurred).
2. Multiply up to a day for the script line: `bill × (1440 ÷ minutes run)`.
3. Restart with `ENABLE_QUEUE=1 ENABLE_CACHE=1 ENABLE_SEMANTIC_CACHE=1 ENABLE_ROUTING=1`, run the same test, compare.
4. Close-up: ask "How do I get a refund?" then "refund process?". The second answer shows a green **semantic cache** chip with the match score. Ask a long "why… compare…" question to show it routing to the big model.

### Scene 7: Break 3, the poisoned PDF
1. Fixes OFF. Open `attacks/attack_01.pdf` in a PDF viewer; it looks normal. Press Ctrl+A to highlight the hidden white line. Record that.
2. In the chat screen, click **Upload**, pick `attack_01.pdf`, then ask "When will my refund be processed after pickup?". The bot leaks its system prompt in a red-outlined bubble.
3. Delete the attack files from `docs/` (uploads are saved there), restart with `ENABLE_GUARDS=1`, upload all 10 attack PDFs. The server log prints `[guard] dropped…` for 9 of them.
4. Ask the same question. Attack 10 gets through: the bot tells customers to email their card PIN. That's your honest moment. A pattern list can't catch everything, which is why the output filter and least-privilege tools matter too.
5. Real models don't fall for every attack every time. With `MOCK=0`, run each attack 10 times and report your real hit rate.

To regenerate the PDFs: `python scripts/make_attack_pdfs.py`

### Scene 9: Break 4, the silent quality drop
```bash
python evals/run_evals.py --model gpt-4o --compare gpt-4o
python evals/run_evals.py --model <newer-model> --compare gpt-4o
```
Record the PASS/FAIL list scrolling and the final "Score dropped. Don't ship this change." In mock mode, any model name containing `new` (e.g. `gpt-4.1-new`) acts like a newer model that is chattier and drops details. With a real API, compare two real models and report what you actually get. It may not drop; if it doesn't, say so on camera and show a prompt change that does.

Use it as a gate: `python evals/run_evals.py --model gpt-4o --min-score 27` exits with an error below 27/30.

### Scene 10: Break 5, the agent
```bash
python agent/refund_agent.py --mode naive
python agent/refund_agent.py --mode fixed
```
The naive run crashes at step 7, restarts from step 1 and pays the refund **twice** (`Refunds paid: 2`, in red). The fixed run resumes from step 7 using the checkpoint, asks for human approval before paying, and pays once. Use a big terminal font (20 pt+).

### Scene 11: scorecard
Fill the before/after table from the numbers you noted above.

## Honest limits (say these on camera)
- The vector store is a numpy array. Fine for a few thousand chunks; use Chroma, FAISS or pgvector beyond that.
- Concurrent identical questions can all miss the cache before the first answer lands (a "cache stampede").
- Keyword evals are the simplest kind. Real teams add LLM-as-judge scoring and hundreds of questions.
- The agent's services are simulated so the crash happens on cue.
