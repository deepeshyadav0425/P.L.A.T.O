"""Document parsing and overlapping semantic chunking for PDF, TXT, MD, and CSV files."""

from __future__ import annotations

import io
import re
import uuid
from typing import Dict, List, Tuple

from pypdf import PdfReader

from backend.config.settings import settings


def _clean_text(text: str) -> str:
    text = text.replace("\x00", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def extract_pages(filename: str, raw_bytes: bytes) -> List[Tuple[int, str]]:
    """Extract (page_number, clean_text) tuples from supported file formats."""
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else "txt"
    pages: List[Tuple[int, str]] = []

    if ext == "pdf":
        reader = PdfReader(io.BytesIO(raw_bytes))
        for idx, page in enumerate(reader.pages, start=1):
            text = _clean_text(page.extract_text() or "")
            if text:
                pages.append((idx, text))
    else:
        decoded = raw_bytes.decode("utf-8", errors="replace")
        cleaned = _clean_text(decoded)
        if cleaned:
            pages.append((1, cleaned))

    return pages


def chunk_pages(
    pages: List[Tuple[int, str]],
    chunk_size: int | None = None,
    overlap: int | None = None,
) -> List[Dict[str, object]]:
    """Split extracted pages into overlapping sentence-aware chunks."""
    size = chunk_size or settings.rag_chunk_size
    ov = overlap or settings.rag_chunk_overlap
    chunks: List[Dict[str, object]] = []

    for page_num, page_text in pages:
        if len(page_text) <= size:
            chunks.append(
                {
                    "id": str(uuid.uuid4()),
                    "page_number": page_num,
                    "content": page_text,
                }
            )
            continue

        start = 0
        text_len = len(page_text)
        while start < text_len:
            end = min(text_len, start + size)
            if end < text_len:
                # Prefer breaking near sentence boundary or whitespace
                boundary = max(
                    page_text.rfind(". ", start + size // 2, end),
                    page_text.rfind("\n", start + size // 2, end),
                    page_text.rfind(" ", start + size // 2, end),
                )
                if boundary > start:
                    end = boundary + 1

            piece = page_text[start:end].strip()
            if piece:
                chunks.append(
                    {
                        "id": str(uuid.uuid4()),
                        "page_number": page_num,
                        "content": piece,
                    }
                )
            if end >= text_len:
                break
            start = max(start + 1, end - ov)

    return chunks
