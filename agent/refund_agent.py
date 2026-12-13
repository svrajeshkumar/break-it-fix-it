"""Break 5: the agent that crashed at step 7.

A 10-step refund agent. Step 6 pays the refund. Step 7 sends the email, and
the email service times out the first time.

    python agent/refund_agent.py --mode naive    # crash, restart from step 1, DOUBLE refund
    python agent/refund_agent.py --mode fixed    # checkpoint, limits, human approval, one refund

Each step is billed like an LLM call so you can see retries cost real money.
The services are simulated so the crash happens on cue for your recording.
"""
import argparse
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).parent
LEDGER = HERE / "ledger.json"          # the "bank": every refund paid lands here
CHECKPOINT = HERE / "checkpoint.json"  # the "save game"

COST_PER_STEP = 0.03   # USD, pretend LLM reasoning per step
MAX_STEPS = 15
MAX_BUDGET = 0.50

G, R, Y, B, DIM, END = "\033[92m", "\033[91m", "\033[93m", "\033[94m", "\033[2m", "\033[0m"

TICKET = {"ticket": "T-1042", "order": "OD-88731", "customer": "Ravi K.", "amount_inr": 2499}


class EmailTimeout(Exception):
    pass


class Services:
    """Fake shop systems. The email service fails on its first call."""

    def __init__(self):
        self.email_calls = 0

    def pay_refund(self, order, amount, idempotency_key=None):
        ledger = json.loads(LEDGER.read_text()) if LEDGER.exists() else []
        if idempotency_key and any(r.get("key") == idempotency_key for r in ledger):
            return "already paid (idempotency key matched, no second payment)"
        ledger.append({"order": order, "amount_inr": amount, "key": idempotency_key, "at": time.strftime("%H:%M:%S")})
        LEDGER.write_text(json.dumps(ledger, indent=2))
        return f"paid Rs {amount}"

    def send_email(self, to):
        self.email_calls += 1
        time.sleep(1.2)
        if self.email_calls == 1:
            raise EmailTimeout("email API timed out after 30s")
        return f"email sent to {to}"


def build_steps(svc, t, fixed):
    key = f"refund-{t['order']}" if fixed else None
    return [
        ("Read the support ticket", lambda: f"{t['ticket']}: '{t['customer']}' wants a refund"),
        ("Fetch the order", lambda: f"{t['order']}, Rs {t['amount_inr']}, delivered 4 days ago"),
        ("Check the refund rule", lambda: "within 30 days, unused: eligible"),
        ("Check fraud score", lambda: "score 0.04: low risk"),
        ("Calculate refund amount", lambda: f"Rs {t['amount_inr']} to original UPI"),
        ("Pay the refund", lambda: svc.pay_refund(t["order"], t["amount_inr"], key)),
        ("Email the customer", lambda: svc.send_email(t["customer"])),
        ("Update the CRM", lambda: "CRM note added"),
        ("Close the ticket", lambda: f"{t['ticket']} closed"),
        ("Write the summary", lambda: "summary saved"),
    ]


def run(mode, auto_approve):
    fixed = mode == "fixed"
    svc = Services()
    steps = build_steps(svc, TICKET, fixed)
    spent, steps_run, attempt = 0.0, 0, 1

    start = 0
    if fixed and CHECKPOINT.exists():
        start = json.loads(CHECKPOINT.read_text())["next_step"]

    while True:
        print(f"\n{B}--- Run {attempt} (starting at step {start + 1}) ---{END}")
        try:
            for i in range(start, len(steps)):
                name, action = steps[i]
                if fixed and (steps_run >= MAX_STEPS or spent + COST_PER_STEP > MAX_BUDGET):
                    print(f"{Y}LIMIT hit ({steps_run} steps, ${spent:.2f}). Stopping and asking a human.{END}")
                    return
                if fixed and name == "Pay the refund" and not auto_approve:
                    ans = input(f"{Y}Human approval: pay Rs {TICKET['amount_inr']} to {TICKET['customer']}? [y/N] {END}")
                    if ans.strip().lower() != "y":
                        print(f"{R}Refund not approved. Stopping.{END}")
                        return
                time.sleep(0.35)
                result = action()
                spent += COST_PER_STEP
                steps_run += 1
                print(f"  {G}step {i + 1:>2}{END} {name:<26} {DIM}{result}{END}   {DIM}${spent:.2f}{END}")
                if fixed:
                    CHECKPOINT.write_text(json.dumps({"next_step": i + 1}))
            break
        except EmailTimeout as e:
            spent += COST_PER_STEP
            steps_run += 1
            print(f"  {R}step  7 CRASH: {e}{END}")
            attempt += 1
            if fixed:
                start = json.loads(CHECKPOINT.read_text())["next_step"]
                print(f"{Y}Checkpoint found. Resuming from step {start + 1}, not step 1.{END}")
            else:
                start = 0
                print(f"{Y}Auto-restart: running the whole task again from step 1...{END}")
            time.sleep(0.8)

    ledger = json.loads(LEDGER.read_text()) if LEDGER.exists() else []
    paid = [r for r in ledger if r["order"] == TICKET["order"]]
    colour = R if len(paid) > 1 else G
    print(f"\n{colour}Refunds paid for {TICKET['order']}: {len(paid)}  (Rs {sum(r['amount_inr'] for r in paid)}){END}")
    print(f"Steps run: {steps_run}   Agent cost: ${spent:.2f}")
    if fixed:
        CHECKPOINT.unlink(missing_ok=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["naive", "fixed"], default="naive")
    ap.add_argument("--auto-approve", action="store_true", help="skip the human approval prompt")
    args = ap.parse_args()
    LEDGER.unlink(missing_ok=True)
    CHECKPOINT.unlink(missing_ok=True)
    run(args.mode, args.auto_approve)
    sys.exit(0)
