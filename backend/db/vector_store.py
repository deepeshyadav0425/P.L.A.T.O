"""Local persistent vector store using scikit-learn TF-IDF + cosine similarity.

Works 100% offline with zero external vector DB server or heavy GPU dependencies,
making it ideal for both local student laptops and free-tier cloud containers.
"""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from backend.db.database import db_session


def _tokenize_fallback(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]{2,}", text.lower()))


def search_chunks(
    query: str,
    user_id: str,
    document_ids: Optional[List[str]] = None,
    top_k: int = 5,
) -> List[Dict[str, Any]]:
    """Return top-k document chunks ranked by cosine similarity with confidence %."""
    if not query.strip():
        return []

    with db_session() as conn:
        sql = """
            SELECT c.id, c.document_id, c.page_number, c.chunk_index, c.content,
                   d.filename, d.subject, d.is_demo
            FROM document_chunks c
            JOIN documents d ON d.id = c.document_id
            WHERE (d.user_id = ? OR d.is_demo = 1)
        """
        params: List[Any] = [user_id]
        if document_ids:
            placeholders = ",".join("?" for _ in document_ids)
            sql += f" AND d.id IN ({placeholders})"
            params.extend(document_ids)

        rows = conn.execute(sql, params).fetchall()

    if not rows:
        return []

    corpus = [row["content"] for row in rows]
    try:
        vectorizer = TfidfVectorizer(
            stop_words="english",
            ngram_range=(1, 2),
            max_features=8000,
        )
        matrix = vectorizer.fit_transform(corpus + [query])
        chunk_vecs = matrix[:-1]
        query_vec = matrix[-1]
        sims = cosine_similarity(query_vec, chunk_vecs).flatten()
    except ValueError:
        # Handle edge case where stop-word filtering empties vocabulary
        q_tokens = _tokenize_fallback(query)
        sims = np.array(
            [
                len(q_tokens & _tokenize_fallback(text)) / max(1, len(q_tokens))
                for text in corpus
            ],
            dtype=float,
        )

    # Boost slight lexical overlap so exact acronyms (e.g. ACID, CPU, B-Tree) rank high
    q_terms = _tokenize_fallback(query)
    scored: List[Dict[str, Any]] = []
    for idx, row in enumerate(rows):
        base_sim = float(sims[idx])
        c_terms = _tokenize_fallback(row["content"])
        overlap = len(q_terms & c_terms) / max(1, len(q_terms))
        combined = min(0.99, (0.78 * base_sim) + (0.22 * overlap))
        if combined <= 0.14:
            continue
        scored.append(
            {
                "chunk_id": row["id"],
                "document_id": row["document_id"],
                "filename": row["filename"],
                "subject": row["subject"],
                "page_number": row["page_number"],
                "chunk_index": row["chunk_index"],
                "content": row["content"],
                "score": round(combined, 4),
                "confidence_pct": min(99, max(12, int(round(combined * 100)))),
                "is_demo": bool(row["is_demo"]),
            }
        )

    scored.sort(key=lambda item: item["score"], reverse=True)
    return scored[:top_k]


def _write_chunks(conn: Any, document_id: str, chunks: List[Dict[str, Any]]) -> int:
    conn.execute("DELETE FROM document_chunks WHERE document_id = ?", (document_id,))
    for idx, chunk in enumerate(chunks):
        conn.execute(
            """
            INSERT INTO document_chunks (id, document_id, page_number, chunk_index, content, embedding_json)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                chunk["id"],
                document_id,
                int(chunk.get("page_number", 1)),
                idx,
                chunk["content"],
                json.dumps([]),
            ),
        )
    return len(chunks)


def index_document_chunks(document_id: str, chunks: List[Dict[str, Any]], conn: Any = None) -> int:
    """Persist chunk records into SQLite for fast retrieval."""
    if conn is not None:
        return _write_chunks(conn, document_id, chunks)
    with db_session() as new_conn:
        return _write_chunks(new_conn, document_id, chunks)
