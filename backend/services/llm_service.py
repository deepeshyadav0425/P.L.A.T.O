"""Provider-agnostic LLM client supporting Groq Free Tier, Gemini Free Tier, and Ollama offline fallback."""

from __future__ import annotations

import json
from typing import Any, AsyncIterator, Dict, List, Optional, Tuple

import aiohttp

from backend.config.settings import settings


class LLMConfigurationError(RuntimeError):
    """Raised when no LLM provider is configured or reachable."""


def _resolve_provider_order(
    preferred: Optional[str] = None,
    override_groq_key: Optional[str] = None,
    override_gemini_key: Optional[str] = None,
) -> List[str]:
    pref = (preferred or settings.default_provider or "auto").lower()
    groq_key = override_groq_key or settings.groq_api_key
    gemini_key = override_gemini_key or settings.gemini_api_key

    candidates: List[str] = []
    if pref in ("groq", "gemini", "ollama"):
        candidates.append(pref)

    if groq_key and "groq" not in candidates:
        candidates.append("groq")
    if gemini_key and "gemini" not in candidates:
        candidates.append("gemini")
    if "ollama" not in candidates:
        candidates.append("ollama")

    return candidates


async def _stream_groq(
    messages: List[Dict[str, str]],
    api_key: str,
    model: str,
) -> AsyncIterator[str]:
    if not api_key:
        raise LLMConfigurationError("GROQ_API_KEY is not set.")

    url = "https://api.groq.com/openai/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": model,
        "messages": messages,
        "temperature": 0.35,
        "max_tokens": 2048,
        "stream": True,
    }
    timeout = aiohttp.ClientTimeout(total=40, sock_connect=6, sock_read=15)
    async with aiohttp.ClientSession(timeout=timeout) as session:
        async with session.post(url, headers=headers, json=payload) as resp:
            if resp.status >= 400:
                err_text = await resp.text()
                raise RuntimeError(f"Groq API error ({resp.status}): {err_text[:300]}")
            async for raw_line in resp.content:
                line = raw_line.decode("utf-8", errors="ignore").strip()
                if not line.startswith("data:"):
                    continue
                data_str = line[5:].strip()
                if data_str == "[DONE]":
                    break
                try:
                    chunk = json.loads(data_str)
                    delta = chunk["choices"][0]["delta"].get("content", "")
                    if delta:
                        yield delta
                except Exception:
                    continue


async def _stream_gemini(
    messages: List[Dict[str, str]],
    api_key: str,
    model: str,
    image_b64: Optional[str] = None,
    image_mime: str = "image/png",
) -> AsyncIterator[str]:
    if not api_key:
        raise LLMConfigurationError("GEMINI_API_KEY is not set.")

    system_text = "\n\n".join(m["content"] for m in messages if m["role"] == "system")
    contents: List[Dict[str, Any]] = []
    non_system = [m for m in messages if m["role"] != "system"]
    for idx, msg in enumerate(non_system):
        role = "model" if msg["role"] == "assistant" else "user"
        parts: List[Dict[str, Any]] = [{"text": msg["content"]}]
        if image_b64 and idx == len(non_system) - 1 and role == "user":
            clean_b64 = image_b64.split(",", 1)[-1]
            parts.append({"inline_data": {"mime_type": image_mime, "data": clean_b64}})
        contents.append({"role": role, "parts": parts})

    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}"
        f":streamGenerateContent?alt=sse&key={api_key}"
    )
    payload: Dict[str, Any] = {
        "contents": contents,
        "generationConfig": {"temperature": 0.35, "maxOutputTokens": 2048},
    }
    if system_text:
        payload["systemInstruction"] = {"parts": [{"text": system_text}]}

    timeout = aiohttp.ClientTimeout(total=40, sock_connect=6, sock_read=15)
    async with aiohttp.ClientSession(timeout=timeout) as session:
        async with session.post(url, json=payload) as resp:
            if resp.status >= 400:
                err_text = await resp.text()
                raise RuntimeError(f"Gemini API error ({resp.status}): {err_text[:300]}")
            async for raw_line in resp.content:
                line = raw_line.decode("utf-8", errors="ignore").strip()
                if not line.startswith("data:"):
                    continue
                data_str = line[5:].strip()
                try:
                    chunk = json.loads(data_str)
                    candidates = chunk.get("candidates", [])
                    if not candidates:
                        continue
                    parts = candidates[0].get("content", {}).get("parts", [])
                    for part in parts:
                        text = part.get("text", "")
                        if text:
                            yield text
                except Exception:
                    continue


async def _stream_ollama(
    messages: List[Dict[str, str]],
    base_url: str,
    model: str,
) -> AsyncIterator[str]:
    url = f"{base_url.rstrip('/')}/api/chat"
    payload = {
        "model": model,
        "messages": messages,
        "stream": True,
    }
    timeout = aiohttp.ClientTimeout(total=120, connect=3)
    async with aiohttp.ClientSession(timeout=timeout) as session:
        async with session.post(url, json=payload) as resp:
            if resp.status >= 400:
                err_text = await resp.text()
                raise RuntimeError(f"Ollama error ({resp.status}): {err_text[:250]}")
            async for raw_line in resp.content:
                line = raw_line.decode("utf-8", errors="ignore").strip()
                if not line:
                    continue
                try:
                    data = json.loads(line)
                    content = data.get("message", {}).get("content", "")
                    if content:
                        yield content
                    if data.get("done"):
                        break
                except Exception:
                    continue


