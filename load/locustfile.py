"""Break 1: send a crowd at ShopBot.

Web UI (best for recording):
    locust -f load/locustfile.py --host http://localhost:8000
    open http://localhost:8089, set 200 users, spawn rate 20, Start.

Headless (prints a table at the end):
    locust -f load/locustfile.py --host http://localhost:8000 --headless -u 200 -r 20 -t 60s

Real users repeat themselves, so the questions below include rewordings of the
same thing. That's why caching (Break 1) and semantic caching (Break 2) pay off.
"""
import random

from locust import HttpUser, between, task

QUESTIONS = [
    "What is your refund policy?", "what is your refund policy", "How do I get a refund?",
    "refund process?", "How long does a UPI refund take?", "When will I get my refund for a card payment?",
    "Can I return electronics?", "Can I return groceries?", "My item arrived damaged, what do I do?",
    "How long does standard delivery take?", "How much is express delivery?", "Is shipping free?",
    "What is the delivery fee for small orders?", "How do I track my order?", "Can I reschedule a delivery?",
    "What payment methods do you accept?", "Is cash on delivery available?", "Do you have no cost EMI?",
    "Money was debited but my order failed", "How do I reset my password?", "How do I change my address?",
    "How do I delete my account?", "How much is ShopKart Plus?",
    "Explain the difference between standard and express delivery and which one I should pick",
    "Why does my refund take longer for card payments compared to cash on delivery?",
]


class Shopper(HttpUser):
    wait_time = between(1, 3)

    @task
    def ask(self):
        with self.client.post("/chat", json={"question": random.choice(QUESTIONS)}, catch_response=True) as r:
            if r.status_code != 200:
                r.failure(f"{r.status_code}: {r.text[:80]}")
