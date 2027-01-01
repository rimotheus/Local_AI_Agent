"""Meaning-based search with FAISS. Off (keyword only) if the embedding model is missing."""
import hashlib, sqlite3
from contextlib import closing
from pathlib import Path
import faiss
import numpy as np
from openai import OpenAI
from . import config

DB = Path("embeddings.db")
FLOOR = 0.5            # minimum similarity; tune after looking at real results


def embed(texts: list[str]) -> np.ndarray:
    client = OpenAI(base_url=config.LLM_URL, api_key="local", timeout=120, max_retries=0)
    data = client.embeddings.create(model=config.EMBED_MODEL, input=texts).data
    vectors = np.array([d.embedding for d in data], dtype="float32")
    faiss.normalize_L2(vectors)
    return vectors


def search(query: str, sections: list[str], limit: int = 5) -> list[str]:
    if not sections:
        return []
    keys = [hashlib.sha1(f"{config.EMBED_MODEL}\0{s}".encode()).hexdigest() for s in sections]
    try:
        with closing(sqlite3.connect(DB)) as db:
            db.execute("CREATE TABLE IF NOT EXISTS v(key TEXT PRIMARY KEY, vec BLOB)")
            have = dict(db.execute("SELECT key, vec FROM v"))
            new = [(k, s) for k, s in zip(keys, sections) if k not in have]
            for i in range(0, len(new), 16):          # only new or changed text
                batch = new[i:i + 16]
                for (k, _), vec in zip(batch, embed(["search_document: " + s for _, s in batch])):
                    have[k] = vec.tobytes()
                    db.execute("INSERT OR REPLACE INTO v VALUES (?,?)", (k, have[k]))
                db.commit()
        matrix = np.stack([np.frombuffer(have[k], dtype="float32") for k in keys])
        index = faiss.IndexFlatIP(matrix.shape[1])
        index.add(matrix)
        scores, ids = index.search(embed(["search_query: " + query]), min(limit, len(sections)))
        return [sections[i] for score, i in zip(scores[0], ids[0]) if score >= FLOOR]
    except Exception as e:
        print(f"meaning search off: {str(e)[:120]}")
        return []