async def stream_llm_response(
    messages: List[Dict[str, str]],
    preferred_provider: Optional[str] = None,
    override_groq_key: Optional[str] = None,
    override_gemini_key: Optional[str] = None,
    image_b64: Optional[str] = None,
    image_mime: str = "image/png",
    allow_server_keys: bool = True,
) -> Tuple[str, AsyncIterator[str]]:
    """Select the first working free LLM provider and return (provider_label, token_stream)."""
    groq_key = (override_groq_key or "").strip() or (settings.groq_api_key if allow_server_keys else "")
    gemini_key = (override_gemini_key or "").strip() or (settings.gemini_api_key if allow_server_keys else "")

    order = _resolve_provider_order(preferred_provider, groq_key, gemini_key)
    if not allow_server_keys:
        order = [p for p in order if p != "ollama"]
    # If an image is attached and Gemini key exists, prefer Gemini Vision first
    if image_b64 and gemini_key:
        order = ["gemini"] + [p for p in order if p != "gemini"]

    errors: List[str] = []

    for provider in order:
        try:
            if provider == "groq":
                if not groq_key:
                    errors.append("Groq: no GROQ_API_KEY configured")
                    continue
                groq_candidates: List[str] = []
                for gm in (
                    settings.groq_model,
                    "openai/gpt-oss-120b",
                    "qwen/qwen3.8-27b",
                    "openai/gpt-oss-20b",
                ):
                    if gm and gm not in groq_candidates:
                        groq_candidates.append(gm)
                for groq_model in groq_candidates:
                    try:
                        gen = _stream_groq(messages, groq_key, groq_model)
                        first_chunk = await gen.__anext__()

                        async def _chained_groq(
                            first: str = first_chunk, rest: AsyncIterator[str] = gen
                        ) -> AsyncIterator[str]:
                            yield first
                            async for tok in rest:
                                yield tok

                        return f"Groq ({groq_model})", _chained_groq()
                    except Exception as groq_exc:
                        errors.append(f"Groq ({groq_model}): {groq_exc}")
                continue

            if provider == "gemini":
                if not gemini_key:
                    errors.append("Gemini: no GEMINI_API_KEY configured")
                    continue
                gemini_candidates: List[str] = []
                for m in (
                    settings.gemini_model,
                    "gemini-3.8-flash",
                    "gemini-3.5-flash-lite",
                    "gemini-flash-latest",
                ):
                    if m and m not in gemini_candidates:
                        gemini_candidates.append(m)
                for gem_model in gemini_candidates:
                    try:
                        gen = _stream_gemini(messages, gemini_key, gem_model, image_b64, image_mime)
                        first_chunk = await gen.__anext__()

                        async def _chained_gemini(
                            first: str = first_chunk, rest: AsyncIterator[str] = gen
                        ) -> AsyncIterator[str]:
                            yield first
                            async for tok in rest:
                                yield tok

                        return f"Gemini ({gem_model})", _chained_gemini()
                    except Exception as gem_exc:
                        errors.append(f"Gemini ({gem_model}): {gem_exc}")
                continue

            if provider == "ollama" and allow_server_keys:
                gen = _stream_ollama(messages, settings.ollama_base_url, settings.ollama_model)
                first_chunk = await gen.__anext__()

                async def _chained_ollama(first: str = first_chunk, rest: AsyncIterator[str] = gen) -> AsyncIterator[str]:
                    yield first
                    async for tok in rest:
                        yield tok

                return f"Ollama ({settings.ollama_model})", _chained_ollama()

        except StopAsyncIteration:
            errors.append(f"{provider}: empty stream")
        except Exception as exc:
            errors.append(f"{provider}: {exc}")

    detail = " | ".join(errors) if errors else "No LLM provider configured."
    raise LLMConfigurationError(
        "No active free AI provider is currently reachable. "
        "Add a free GROQ_API_KEY (console.groq.com) or GEMINI_API_KEY (aistudio.google.com) "
        "in Settings or `.env`, or start Ollama locally (`ollama run llama3.2`). "
        f"Details: {detail}"
    )


async def generate_complete_text(
    messages: List[Dict[str, str]],
    preferred_provider: Optional[str] = None,
    override_groq_key: Optional[str] = None,
    override_gemini_key: Optional[str] = None,
    allow_server_keys: bool = True,
) -> Tuple[str, str]:
    """Collect full text output for structured tasks (flashcards, quizzes)."""
    provider_label, stream = await stream_llm_response(
        messages=messages,
        preferred_provider=preferred_provider,
        override_groq_key=override_groq_key,
        override_gemini_key=override_gemini_key,
        allow_server_keys=allow_server_keys,
    )
    chunks: List[str] = []
    async for token in stream:
        chunks.append(token)
    return provider_label, "".join(chunks)
