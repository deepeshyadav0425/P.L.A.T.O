"""Retrieval-Augmented Generation (RAG) service for student study documents."""

from __future__ import annotations

import uuid
from typing import Any, Dict, List, Optional

from backend.config.settings import settings
from backend.db.database import db_session, utc_now_iso
from backend.db.vector_store import index_document_chunks, search_chunks
from backend.services.pdf_parser import chunk_pages, extract_pages


def ingest_document(
    user_id: str,
    filename: str,
    raw_bytes: bytes,
    subject: str = "General",
) -> Dict[str, Any]:
    """Parse, chunk, store, and index an uploaded student document."""
    pages = extract_pages(filename, raw_bytes)
    if not pages:
        raise ValueError("No readable text could be extracted from this file.")

    chunks = chunk_pages(pages)
    doc_id = str(uuid.uuid4())
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else "txt"
    now = utc_now_iso()

    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO documents (id, user_id, filename, subject, file_type, page_count, chunk_count, is_demo, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?)
            """,
            (doc_id, user_id, filename, subject or "General", ext, len(pages), len(chunks), now),
        )

    index_document_chunks(doc_id, chunks)
    return {
        "id": doc_id,
        "filename": filename,
        "subject": subject or "General",
        "file_type": ext,
        "page_count": len(pages),
        "chunk_count": len(chunks),
        "created_at": now,
    }


def retrieve_document_context(
    query: str,
    user_id: str,
    document_ids: Optional[List[str]] = None,
    top_k: int | None = None,
) -> Dict[str, Any]:
    """Retrieve ranked document chunks and format citations + groundedness telemetry."""
    k = top_k or settings.rag_top_k
    hits = search_chunks(query=query, user_id=user_id, document_ids=document_ids, top_k=k)
    citations: List[Dict[str, Any]] = []
    for idx, hit in enumerate(hits, start=1):
        citations.append(
            {
                "index": idx,
                "type": "document",
                "title": f"{hit['filename']} (p. {hit['page_number']})",
                "subject": hit["subject"],
                "document_id": hit["document_id"],
                "page_number": hit["page_number"],
                "snippet": hit["content"],
                "confidence_pct": hit["confidence_pct"],
                "url": None,
            }
        )

    best_confidence = max((c["confidence_pct"] for c in citations), default=0)
    return {
        "citations": citations,
        "best_confidence_pct": best_confidence,
        "has_hits": len(citations) > 0,
    }
