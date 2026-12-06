"""Measure retrieval quality: does the expected chunk appear in the top-k?

Compares dense-only (v1-style FAISS) against the full v2 hybrid + rerank
pipeline. No API key needed. Usage: python eval/eval_retrieval.py
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from config import TOP_K, embed  # noqa: E402
from rag import DigitalTwin  # noqa: E402

cases = json.loads((Path(__file__).parent / "questions.json").read_text(encoding="utf-8"))
twin = DigitalTwin()


def dense_only(query, k):
    q = embed(twin.embedder, [query])
    _, ids = twin.index.search(q, k)
    return [twin.chunks[i]["title"] for i in ids[0]]


def score(fn):
    top1 = topk = 0
    misses = []
    for c in cases:
        titles = fn(c["q"])
        top1 += bool(titles) and titles[0] in c["expect"]
        if any(t in c["expect"] for t in titles):
            topk += 1
        else:
            misses.append((c["q"], titles[:1]))
    n = len(cases)
    return top1 / n, topk / n, misses


for name, fn in [("v1 dense only", lambda q: dense_only(q, TOP_K)),
                 ("v2 hybrid+rerank", lambda q: [c["title"] for c, _ in twin.retrieve(q)])]:
    p1, pk, misses = score(fn)
    print(f"{name:18s}  hit@1 {p1:6.1%}   hit@{TOP_K} {pk:6.1%}")
    for q, got in misses:
        print(f"    miss: {q!r} -> {got}")
