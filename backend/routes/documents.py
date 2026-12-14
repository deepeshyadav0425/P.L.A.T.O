"""Document upload, listing, chunk inspection, and deletion routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from backend.config.settings import settings
from backend.db.database import db_session
from backend.routes.auth import get_current_user
from backend.services.rag_service import ingest_document

router = APIRouter(prefix="/api/documents", tags=["documents"])

ALLOWED_EXTENSIONS = {"pdf", "txt", "md", "csv"}


@router.get("")
def list_documents(user: dict = Depends(get_current_user)) -> dict:
    with db_session() as conn:
        rows = conn.execute(
            """
            SELECT id, filename, subject, file_type, page_count, chunk_count, is_demo, created_at
            FROM documents
            WHERE user_id = ? OR is_demo = 1
            ORDER BY is_demo ASC, created_at DESC
            """,
            (user["id"],),
        ).fetchall()
    return {"documents": [dict(r) for r in rows]}


@router.post("/upload")
async def upload_document(
    file: UploadFile = File(...),
    subject: str = Form(default="General"),
    user: dict = Depends(get_current_user),
) -> dict:
    filename = file.filename or "notes.txt"
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type '.{ext}'. Allowed: {', '.join(sorted(ALLOWED_EXTENSIONS))}.",
        )

    raw_bytes = await file.read()
    max_bytes = settings.max_upload_mb * 1024 * 1024
    if len(raw_bytes) > max_bytes:
        raise HTTPException(status_code=413, detail=f"File exceeds {settings.max_upload_mb} MB limit.")
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")

    try:
        doc = ingest_document(
            user_id=user["id"],
            filename=filename,
            raw_bytes=raw_bytes,
            subject=subject.strip() or "General",
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return {"document": doc}


@router.get("/{document_id}/chunks")
def get_document_chunks(document_id: str, user: dict = Depends(get_current_user)) -> dict:
    with db_session() as conn:
        doc = conn.execute(
            "SELECT id, filename, subject FROM documents WHERE id = ? AND (user_id = ? OR is_demo = 1)",
            (document_id, user["id"]),
        ).fetchone()
        if not doc:
            raise HTTPException(status_code=404, detail="Document not found.")
        chunks = conn.execute(
            """
            SELECT id, page_number, chunk_index, content
            FROM document_chunks
            WHERE document_id = ?
            ORDER BY chunk_index ASC
            """,
            (document_id,),
        ).fetchall()
    return {"document": dict(doc), "chunks": [dict(c) for c in chunks]}


@router.delete("/{document_id}")
def delete_document(document_id: str, user: dict = Depends(get_current_user)) -> dict:
    with db_session() as conn:
        doc = conn.execute(
            "SELECT id, is_demo FROM documents WHERE id = ? AND user_id = ?",
            (document_id, user["id"]),
        ).fetchone()
        if not doc:
            raise HTTPException(status_code=404, detail="Document not found.")
        if doc["is_demo"]:
            raise HTTPException(status_code=400, detail="Built-in demo study pack cannot be deleted.")
        conn.execute("DELETE FROM document_chunks WHERE document_id = ?", (document_id,))
        conn.execute("DELETE FROM documents WHERE id = ?", (document_id,))
    return {"deleted": True, "id": document_id}
