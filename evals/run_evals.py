"""Break 4: an exam your model must pass before it ships.

Runs every question in questions.json through the same RAG pipeline as the
chatbot and checks the answer contains the facts it must contain.

    python evals/run_evals.py --model gpt-4o
    python evals/run_evals.py --model gpt-4.1-new --compare gpt-4o
    python evals/run_evals.py --model gpt-4o --min-score 27   # fail (exit 1) below 27/30

In MOCK mode, any model name containing "new" acts like a newer model that is
chattier but drops details on your data, so you can rehearse the scene.

Keyword checks are the simplest kind of eval. Real teams add LLM-as-judge
scoring for faithfulness and tone, and hundreds of questions, not 30.
"""
import argparse
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import config  # noqa: E402
from app.llm import chat  # noqa: E402
from app.rag import load_store  # noqa: E402

QUESTIONS = json.loads((Path(__file__).parent / "questions.json").read_text())


async def score(model, store):
    rows = []
    for item in QUESTIONS:
        context = "\n\n".join(t for t, _, _ in store.search(item["q"], k=3))
        answer = await chat(model, config.SYSTEM_PROMPT, item["q"], context)
        ok = all(k.lower() in answer.lower() for k in item["must_include"])
        rows.append((item["q"], ok, answer))
        await asyncio.sleep(0.05)
    return rows


def show(model, rows):
    passed = sum(ok for _, ok, _ in rows)
    print(f"\n=== {model}: {passed}/{len(rows)} passed ===")
    for q, ok, answer in rows:
        print(f"  {'PASS' if ok else 'FAIL'}  {q}")
        if not ok:
            print(f"        got: {answer[:110]}")
    return passed


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=config.BIG_MODEL)
    ap.add_argument("--compare", help="old model to compare against")
    ap.add_argument("--min-score", type=int, help="exit with an error below this score (use in CI)")
    args = ap.parse_args()

    store = load_store()
    new = show(args.model, await score(args.model, store))
    if args.compare:
        old = show(args.compare, await score(args.compare, store))
        print(f"\n{args.compare}: {old}/{len(QUESTIONS)}   ->   {args.model}: {new}/{len(QUESTIONS)}")
        if new < old:
            print("Score dropped. Don't ship this change.")
    if args.min_score is not None and new < args.min_score:
        print(f"FAILED: {new} is below the minimum of {args.min_score}")
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
