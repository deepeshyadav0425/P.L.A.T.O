"""Application settings loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import List


BASE_DIR = Path(__file__).resolve().parents[2]


def load_dotenv_file() -> None:
    """Lightweight .env parser so zero extra dependency is required."""
    for candidate in (BASE_DIR / ".env", BASE_DIR / "backend" / "config" / ".env"):
        if not candidate.exists():
            continue
        for raw_line in candidate.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            key = key.strip()
            val = val.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = val


load_dotenv_file()

DATA_DIR = Path(os.getenv("SCHOLARIUM_DATA_DIR", BASE_DIR / "data"))
UPLOAD_DIR = DATA_DIR / "uploads"


def _split_csv(value: str) -> List[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


@dataclass(frozen=True)
class Settings:
    app_name: str = field(default_factory=lambda: os.getenv("APP_NAME", "P.L.A.T.O"))
    environment: str = field(default_factory=lambda: os.getenv("ENVIRONMENT", "development"))
    port: int = field(default_factory=lambda: int(os.getenv("PORT", "8000")))

    # Security & Auth
    secret_key: str = field(
        default_factory=lambda: os.getenv("SECRET_KEY", "scholarium-dev-secret-change-in-prod")
    )
    token_ttl_hours: int = field(default_factory=lambda: int(os.getenv("TOKEN_TTL_HOURS", "168")))
    demo_access_code: str = field(default_factory=lambda: os.getenv("DEMO_ACCESS_CODE", ""))

    # CORS
    allowed_origins: List[str] = field(
        default_factory=lambda: _split_csv(os.getenv("ALLOWED_ORIGINS", "*"))
    )

    # Storage (SQLite local default, optional DATABASE_URL for Postgres)
    database_url: str = field(default_factory=lambda: os.getenv("DATABASE_URL", ""))
    sqlite_path: Path = field(
        default_factory=lambda: Path(os.getenv("SQLITE_PATH", str(DATA_DIR / "scholarium.db")))
    )
    upload_dir: Path = UPLOAD_DIR
    max_upload_mb: int = field(default_factory=lambda: int(os.getenv("MAX_UPLOAD_MB", "15")))

    # LLM Providers (Free Tier / Local)
    default_provider: str = field(
        default_factory=lambda: os.getenv("DEFAULT_LLM_PROVIDER", "auto")
    )  # auto | groq | gemini | ollama
    groq_api_key: str = field(default_factory=lambda: os.getenv("GROQ_API_KEY", ""))
    groq_model: str = field(
        default_factory=lambda: os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
    )

    gemini_api_key: str = field(default_factory=lambda: os.getenv("GEMINI_API_KEY", ""))
    gemini_model: str = field(default_factory=lambda: os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite"))

    ollama_base_url: str = field(
        default_factory=lambda: os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
    )
    ollama_model: str = field(default_factory=lambda: os.getenv("OLLAMA_MODEL", "llama3.2"))

    # RAG & Search
    rag_chunk_size: int = field(default_factory=lambda: int(os.getenv("RAG_CHUNK_SIZE", "750")))
    rag_chunk_overlap: int = field(default_factory=lambda: int(os.getenv("RAG_CHUNK_OVERLAP", "120")))
    rag_top_k: int = field(default_factory=lambda: int(os.getenv("RAG_TOP_K", "5")))
    enable_web_search: bool = field(
        default_factory=lambda: os.getenv("ENABLE_WEB_SEARCH", "true").lower() == "true"
    )


settings = Settings()
settings.sqlite_path.parent.mkdir(parents=True, exist_ok=True)
settings.upload_dir.mkdir(parents=True, exist_ok=True)
