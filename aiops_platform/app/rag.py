import hashlib
import os
import re
from typing import List, Dict
import httpx
import numpy as np
from rank_bm25 import BM25Okapi
from app.config import (
    GEMINI_API_KEY,
    LLM_PROVIDER,
    OPENAI_API_KEY,
    RUNBOOKS_DIR,
)
from app.database import get_connection

EMBED_DIM = 384


def _tokenize(text: str) -> List[str]:
    return re.findall(r"[a-zA-Z0-9_]+", text.lower())


def _hash_embedding(text: str, dim: int = EMBED_DIM) -> List[float]:
    """Deterministic lightweight 384-d feature-hashing vector fallback."""
    vec = np.zeros(dim, dtype=np.float32)
    tokens = _tokenize(text)
    if not tokens:
        return vec.tolist()
    for tok in tokens:
        h = int(hashlib.sha256(tok.encode("utf-8")).hexdigest(), 16)
        idx = h % dim
        sign = 1.0 if ((h >> 8) & 1) == 0 else -1.0
        vec[idx] += sign
    norm = np.linalg.norm(vec)
    if norm > 0:
        vec = vec / norm
    return vec.tolist()


def get_embedding(text: str) -> List[float]:
    """Use Cloud Embedding API if configured, otherwise deterministic 384-d fallback."""
    if LLM_PROVIDER == "openai" and OPENAI_API_KEY:
        try:
            resp = httpx.post(
                "https://api.openai.com/v1/embeddings",
                headers={"Authorization": f"Bearer {OPENAI_API_KEY}"},
                json={"model": "text-embedding-3-small", "input": text, "dimensions": EMBED_DIM},
                timeout=10.0,
            )
            if resp.status_code == 200:
                return resp.json()["data"][0]["embedding"]
        except Exception:
            pass
    elif LLM_PROVIDER == "gemini" and GEMINI_API_KEY:
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/text-embedding-004:embedContent?key={GEMINI_API_KEY}"
            resp = httpx.post(
                url,
                json={
                    "content": {"parts": [{"text": text}]},
                    "outputDimensionality": EMBED_DIM,
                },
                timeout=10.0,
            )
            if resp.status_code == 200:
                return resp.json()["embedding"]["values"]
        except Exception:
            pass
    return _hash_embedding(text)


class HybridRAG:
    """Hybrid Retrieval (BM25 + pgvector cosine similarity) over Runbooks."""

    def __init__(self, bm25_weight: float = 0.35, vector_weight: float = 0.65):
        self.bm25_weight = bm25_weight
        self.vector_weight = vector_weight
        self.chunks: List[Dict] = []
        self.bm25: BM25Okapi | None = None

    def index_runbooks(self):
        if not os.path.isdir(RUNBOOKS_DIR):
            return
        files = sorted(f for f in os.listdir(RUNBOOKS_DIR) if f.endswith(".md"))
        if not files:
            return

        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT COUNT(*) FROM runbook_chunks")
                count = cur.fetchone()[0]
                if count == 0:
                    for fname in files:
                        path = os.path.join(RUNBOOKS_DIR, fname)
                        with open(path, "r", encoding="utf-8") as f:
                            content = f.read().strip()
                        title = content.splitlines()[0].lstrip("# ").strip() if content else fname
                        emb = get_embedding(content)
                        cur.execute(
                            """
                            INSERT INTO runbook_chunks (source_file, title, content, embedding)
                            VALUES (%s, %s, %s, %s)
                            """,
                            (fname, title, content, emb),
                        )

                cur.execute("SELECT id, source_file, title, content FROM runbook_chunks ORDER BY id")
                rows = cur.fetchall()

        self.chunks = [
            {"id": r[0], "source_file": r[1], "title": r[2], "content": r[3]}
            for r in rows
        ]
        tokenized_corpus = [_tokenize(c["content"]) for c in self.chunks]
        self.bm25 = BM25Okapi(tokenized_corpus) if tokenized_corpus else None

    def retrieve(self, query: str, top_k: int = 2) -> List[Dict]:
        if not self.chunks:
            self.index_runbooks()
        if not self.chunks:
            return []

        # 1. BM25 scores (normalized 0..1)
        bm25_scores = np.zeros(len(self.chunks), dtype=np.float32)
        if self.bm25 is not None:
            raw_bm25 = np.array(self.bm25.get_scores(_tokenize(query)), dtype=np.float32)
            max_b = float(np.max(raw_bm25))
            if max_b > 0:
                bm25_scores = raw_bm25 / max_b

        # 2. Vector similarity via pgvector (1 - cosine_distance)
        q_emb = get_embedding(query)
        vec_map: Dict[int, float] = {}
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT id, 1 - (embedding <=> %s::vector) AS sim
                    FROM runbook_chunks
                    """,
                    (q_emb,),
                )
                for row_id, sim in cur.fetchall():
                    vec_map[row_id] = max(0.0, float(sim))

        results = []
        for idx, chunk in enumerate(self.chunks):
            v_score = vec_map.get(chunk["id"], 0.0)
            b_score = float(bm25_scores[idx])
            hybrid_score = self.bm25_weight * b_score + self.vector_weight * v_score
            results.append(
                {
                    "source_file": chunk["source_file"],
                    "title": chunk["title"],
                    "content": chunk["content"],
                    "bm25_score": round(b_score, 4),
                    "vector_score": round(v_score, 4),
                    "hybrid_score": round(hybrid_score, 4),
                }
            )

        results.sort(key=lambda x: x["hybrid_score"], reverse=True)
        return results[:top_k]
