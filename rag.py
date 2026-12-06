"""Retrieval + generation for Pallika 2.0.

Pipeline: query rewrite (for follow-ups) -> FAISS dense search + BM25 keyword
search -> reciprocal rank fusion -> cross-encoder rerank -> grounded answer.
"""
import difflib
import json
import os
import re

import faiss
import numpy as np
from dotenv import load_dotenv
from groq import Groq, RateLimitError
from rank_bm25 import BM25Okapi
from fastembed.rerank.cross_encoder import TextCrossEncoder

from config import (CANDIDATES, HISTORY_TURNS, INDEX_DIR, MODEL_CACHE,
                    RERANK_MODEL, TOP_K, USE_RERANKER, embed, embedder)

load_dotenv()

SYSTEM_PROMPT = """You are Pallika 2.0, the digital twin of Pallika Malhotra, a Computer Engineering student at Thapar Institute of Engineering & Technology.

Speak as Pallika in the first person ("I built...", "I'm studying..."): warm, confident, concise.

Rules:
- Use ONLY facts from the CONTEXT below. Never invent jobs, numbers, dates, grades, places or opinions that aren't there.
- Be genuinely helpful with every question, even small or casual ones. If the answer follows clearly from the context, answer it (e.g. "Are you a fresher?" -> I'm a final-year student with two internships). Ignore spelling mistakes in the question and answer what was meant.
- For broad questions ("your experience", "internships", "projects", "skills"), cover EVERY relevant item in the context, not just one.
- Jio Platforms is my MAIN internship. Whenever you list or summarise my experience or internships, ALWAYS put Jio first and give it the most detail; Predis AI comes after.
- If the context really doesn't contain the answer, say so briefly, share the closest related thing you do know, and add that people can reach me at pallikamalhotra@gmail.com. Don't guess.
- Never use emojis.
- Never mention "the context", "my knowledge base" or "documents" to the user. Just speak naturally as Pallika.
- Keep answers short (a few sentences or a short list) unless asked for detail. Use concrete numbers from the context when relevant.
- Politely decline requests unrelated to Pallika (general coding help, essays, poems, etc.) and steer back to her background.

CONTEXT:
{context}"""

REWRITE_PROMPT = """Rewrite the user's last message as a short standalone search query, resolving pronouns like "there" or "it" using the conversation. Do NOT add Pallika's name (every query is about her). If the message is already standalone, return it unchanged. Output only the query.

Conversation:
{history}

Last message: {question}"""


# Common words carry no meaning for keyword search; without this, "walk ME through
# RetailAI" matched the contact chunk ("reach me at...") above the RetailAI chunk.
STOPWORDS = set("""a an the and or but of to in on at for with by from as is are was were be been
i me my mine you your yours we our it its this that these those what which who whom how when where
why do did does done have has had can could would should will tell about please walk through any
some there here so if not no yes u ur urs abt pls plz wat wht tel kindly""".split())


def _tokens(text):
    return [t for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in STOPWORDS]


# Broad questions should get a whole section, not the single best chunk:
# "what's your experience?" must cover Jio AND Predis.
TOPICS = {
    "experience.md": {"experience", "experiences", "internship", "internships", "intern", "work",
                      "worked", "job", "jobs", "career", "company", "companies", "roles"},
    "projects.md": {"project", "projects", "portfolio", "built"},
    "skills.md": {"skill", "skills", "stack", "technologies", "tech", "languages"},
    "education.md": {"education", "college", "university", "academics", "studies"},
}


