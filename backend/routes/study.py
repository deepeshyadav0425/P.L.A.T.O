"""Study tools routes: SM-2 flashcards, AI quiz generation, Knowledge Vault, exports, and Pomodoro tracker."""

from __future__ import annotations

import csv
import io
import json
import re
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel

from backend.db.database import db_session, utc_now_iso
from backend.routes.auth import get_current_user, verify_demo_access
from backend.services.llm_service import LLMConfigurationError, generate_complete_text
from backend.services.rag_service import retrieve_document_context

router = APIRouter(prefix="/api/study", tags=["study"])


class FlashcardCreate(BaseModel):
    subject: str = "General"
    front: str
    back: str


class FlashcardReview(BaseModel):
    quality: int  # 1=Again, 2=Hard, 3=Good, 4=Easy


class GenerateArtifactsRequest(BaseModel):
    artifact_type: str = "flashcards"  # flashcards | quiz
    topic: str = ""
    subject: str = "General"
    source_text: str = ""
    count: int = 5
    provider: Optional[str] = None


class VaultCreate(BaseModel):
    subject: str = "General"
    title: str
    content: str
    citations: List[Dict[str, Any]] = []


class StudySessionLog(BaseModel):
    subject: str = "General"
    minutes: int = 25
    session_type: str = "pomodoro"


def _sm2_update(repetitions: int, interval_days: int, ease_factor: float, quality_rating: int) -> tuple[int, int, float]:
    """Classic SuperMemo SM-2 algorithm mapped from 1..4 UI buttons to 0..5 SM-2 scale."""
    q_map = {1: 1, 2: 3, 3: 4, 4: 5}
    q = q_map.get(quality_rating, 4)

    if q < 3:
        new_reps = 0
        new_interval = 1
    else:
        if repetitions == 0:
            new_interval = 1
        elif repetitions == 1:
            new_interval = 6
        else:
            new_interval = max(1, round(interval_days * ease_factor))
        new_reps = repetitions + 1

    new_ease = ease_factor + (0.1 - (5 - q) * (0.08 + (5 - q) * 0.02))
    new_ease = max(1.3, round(new_ease, 2))
    return new_reps, new_interval, new_ease


@router.get("/flashcards")
def list_flashcards(user: dict = Depends(get_current_user)) -> dict:
    with db_session() as conn:
        rows = conn.execute(
            """
            SELECT id, subject, front, back, repetitions, interval_days, ease_factor, due_at, created_at
            FROM flashcards
            WHERE user_id = ?
            ORDER BY due_at ASC, created_at DESC
            """,
            (user["id"],),
        ).fetchall()
    return {"flashcards": [dict(r) for r in rows]}


