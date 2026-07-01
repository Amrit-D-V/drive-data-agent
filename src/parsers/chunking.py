from __future__ import annotations


def chunk_text(text: str, source: str, chunk_words: int = 300, overlap: int = 50) -> list[dict]:
    words = text.split()
    if not words:
        return []
    chunks = []
    step = chunk_words - overlap
    for start in range(0, len(words), step):
        piece = words[start:start + chunk_words]
        if not piece:
            continue
        chunks.append({"text": " ".join(piece), "source": source})
        if start + chunk_words >= len(words):
            break
    return chunks
