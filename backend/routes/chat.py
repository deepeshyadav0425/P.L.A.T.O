"""Chat history CRUD and real-time SSE streaming chat endpoint."""

from __future__ import annotations

import json
import time
import uuid
from typing import Any, AsyncIterator, Dict, List, Optional

import aiohttp
from fastapi import APIRouter, Depends, File, Header, HTTPException, UploadFile
from fastapi.responses import PlainTextResponse, Response, StreamingResponse
from pydantic import BaseModel

from backend.config.settings import settings
from backend.db.database import db_session, utc_now_iso
from backend.routes.auth import get_current_user, verify_demo_access
from backend.services.llm_service import LLMConfigurationError, stream_llm_response
from backend.services.prompt_router import build_system_prompt
from backend.services.rag_service import retrieve_document_context
from backend.services.web_search_service import search_live_sources, should_trigger_web_search

router = APIRouter(prefix="/api/chat", tags=["chat"])


class ChatStreamRequest(BaseModel):
    conversation_id: Optional[str] = None
    message: str
    mode: str = "deep"  # direct | deep | exam | tutor | code
    subject: str = "General"
    use_web_search: bool = False
    strict_pdf_only: bool = False
    document_ids: Optional[List[str]] = None
    provider: Optional[str] = None
    image_b64: Optional[str] = None
    image_mime: str = "image/png"


def _sse(event: str, data: Any) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


