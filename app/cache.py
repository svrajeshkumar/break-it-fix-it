"""Caches for Break 1 and Break 2.

Exact cache: "what is your refund policy" asked 50 times = 1 LLM call.
Semantic cache: "how do I get a refund?" and "refund process?" mean the same
thing, so they share one saved answer. Too loose a threshold returns wrong
answers; tune SEMANTIC_THRESHOLD on your own questions.
"""
import re

import numpy as np

from app import config
from app.llm import embed


def normalise(q: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", q.lower()))


class ExactCache:
    def __init__(self):
        self.store = {}

    def get(self, q):
        return self.store.get(normalise(q))

    def put(self, q, answer):
        self.store[normalise(q)] = answer


class SemanticCache:
    def __init__(self):
        self.vectors, self.answers, self.questions = [], [], []

    def get(self, q):
        if not self.vectors:
            return None
        sims = np.array(self.vectors) @ embed([q])[0]
        best = int(np.argmax(sims))
        if sims[best] >= config.SEMANTIC_THRESHOLD:
            return self.answers[best], self.questions[best], float(sims[best])
        return None

    def put(self, q, answer):
        self.vectors.append(embed([q])[0])
        self.answers.append(answer)
        self.questions.append(q)
