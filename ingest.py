"""Build the search index from knowledge/*.md.

Chunks are split on '## ' headings so each chunk is one coherent topic
(a job, a project, a skill group) instead of an arbitrary character window.
Run again whenever you edit the knowledge files.
"""
import json
import re

import faiss
from config import INDEX_DIR, KNOWLEDGE_DIR, embed, embedder


def chunk_markdown(path):
    text = path.read_text(encoding="utf-8")
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)  # drop TODO comments
    doc_title = next((l[2:].strip() for l in text.splitlines() if l.startswith("# ")), path.stem)
    chunks = []
    for section in re.split(r"(?m)^## ", text)[1:]:
        heading, _, body = section.partition("\n")
        body = body.strip()
        if body:
            chunks.append({
                "source": path.name,
                "title": f"{doc_title} > {heading.strip()}",
                # Heading is included in the text so it is searchable too
                "text": f"{doc_title} — {heading.strip()}\n{body}",
            })
    return chunks


def main():
    chunks = [c for p in sorted(KNOWLEDGE_DIR.glob("*.md")) for c in chunk_markdown(p)]
    if not chunks:
        raise SystemExit(f"No chunks found in {KNOWLEDGE_DIR}")

    emb = embed(embedder(), [c["text"] for c in chunks])

    index = faiss.IndexFlatIP(emb.shape[1])  # inner product on normalized vectors = cosine
    index.add(emb)

    INDEX_DIR.mkdir(exist_ok=True)
    faiss.write_index(index, str(INDEX_DIR / "faiss.index"))
    (INDEX_DIR / "chunks.json").write_text(json.dumps(chunks, indent=2), encoding="utf-8")
    print(f"Indexed {len(chunks)} chunks from {KNOWLEDGE_DIR}")


if __name__ == "__main__":
    main()
