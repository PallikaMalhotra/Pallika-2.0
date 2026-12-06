"""Retrieval + generation for Pallika 2.0.

Pipeline: query rewrite (for follow-ups) -> FAISS dense search + BM25 keyword
search -> reciprocal rank fusion -> cross-encoder rerank -> grounded answer.
"""
import json
import os
import re

import faiss
import numpy as np
from dotenv import load_dotenv
from groq import Groq
from rank_bm25 import BM25Okapi
from fastembed.rerank.cross_encoder import TextCrossEncoder

from config import (CANDIDATES, HISTORY_TURNS, INDEX_DIR, MODEL_CACHE,
                    RERANK_MODEL, TOP_K, USE_RERANKER, embed, embedder)

load_dotenv()

SYSTEM_PROMPT = """You are Pallika 2.0, the digital twin of Pallika Malhotra, a Computer Engineering student at Thapar Institute of Engineering & Technology.

Speak as Pallika in the first person ("I built...", "I'm studying..."): warm, confident, concise.

Rules:
- Answer ONLY from the CONTEXT below. Never invent jobs, numbers, dates, grades, or opinions that aren't there.
- If the context doesn't contain the answer, say so honestly, e.g. "That's not something my twin knows yet — reach me at pallikamalhotra@gmail.com." Don't guess.
- Keep answers to a few sentences unless asked for detail. Use concrete numbers from the context when relevant.
- Politely decline requests unrelated to Pallika (general coding help, essays, etc.) and steer back to her background.

CONTEXT:
{context}"""

REWRITE_PROMPT = """Rewrite the user's last message as a short standalone search query, resolving pronouns like "there" or "it" using the conversation. Do NOT add Pallika's name (every query is about her). If the message is already standalone, return it unchanged. Output only the query.

Conversation:
{history}

Last message: {question}"""


def _tokens(text):
    return re.findall(r"[a-z0-9]+", text.lower())


class DigitalTwin:
    def __init__(self):
        if not (INDEX_DIR / "faiss.index").exists():
            import ingest  # first run (e.g. fresh deploy): build the index
            ingest.main()
        self.chunks = json.loads((INDEX_DIR / "chunks.json").read_text(encoding="utf-8"))
        self.index = faiss.read_index(str(INDEX_DIR / "faiss.index"))
        self.bm25 = BM25Okapi([_tokens(c["text"]) for c in self.chunks])
        self.embedder = embedder()
        self.reranker = (TextCrossEncoder(RERANK_MODEL, cache_dir=str(MODEL_CACHE), threads=1)
                         if USE_RERANKER else None)
        self._llm = None
        self.model = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
        # Reasoning models think before answering; keep it short for a chat bot
        self.extra = {"reasoning_effort": "low"} if "gpt-oss" in self.model else {}

    @property
    def llm(self):
        if self._llm is None:
            if not os.getenv("GROQ_API_KEY"):
                raise RuntimeError("GROQ_API_KEY is not set. Copy .env.example to .env and add your key.")
            self._llm = Groq()
        return self._llm

    # ---------- retrieval ----------
    def retrieve(self, query, k=TOP_K):
        n = min(CANDIDATES, len(self.chunks))

        q = embed(self.embedder, [query])
        dense_scores, dense_ids = self.index.search(q, n)
        dense = [int(i) for i in dense_ids[0] if i >= 0]
        if self.reranker is None:  # low-memory mode: dense search only
            return [(self.chunks[i], float(s)) for i, s in zip(dense[:k], dense_scores[0])]

        sparse = list(np.argsort(self.bm25.get_scores(_tokens(query)))[::-1][:n])

        # Reciprocal rank fusion: robust way to merge rankings with different score scales
        fused = {}
        for ranking in (dense, sparse):
            for rank, i in enumerate(ranking):
                fused[int(i)] = fused.get(int(i), 0) + 1 / (60 + rank)
        candidates = sorted(fused, key=fused.get, reverse=True)[:n]

        scores = list(self.reranker.rerank(query, [self.chunks[i]["text"] for i in candidates]))
        ranked = sorted(zip(candidates, scores), key=lambda x: x[1], reverse=True)
        return [(self.chunks[i], float(s)) for i, s in ranked[:k]]

    # ---------- generation ----------
    def _history_messages(self, history):
        msgs = []
        for m in history[-HISTORY_TURNS * 2:]:
            if m.get("role") in ("user", "assistant") and isinstance(m.get("content"), str):
                msgs.append({"role": m["role"], "content": m["content"]})
        return msgs

    def _standalone_query(self, question, history):
        if not history:
            return question
        convo = "\n".join(f"{m['role']}: {m['content']}" for m in history)
        resp = self.llm.chat.completions.create(
            model=self.model, temperature=0, max_tokens=300, **self.extra,
            messages=[{"role": "user", "content": REWRITE_PROMPT.format(history=convo, question=question)}],
        )
        return resp.choices[0].message.content.strip() or question

    def answer_stream(self, question, history=None):
        """Yields (partial_answer, sources)."""
        history = self._history_messages(history or [])
        query = self._standalone_query(question, history)
        hits = self.retrieve(query)

        context = "\n\n".join(f"[{c['title']}]\n{c['text']}" for c, _ in hits) or "(no relevant information found)"
        sources = [c["title"] for c, _ in hits]

        stream = self.llm.chat.completions.create(
            model=self.model, temperature=0.3, max_tokens=1200, stream=True, **self.extra,
            messages=[{"role": "system", "content": SYSTEM_PROMPT.format(context=context)},
                      *history, {"role": "user", "content": question}],
        )
        text = ""
        for part in stream:
            text += part.choices[0].delta.content or ""
            yield text, sources