@router.get("/conversations")
def list_conversations(q: str = "", user: dict = Depends(get_current_user)) -> dict:
    with db_session() as conn:
        if q.strip():
            like_q = f"%{q.strip()}%"
            rows = conn.execute(
                """
                SELECT DISTINCT c.id, c.title, c.subject, c.mode, c.created_at, c.updated_at
                FROM conversations c
                LEFT JOIN messages m ON m.conversation_id = c.id
                WHERE c.user_id = ? AND (c.title LIKE ? OR c.subject LIKE ? OR m.content LIKE ?)
                ORDER BY c.updated_at DESC
                """,
                (user["id"], like_q, like_q, like_q),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT id, title, subject, mode, created_at, updated_at
                FROM conversations
                WHERE user_id = ?
                ORDER BY updated_at DESC
                """,
                (user["id"],),
            ).fetchall()
    return {"conversations": [dict(r) for r in rows]}


@router.get("/conversations/{conversation_id}")
def get_conversation(conversation_id: str, user: dict = Depends(get_current_user)) -> dict:
    with db_session() as conn:
        conv = conn.execute(
            "SELECT * FROM conversations WHERE id = ? AND user_id = ?",
            (conversation_id, user["id"]),
        ).fetchone()
        if not conv:
            raise HTTPException(status_code=404, detail="Conversation not found.")
        msgs = conn.execute(
            """
            SELECT id, role, content, mode, citations_json, telemetry_json, created_at
            FROM messages
            WHERE conversation_id = ?
            ORDER BY created_at ASC
            """,
            (conversation_id,),
        ).fetchall()

    messages = []
    for m in msgs:
        item = dict(m)
        item["citations"] = json.loads(item.pop("citations_json", "[]"))
        item["telemetry"] = json.loads(item.pop("telemetry_json", "{}"))
        messages.append(item)

    return {"conversation": dict(conv), "messages": messages}


@router.delete("/conversations/{conversation_id}")
def delete_conversation(conversation_id: str, user: dict = Depends(get_current_user)) -> dict:
    with db_session() as conn:
        conn.execute("DELETE FROM messages WHERE conversation_id = ?", (conversation_id,))
        conn.execute(
            "DELETE FROM conversations WHERE id = ? AND user_id = ?",
            (conversation_id, user["id"]),
        )
    return {"deleted": True}


@router.get("/conversations/{conversation_id}/export")
def export_conversation_markdown(conversation_id: str, user: dict = Depends(get_current_user)) -> PlainTextResponse:
    data = get_conversation(conversation_id, user)
    conv = data["conversation"]
    lines = [f"# {conv['title']}", f"**Subject:** {conv['subject']}  ", ""]
    for msg in data["messages"]:
        speaker = "Student" if msg["role"] == "user" else "P.L.A.T.O AI"
        lines.append(f"## {speaker}")
        lines.append(msg["content"])
        if msg["citations"]:
            lines.append("\n**Sources:**")
            for c in msg["citations"]:
                url_part = f" ({c['url']})" if c.get("url") else ""
                lines.append(f"- [{c['index']}] {c['title']}{url_part}")
        lines.append("\n---\n")
    safe_name = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in conv["title"])[:40]
    return PlainTextResponse(
        content="\n".join(lines),
        media_type="text/markdown",
        headers={"Content-Disposition": f'attachment; filename="{safe_name or "plato_chat"}.md"'},
    )


@router.post("/stream")
async def stream_chat(
    body: ChatStreamRequest,
    user: dict = Depends(get_current_user),
    x_groq_key: Optional[str] = Header(default=None),
    x_gemini_key: Optional[str] = Header(default=None),
    x_access_code: Optional[str] = Header(default=None),
) -> StreamingResponse:
    allow_server_keys = verify_demo_access(x_access_code, x_groq_key, x_gemini_key)
    user_text = body.message.strip()
    if not user_text:
        raise HTTPException(status_code=400, detail="Message cannot be empty.")

    now = utc_now_iso()
    conv_id = body.conversation_id or str(uuid.uuid4())

    # Ensure conversation exists and fetch short conversation memory
    history: List[Dict[str, str]] = []
    with db_session() as conn:
        conv = conn.execute(
            "SELECT id FROM conversations WHERE id = ? AND user_id = ?", (conv_id, user["id"])
        ).fetchone()
        if not conv:
            title = user_text[:58] + ("..." if len(user_text) > 58 else "")
            conn.execute(
                """
                INSERT INTO conversations (id, user_id, title, subject, mode, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (conv_id, user["id"], title, body.subject.strip() or "General", body.mode, now, now),
            )
        else:
            prev_rows = conn.execute(
                """
                SELECT role, content FROM messages
                WHERE conversation_id = ?
                ORDER BY created_at DESC LIMIT 8
                """,
                (conv_id,),
            ).fetchall()
            history = [{"role": r["role"], "content": r["content"]} for r in reversed(prev_rows)]
            conn.execute(
                "UPDATE conversations SET updated_at = ?, mode = ? WHERE id = ?",
                (now, body.mode, conv_id),
            )

        user_msg_id = str(uuid.uuid4())
        conn.execute(
            """
            INSERT INTO messages (id, conversation_id, role, content, mode, citations_json, telemetry_json, created_at)
            VALUES (?, ?, 'user', ?, ?, '[]', '{}', ?)
            """,
            (user_msg_id, conv_id, user_text, body.mode, now),
        )

    async def event_generator() -> AsyncIterator[str]:
        started = time.perf_counter()
        yield _sse("meta", {"conversation_id": conv_id, "stage": "retrieving"})

        # 1) Retrieve student document context (RAG)
        rag_res = retrieve_document_context(
            query=user_text,
            user_id=user["id"],
            document_ids=body.document_ids,
            top_k=settings.rag_top_k,
        )
        citations: List[Dict[str, Any]] = list(rag_res["citations"])

        # 2) Retrieve free live web/Wikipedia/arXiv sources when needed (unless Strict PDF-Only)
        used_web = False
        if not body.strict_pdf_only and settings.enable_web_search and should_trigger_web_search(
            user_text, explicit_web=body.use_web_search
        ):
            web_hits = search_live_sources(user_text)
            next_idx = len(citations) + 1
            for item in web_hits:
                citations.append({"index": next_idx, **item})
                next_idx += 1
            used_web = len(web_hits) > 0

        # Emit retrieved citations immediately so UI can show them while generating
        yield _sse("citations", {"citations": citations})

        # Handle strict PDF-only guard if zero chunks matched
        if body.strict_pdf_only and not rag_res["has_hits"]:
            msg_out = (
                "**Strict PDF-Only Mode is active**, and no matching passages were found in your uploaded "
                "study documents for this query.\n\n"
                "- Upload relevant PDF/TXT notes in the left Knowledge Library, or\n"
                "- Toggle off **Strict PDF-Only** to allow general academic knowledge & live web search."
            )
            telemetry = {
                "source": "Strict PDF-Only Guard",
                "provider": "Local RAG Filter",
                "confidence_pct": 0,
                "latency_ms": int((time.perf_counter() - started) * 1000),
                "tokens_est": len(msg_out.split()),
            }
            with db_session() as conn:
                conn.execute(
                    """
                    INSERT INTO messages (id, conversation_id, role, content, mode, citations_json, telemetry_json, created_at)
                    VALUES (?, ?, 'assistant', ?, ?, '[]', ?, ?)
                    """,
                    (str(uuid.uuid4()), conv_id, msg_out, body.mode, json.dumps(telemetry), utc_now_iso()),
                )
            yield _sse("token", {"text": msg_out})
            yield _sse("done", {"conversation_id": conv_id, "telemetry": telemetry})
            return

        system_prompt = build_system_prompt(
            mode=body.mode,
            citations=citations,
            strict_pdf_only=body.strict_pdf_only,
        )
        llm_messages = [{"role": "system", "content": system_prompt}] + history + [
            {"role": "user", "content": user_text}
        ]

        try:
            provider_label, token_stream = await stream_llm_response(
                messages=llm_messages,
                preferred_provider=body.provider,
                override_groq_key=x_groq_key,
                override_gemini_key=x_gemini_key,
                image_b64=body.image_b64,
                image_mime=body.image_mime,
                allow_server_keys=allow_server_keys,
            )
        except LLMConfigurationError as exc:
            yield _sse("error", {"message": str(exc)})
            return
        except Exception as exc:
            yield _sse("error", {"message": f"Generation failed: {exc}"})
            return

        full_answer_parts: List[str] = []
        try:
            async for token in token_stream:
                full_answer_parts.append(token)
                yield _sse("token", {"text": token})
        except Exception as exc:
            yield _sse("error", {"message": f"Stream interrupted: {exc}"})
            return

        full_answer = "".join(full_answer_parts)
        latency_ms = int((time.perf_counter() - started) * 1000)

        sources_used = []
        if rag_res["has_hits"]:
            sources_used.append("Uploaded Docs (RAG)")
        if used_web:
            sources_used.append("Live Web/arXiv")
        if not sources_used:
            sources_used.append("LLM Knowledge")

        telemetry = {
            "source": " + ".join(sources_used),
            "provider": provider_label,
            "confidence_pct": rag_res["best_confidence_pct"] if rag_res["has_hits"] else (85 if used_web else None),
            "latency_ms": latency_ms,
            "tokens_est": max(1, int(len(full_answer.split()) * 1.33)),
        }

        with db_session() as conn:
            conn.execute(
                """
                INSERT INTO messages (id, conversation_id, role, content, mode, citations_json, telemetry_json, created_at)
                VALUES (?, ?, 'assistant', ?, ?, ?, ?, ?)
                """,
                (
                    str(uuid.uuid4()),
                    conv_id,
                    full_answer,
                    body.mode,
                    json.dumps(citations),
                    json.dumps(telemetry),
                    utc_now_iso(),
                ),
            )

        yield _sse("done", {"conversation_id": conv_id, "telemetry": telemetry})

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


class TTSRequest(BaseModel):
    text: str


@router.post("/tts")
async def synthesize_speech(
    body: TTSRequest,
    _: dict = Depends(get_current_user),
) -> Response:
    """Free neural text-to-speech via Microsoft Edge Read-Aloud (zero API keys)."""
    clean_text = body.text.strip()
    if not clean_text:
        raise HTTPException(status_code=400, detail="Text for read-aloud cannot be empty.")

    try:
        import edge_tts  # type: ignore

        communicate = edge_tts.Communicate(clean_text[:1800], "en-US-AriaNeural")
        chunks = [
            chunk["data"]
            async for chunk in communicate.stream()
            if chunk.get("type") == "audio" and chunk.get("data")
        ]
        audio_bytes = b"".join(chunks)
        if not audio_bytes:
            raise RuntimeError("Empty TTS audio stream")
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Cloud TTS unavailable: {exc}") from exc

    return Response(content=audio_bytes, media_type="audio/mpeg")


@router.post("/transcribe")
async def transcribe_audio(
    file: UploadFile = File(...),
    _: dict = Depends(get_current_user),
    x_groq_key: Optional[str] = Header(default=None),
    x_gemini_key: Optional[str] = Header(default=None),
    x_access_code: Optional[str] = Header(default=None),
) -> dict:
    """Transcribe recorded microphone audio via Groq's free whisper-large-v3-turbo."""
    allow_server_keys = verify_demo_access(x_access_code, x_groq_key, x_gemini_key)
    groq_key = (x_groq_key or "").strip() or (settings.groq_api_key if allow_server_keys else "")
    if not groq_key:
        raise HTTPException(
            status_code=503,
            detail="Voice fallback transcription requires a Groq API key in .env or Settings.",
        )

    audio_bytes = await file.read()
    if not audio_bytes:
        raise HTTPException(status_code=400, detail="Recorded audio is empty.")
    if len(audio_bytes) > 10 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Audio clip exceeds 10 MB limit.")

    form = aiohttp.FormData()
    form.add_field(
        "file",
        audio_bytes,
        filename=file.filename or "voice.webm",
        content_type=file.content_type or "audio/webm",
    )
    form.add_field("model", "whisper-large-v3-turbo")

    timeout = aiohttp.ClientTimeout(total=30)
    async with aiohttp.ClientSession(timeout=timeout) as session:
        async with session.post(
            "https://api.groq.com/openai/v1/audio/transcriptions",
            headers={"Authorization": f"Bearer {groq_key}"},
            data=form,
        ) as resp:
            if resp.status >= 400:
                err = await resp.text()
                raise HTTPException(status_code=502, detail=f"Whisper transcription failed: {err[:220]}")
            data = await resp.json()

    return {"text": (data.get("text") or "").strip()}
