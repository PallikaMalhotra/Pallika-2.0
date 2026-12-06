# Pallika 2.0 — my digital twin

A conversational AI version of me. Ask it about my projects, internships, skills or education and it answers in my voice, grounded in a personal knowledge base. When it doesn't know something, it says so instead of making it up.

## How it works

```
question ─► rewrite follow-ups into a standalone query (LLM via Groq)
         ─► FAISS dense search (MiniLM embeddings, ONNX)  ┐
         ─► BM25 keyword search                        ┴► reciprocal rank fusion
         ─► cross-encoder rerank ─► top 4 chunks
         ─► gpt-oss-120b on Groq, persona prompt, answers only from context
         ─► streamed answer + sources in Gradio
```

What's new compared with v1:
- **Heading-aware chunking.** Each chunk is one job, project or skill group, not an arbitrary text window.
- **Hybrid retrieval.** BM25 catches exact terms like "Snowflake" or "Athena" that embeddings can miss; reciprocal rank fusion merges it with FAISS.
- **Reranking.** A small ONNX cross-encoder re-scores the candidates: hit@1 went from 73% (v1 dense only) to 87%.
- **Lightweight.** ONNX models via fastembed instead of PyTorch, so it fits on free hosting.
- **Honest refusals.** I measured whether reranker scores could flag off-topic questions. They can't (the score ranges overlap), so the LLM is instructed to answer only from the retrieved context and to say "I don't know" otherwise.
- **Typo-tolerant.** Misspelled words are corrected against the knowledge-base vocabulary before search ("wich colege", "retial ai", "plant puls" all work).
- **Complete answers to broad questions.** "Experience", "internships", "projects" or "skills" pull in the whole section, so every internship is covered, not just the top match.
- **Never goes down on rate limits.** If the main model hits Groq's free daily limit, it automatically falls back to `gpt-oss-20b`, then `qwen3.8-27b`.
- **Conversation memory.** Follow-ups such as "what tools did you use there?" are rewritten into standalone queries.
- **Measured.**
  - `eval/eval_answers.py` asks the pipeline **80 questions** (basics, contact, experience, projects, skills, leadership, misspelled questions, broad questions, casual doubts, plus 6 it should refuse, like CGPA or age) and checks every answer. Run a subset with `python eval\eval_answers.py typos broad`.
  - `eval/eval_retrieval.py` compares v1-style dense retrieval with the v2 pipeline on 30 labelled questions.

## Run it

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env        # then paste your Groq key (console.groq.com)
python ingest.py              # build the index
python app.py                 # open http://127.0.0.1:7860
python eval\eval_retrieval.py # retrieval benchmark (no API key needed)
python eval\eval_answers.py   # 80-question end-to-end test (needs the key)
```

## Teaching it more about me

Add or edit Markdown files in `knowledge/`. Start each topic with a `## Heading` and write in the first person. Then re-run `python ingest.py`. If you add facts people will ask about, add matching questions to `eval/questions.json`.

## Deploy (Render, free)

`render.yaml` describes the service. On render.com: **New → Blueprint**, pick this repo, paste your `GROQ_API_KEY`, deploy.

The free tier has 512 MB RAM, so it runs with `USE_RERANKER=0` (dense search only, ~290 MB). That costs nothing in answer quality, because the right chunk is in the top 4 sent to the LLM 93% of the time either way. The reranker only improves which chunk ranks first (73% → 87%). Free instances sleep after 15 min idle; the first message after that takes ~1 min.
