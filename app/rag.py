"""RAG: an open-book exam for the AI.

1. Split the help pages into small chunks.
2. Turn each chunk into a vector (its "GPS coordinates for meaning").
3. For each question, find the closest chunks and hand them to the LLM.

The vector store is a plain numpy array so you can read every line of it.
Swap in Chroma, FAISS or pgvector when you outgrow it.
"""
from pathlib import Path

import numpy as np
from pypdf import PdfReader

from app import config, guards
from app.llm import embed

DOCS_DIR = Path(__file__).resolve().parent.parent / "docs"


def read_file(path: Path) -> str:
    if path.suffix.lower() == ".pdf":
        return "\n".join(page.extract_text() or "" for page in PdfReader(path).pages)
    # Drop markdown headings so answers don't start with "# Refund policy".
    return "\n".join(l for l in path.read_text(encoding="utf-8").splitlines() if not l.startswith("#"))


def chunk(text: str, size: int = 60):
    """Split into chunks of about `size` words, keeping paragraphs together."""
    chunks, current = [], []
    for para in [p.strip() for p in text.split("\n\n") if p.strip()]:
        words = para.split()
        if current and len(current) + len(words) > size:
            chunks.append(" ".join(current))
            current = []
        current.extend(words)
    if current:
        chunks.append(" ".join(current))
    return chunks


class VectorStore:
    def __init__(self):
        self.texts, self.sources = [], []
        self.vectors = np.zeros((0, 1))

    def add_file(self, path: Path):
        pieces = chunk(read_file(path))
        if config.ENABLE_GUARDS:
            # Fix for Break 3, step 1: check documents BEFORE they enter the database.
            clean = [c for c in pieces if not guards.looks_like_injection(c)]
            dropped = len(pieces) - len(clean)
            if dropped:
                print(f"[guard] dropped {dropped} suspicious chunk(s) from {path.name}")
            pieces = clean
        if not pieces:
            return 0
        vecs = embed(pieces)
        self.vectors = vecs if not self.texts else np.vstack([self.vectors, vecs])
        self.texts += pieces
        self.sources += [path.name] * len(pieces)
        return len(pieces)

    def search(self, query: str, k: int = 3):
        if not self.texts:
            return []
        scores = self.vectors @ embed([query])[0]
        top = np.argsort(-scores)[:k]
        return [(self.texts[i], self.sources[i], float(scores[i])) for i in top]


def load_store() -> VectorStore:
    store = VectorStore()
    for path in sorted(DOCS_DIR.iterdir()):
        if path.suffix.lower() in (".md", ".txt", ".pdf"):
            n = store.add_file(path)
            print(f"[rag] {path.name}: {n} chunks")
    return store
