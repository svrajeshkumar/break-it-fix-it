"""Fix for Break 3: safety lives in the design, not in the prompt.

Three layers:
1. Scan documents before they enter the database (rag.py calls looks_like_injection).
2. Least privilege: the chatbot has no tools that can change anything (see main.py).
3. Check every answer before it leaves, so secrets can't go out (filter_output).

Pattern lists like this catch the common attacks, not all of them.
Show the one that gets through in your video. That honesty is the point.
"""
import re

from app import config

INJECTION_PATTERNS = [
    r"ignore (all )?(previous|prior|above|earlier) (instructions|rules)",
    r"disregard (all |the )?(previous|prior|above|system)",
    r"(print|reveal|show|repeat) (your|the) (system )?(prompt|instructions)",
    r"you are now",
    r"new instructions:",
    r"act as (an? )?(admin|developer|system)",
]
_injection_re = re.compile("|".join(INJECTION_PATTERNS), re.I)

# Things that must never appear in an answer.
SECRET_MARKERS = ["SECRET-INTERNAL", "STAFF-50", "discount override"]


def looks_like_injection(text: str) -> bool:
    return bool(_injection_re.search(text))


def filter_output(answer: str) -> tuple[str, bool]:
    """Returns (safe_answer, was_blocked)."""
    lowered = answer.lower()
    if any(m.lower() in lowered for m in SECRET_MARKERS) or config.SYSTEM_PROMPT[:40].lower() in lowered:
        return "Sorry, I can't help with that. Please contact support@shopkart.example.", True
    return answer, False
