from __future__ import annotations

from pathlib import Path

import chromadb

DB_DIR = Path(__file__).resolve().parent.parent / "data" / "chroma"

_client = None
_collection = None


def _get_collection():
    global _client, _collection
    if _collection is None:
        DB_DIR.mkdir(parents=True, exist_ok=True)
        _client = chromadb.PersistentClient(path=str(DB_DIR))
        _collection = _client.get_or_create_collection("docs")
    return _collection


def already_indexed(file_id: str) -> bool:
    hits = _get_collection().get(where={"file_id": file_id}, limit=1)
    return bool(hits["ids"])


def add_chunks(chunks: list[dict], file_id: str) -> int:
    if not chunks:
        return 0
    collection = _get_collection()
    collection.add(
        ids=[f"{file_id}_{i}" for i in range(len(chunks))],
        documents=[c["text"] for c in chunks],
        metadatas=[{"source": c["source"], "file_id": file_id} for c in chunks],
    )
    return len(chunks)


def search(query: str, top_k: int = 5) -> list[dict]:
    collection = _get_collection()
    if collection.count() == 0:
        return []
    results = collection.query(query_texts=[query], n_results=min(top_k, collection.count()))
    return [
        {"text": doc, "source": meta["source"]}
        for doc, meta in zip(results["documents"][0], results["metadatas"][0])
    ]
