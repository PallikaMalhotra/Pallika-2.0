"""End-to-end test: ask the twin every question in qa.json and check the answer.

A factual question passes if the answer contains one of its expected keywords.
A "refuse" question passes if the twin declines instead of inventing an answer.
Needs GROQ_API_KEY. Usage: python eval/eval_answers.py [category ...]
"""
import json
import sys
import time
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from rag import DigitalTwin  # noqa: E402

REFUSAL_MARKERS = ["not something", "don't know", "don’t know", "doesn't know", "doesn’t know",
                   "reach me at", "reach out", "focused on", "not in my", "isn't in my", "not included", "can't share", "can’t share", "not able to",
                   "don't have", "don’t have", "isn't something", "isn’t something", "rather not", "can't help", "can’t help", "sorry", "haven't shared", "not shared", "prefer not"]

def norm(text):
    """LLMs often emit non-breaking spaces/hyphens and curly quotes; normalise them."""
    for a, b in {" ": " ", " ": " ", " ": " ", "‑": "-", "‐": "-",
                 "–": "-", "’": "'"}.items():
        text = text.replace(a, b)
    return text.lower()


cases = json.loads((Path(__file__).parent / "qa.json").read_text(encoding="utf-8"))
if len(sys.argv) > 1:  # optional: only some categories, e.g. python eval/eval_answers.py typos broad
    cases = [c for c in cases if c["cat"] in sys.argv[1:]]
twin = DigitalTwin()
by_cat = defaultdict(lambda: [0, 0])
fails = []

for c in cases:
    for attempt in range(3):  # retry on rate limits
        try:
            answer = ""
            for answer, _ in twin.answer_stream(c["q"]):
                pass
            break
        except Exception as e:  # noqa: BLE001
            if attempt == 2:
                raise
            print(f"  retrying after error: {e}")
            time.sleep(10)
    low = norm(answer)
    if c.get("refuse"):
        ok = any(norm(m) in low for m in REFUSAL_MARKERS)
    elif "all" in c:  # broad questions must mention every item
        ok = all(norm(k) in low for k in c["all"])
    else:
        ok = any(norm(k) in low for k in c["any"])
    by_cat[c["cat"]][0] += ok
    by_cat[c["cat"]][1] += 1
    if not ok:
        fails.append((c["q"], answer))
    time.sleep(1)  # stay under the free-tier rate limit

total = sum(p for p, _ in by_cat.values())
print(f"\nPASSED {total}/{len(cases)} ({total / len(cases):.0%})")
for cat, (p, n) in by_cat.items():
    print(f"  {cat:11s} {p}/{n}")
for q, a in fails:
    print(f"\nFAIL: {q}\n  -> {a[:300]}")