@router.post("/flashcards")
def create_flashcard(body: FlashcardCreate, user: dict = Depends(get_current_user)) -> dict:
    card_id = str(uuid.uuid4())
    now = utc_now_iso()
    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO flashcards (id, user_id, subject, front, back, repetitions, interval_days, ease_factor, due_at, created_at)
            VALUES (?, ?, ?, ?, ?, 0, 1, 2.5, ?, ?)
            """,
            (card_id, user["id"], body.subject.strip() or "General", body.front.strip(), body.back.strip(), now, now),
        )
        row = conn.execute("SELECT * FROM flashcards WHERE id = ?", (card_id,)).fetchone()
    return {"flashcard": dict(row)}


@router.post("/flashcards/{card_id}/review")
def review_flashcard(card_id: str, body: FlashcardReview, user: dict = Depends(get_current_user)) -> dict:
    with db_session() as conn:
        card = conn.execute(
            "SELECT * FROM flashcards WHERE id = ? AND user_id = ?", (card_id, user["id"])
        ).fetchone()
        if not card:
            raise HTTPException(status_code=404, detail="Flashcard not found.")

        reps, interval, ease = _sm2_update(
            card["repetitions"], card["interval_days"], card["ease_factor"], body.quality
        )
        due_dt = datetime.now(timezone.utc) + timedelta(days=interval if body.quality > 1 else 0)
        due_iso = due_dt.isoformat()

        conn.execute(
            """
            UPDATE flashcards
            SET repetitions = ?, interval_days = ?, ease_factor = ?, due_at = ?
            WHERE id = ?
            """,
            (reps, interval, ease, due_iso, card_id),
        )
        updated = conn.execute("SELECT * FROM flashcards WHERE id = ?", (card_id,)).fetchone()
    return {"flashcard": dict(updated)}


@router.delete("/flashcards/{card_id}")
def delete_flashcard(card_id: str, user: dict = Depends(get_current_user)) -> dict:
    with db_session() as conn:
        conn.execute("DELETE FROM flashcards WHERE id = ? AND user_id = ?", (card_id, user["id"]))
    return {"deleted": True}


@router.get("/flashcards/export/anki")
def export_flashcards_anki(user: dict = Depends(get_current_user)) -> PlainTextResponse:
    with db_session() as conn:
        rows = conn.execute(
            "SELECT front, back, subject FROM flashcards WHERE user_id = ? ORDER BY subject, created_at",
            (user["id"],),
        ).fetchall()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Front", "Back", "Tags"])
    for r in rows:
        writer.writerow([r["front"], r["back"], r["subject"].replace(" ", "_")])
    return PlainTextResponse(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="plato_anki_flashcards.csv"'},
    )


@router.post("/generate")
async def generate_study_artifacts(
    body: GenerateArtifactsRequest,
    user: dict = Depends(get_current_user),
    x_groq_key: Optional[str] = Header(default=None),
    x_gemini_key: Optional[str] = Header(default=None),
    x_access_code: Optional[str] = Header(default=None),
) -> dict:
    """Use active LLM + optional RAG context to generate Flashcards or MCQ Quizzes."""
    allow_server_keys = verify_demo_access(x_access_code, x_groq_key, x_gemini_key)
    count = max(2, min(10, body.count))
    context_text = body.source_text.strip()
    if not context_text and body.topic.strip():
        rag = retrieve_document_context(body.topic.strip(), user["id"], top_k=4)
        if rag["citations"]:
            context_text = "\n\n".join(c["snippet"] for c in rag["citations"])

    target = body.topic.strip() or "the provided study material"
    if body.artifact_type == "quiz":
        system = (
            "Return ONLY valid JSON (no markdown fences) as an array of MCQ objects: "
            '[{"question":"...","options":["A","B","C","D"],"correct_index":0,"explanation":"..."}].'
        )
        prompt = f"Generate {count} challenging university-level multiple-choice questions on '{target}'.\n\nContext:\n{context_text[:3500]}"
    else:
        system = (
            "Return ONLY valid JSON (no markdown fences) as an array of flashcard objects: "
            '[{"front":"concise question or concept","back":"clear accurate answer"}].'
        )
        prompt = f"Generate {count} high-yield active-recall flashcards on '{target}'.\n\nContext:\n{context_text[:3500]}"

    try:
        provider, raw_output = await generate_complete_text(
            messages=[{"role": "system", "content": system}, {"role": "user", "content": prompt}],
            preferred_provider=body.provider,
            override_groq_key=x_groq_key,
            override_gemini_key=x_gemini_key,
            allow_server_keys=allow_server_keys,
        )
    except LLMConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw_output.strip(), flags=re.IGNORECASE)
    match = re.search(r"\[.*\]", cleaned, flags=re.DOTALL)
    json_str = match.group(0) if match else cleaned
    try:
        items = json.loads(json_str)
    except json.JSONDecodeError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Model returned non-JSON artifact output. Try again. Raw preview: {raw_output[:160]}",
        ) from exc

    if body.artifact_type == "flashcards":
        now = utc_now_iso()
        saved: List[dict] = []
        with db_session() as conn:
            for card in items[:count]:
                front = str(card.get("front", "")).strip()
                back = str(card.get("back", "")).strip()
                if not front or not back:
                    continue
                cid = str(uuid.uuid4())
                conn.execute(
                    """
                    INSERT INTO flashcards (id, user_id, subject, front, back, repetitions, interval_days, ease_factor, due_at, created_at)
                    VALUES (?, ?, ?, ?, ?, 0, 1, 2.5, ?, ?)
                    """,
                    (cid, user["id"], body.subject.strip() or "General", front, back, now, now),
                )
                saved.append({"id": cid, "subject": body.subject.strip() or "General", "front": front, "back": back})
        return {"artifact_type": "flashcards", "provider": provider, "items": saved}

    return {"artifact_type": "quiz", "provider": provider, "items": items[:count]}


@router.get("/vault")
def list_vault(user: dict = Depends(get_current_user)) -> dict:
    with db_session() as conn:
        rows = conn.execute(
            """
            SELECT id, subject, title, content, citations_json, created_at
            FROM vault_items
            WHERE user_id = ?
            ORDER BY created_at DESC
            """,
            (user["id"],),
        ).fetchall()
    items = []
    for r in rows:
        d = dict(r)
        d["citations"] = json.loads(d.pop("citations_json", "[]"))
        items.append(d)
    return {"items": items}


@router.post("/vault")
def add_vault_item(body: VaultCreate, user: dict = Depends(get_current_user)) -> dict:
    item_id = str(uuid.uuid4())
    now = utc_now_iso()
    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO vault_items (id, user_id, subject, title, content, citations_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                item_id,
                user["id"],
                body.subject.strip() or "General",
                body.title.strip() or "Saved Note",
                body.content,
                json.dumps(body.citations),
                now,
            ),
        )
    return {"item": {"id": item_id, "subject": body.subject, "title": body.title, "created_at": now}}


@router.delete("/vault/{item_id}")
def delete_vault_item(item_id: str, user: dict = Depends(get_current_user)) -> dict:
    with db_session() as conn:
        conn.execute("DELETE FROM vault_items WHERE id = ? AND user_id = ?", (item_id, user["id"]))
    return {"deleted": True}


@router.get("/sessions")
def list_study_sessions(user: dict = Depends(get_current_user)) -> dict:
    with db_session() as conn:
        rows = conn.execute(
            """
            SELECT subject, SUM(minutes) AS total_minutes, COUNT(*) AS sessions_count
            FROM study_sessions
            WHERE user_id = ?
            GROUP BY subject
            ORDER BY total_minutes DESC
            """,
            (user["id"],),
        ).fetchall()
        recent = conn.execute(
            """
            SELECT id, subject, minutes, session_type, created_at
            FROM study_sessions
            WHERE user_id = ?
            ORDER BY created_at DESC
            LIMIT 15
            """,
            (user["id"],),
        ).fetchall()
    return {
        "by_subject": [dict(r) for r in rows],
        "recent": [dict(r) for r in recent],
    }


@router.post("/sessions")
def log_study_session(body: StudySessionLog, user: dict = Depends(get_current_user)) -> dict:
    sid = str(uuid.uuid4())
    now = utc_now_iso()
    mins = max(1, min(240, body.minutes))
    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO study_sessions (id, user_id, subject, minutes, session_type, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (sid, user["id"], body.subject.strip() or "General", mins, body.session_type, now),
        )
    return {"session": {"id": sid, "subject": body.subject, "minutes": mins, "created_at": now}}
