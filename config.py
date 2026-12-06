import os
from pathlib import Path

ROOT = Path(__file__).parent
KNOWLEDGE_DIR = ROOT / "knowledge"
INDEX_DIR = ROOT / "index"

EMBED_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
RERANK_MODEL = "jinaai/jina-reranker-v1-tiny-en"  # beat ms-marco on eval, ~4x smaller

# The reranker improves hit@1 (73% -> 87%) but not hit@4 (93% either way), and the LLM
# sees the top 4. It costs ~250 MB RAM, so it's switched off on 512 MB free hosting.
USE_RERANKER = os.getenv("USE_RERANKER", "1") == "1"

CANDIDATES = 12   # chunks pulled from each retriever before fusion
TOP_K = 4         # chunks passed to the LLM after reranking
HISTORY_TURNS = 4

# ONNX models (via fastembed) instead of PyTorch, so the app fits in 512 MB RAM
MODEL_CACHE = ROOT / ".models"


def embedder():
    from fastembed import TextEmbedding
    return TextEmbedding(EMBED_MODEL, cache_dir=str(MODEL_CACHE), threads=1)


def embed(model, texts):
    import numpy as np
    v = np.array(list(model.embed(texts)), dtype=np.float32)
    return v / np.linalg.norm(v, axis=1, keepdims=True)