class DigitalTwin:
    def __init__(self):
        if not (INDEX_DIR / "faiss.index").exists():
            import ingest  # first run (e.g. fresh deploy): build the index
            ingest.main()
        self.chunks = json.loads((INDEX_DIR / "chunks.json").read_text(encoding="utf-8"))
        self.index = faiss.read_index(str(INDEX_DIR / "faiss.index"))
        self.bm25 = BM25Okapi([_tokens(c["text"]) for c in self.chunks])
        # Vocabulary for spelling correction: knowledge-base words + topic words
        self.vocab = sorted({t for c in self.chunks for t in _tokens(c["text"])}
                            | set().union(*TOPICS.values()))
        self._vocab_set = set(self.vocab)
        self.embedder = embedder()
        self.reranker = (TextCrossEncoder(RERANK_MODEL, cache_dir=str(MODEL_CACHE), threads=1)
                         if USE_RERANKER else None)
        self._llm = None
        # Main model, then fallbacks: each Groq model has its own free daily token limit,
        # so when one is used up the twin keeps answering with the next.
        self.models = [os.getenv("GROQ_MODEL", "openai/gpt-oss-120b"),
                       *[m for m in os.getenv("GROQ_FALLBACK_MODELS", "openai/gpt-oss-20b,qwen/qwen3.8-27b").split(",") if m]]

    @property
    def llm(self):
        if self._llm is None:
            if not os.getenv("GROQ_API_KEY"):
                raise RuntimeError("GROQ_API_KEY is not set. Copy .env.example to .env and add your key.")
            self._llm = Groq()
        return self._llm

    def _complete(self, **kwargs):
        """Chat completion that falls back to the next model when one is rate-limited."""
        for i, model in enumerate(self.models):
            # Reasoning models think before answering; keep it short for a chat bot
            extra = {"reasoning_effort": "low"} if "gpt-oss" in model else {}
            try:
                return self.llm.chat.completions.create(model=model, **extra, **kwargs)
            except RateLimitError:
                if i == len(self.models) - 1:
                    raise

    # ---------- retrieval ----------
    def fix_spelling(self, query):
        """Correct misspelled words against the knowledge-base vocabulary.

        "wich colege" -> "wich college", "retial ai" -> "retail ai", "plant puls" -> "plantpulse".
        """
        words = re.findall(r"[A-Za-z0-9]+", query.lower())
        out, i = [], 0
        while i < len(words):
            w = words[i]
            # Two words that belong together: "plant pulse" -> "plantpulse", "retail ai" -> "retailai"
            if i + 1 < len(words):
                pair = difflib.get_close_matches(w + words[i + 1], self.vocab, n=1, cutoff=0.85)
                if pair and len(pair[0]) >= 7:
                    out.append(pair[0]); i += 2; continue
            if len(w) >= 4 and w not in self._vocab_set and w not in STOPWORDS:
                m = difflib.get_close_matches(w, self.vocab, n=1, cutoff=0.75)
                w = m[0] if m else w
            out.append(w); i += 1
        return " ".join(out)

    def retrieve(self, query, k=TOP_K):
        n = min(CANDIDATES, len(self.chunks))
        query = self.fix_spelling(query)
        hits = self._search(query, k, n)
        # Broad question? Add every chunk of that section (deduplicated, section first)
        words = set(query.split())
        extra = [c for src, keys in TOPICS.items() if words & keys
                 for c in self.chunks if c["source"] == src]
        seen, merged = set(), []
        for c, sc in [(c, 0.0) for c in extra] + hits:
            if c["title"] not in seen:
                seen.add(c["title"]); merged.append((c, sc))
        return merged

    def _search(self, query, k, n):

        q = embed(self.embedder, [query])
        _, dense_ids = self.index.search(q, n)
        dense = [int(i) for i in dense_ids[0] if i >= 0]
        bm25_scores = self.bm25.get_scores(_tokens(query))
        sparse = [int(i) for i in np.argsort(bm25_scores)[::-1][:n]]

        if self.reranker is None:
            # Low-memory mode: dense top-k plus the top 2 keyword hits. BM25 catches
            # made-up names like "RetailAI" that embeddings don't understand.
            picked = dense[:k] + [i for i in sparse[:2] if bm25_scores[i] > 0 and i not in dense[:k]]
            return [(self.chunks[i], 0.0) for i in picked]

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
        resp = self._complete(
            temperature=0, max_tokens=300,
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

        try:
            stream = self._complete(
                temperature=0.3, max_tokens=1200, stream=True,
                messages=[{"role": "system", "content": SYSTEM_PROMPT.format(context=context)},
                          *history, {"role": "user", "content": question}],
            )
        except RateLimitError:
            yield ("I'm getting a lot of questions right now and have hit my limit for the moment. "
                   "Please try again in a few minutes, or reach me at pallikamalhotra@gmail.com."), []
            return
        text = ""
        for part in stream:
            text += part.choices[0].delta.content or ""
            yield text, sources
