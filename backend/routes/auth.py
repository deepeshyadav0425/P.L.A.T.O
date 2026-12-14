"""Authentication and signed-token user session helpers."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, EmailStr

from backend.config.settings import settings
from backend.db.database import db_session, utc_now_iso
from backend.db.seed_data import DEMO_USER_ID

router = APIRouter(prefix="/api/auth", tags=["auth"])


class RegisterRequest(BaseModel):
    name: str
    email: EmailStr
    password: str


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class PasscodeRequest(BaseModel):
    code: str = ""


def verify_demo_access(
    x_access_code: Optional[str] = None,
    x_groq_key: Optional[str] = None,
    x_gemini_key: Optional[str] = None,
) -> bool:
    """Enforce DEMO_ACCESS_CODE and return whether server-side API keys may be used.

    Returns True only when no passcode is configured OR the supplied passcode matches.
    Returns False if the user supplied their own key without the passcode (so llm_service
    will never fall back to the host's server-side keys).
    """
    required = settings.demo_access_code.strip()
    if not required:
        return True
    if hmac.compare_digest((x_access_code or "").strip(), required):
        return True
    if (x_groq_key and x_groq_key.strip()) or (x_gemini_key and x_gemini_key.strip()):
        return False
    time.sleep(0.3)
    raise HTTPException(
        status_code=403,
        detail="Access passcode required to use server AI keys. Enter the passcode or add your own API key in Settings.",
    )


def _hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 60_000).hex()
    return f"pbkdf2${salt}${digest}"


def _verify_password(password: str, stored: str) -> bool:
    try:
        _, salt, expected = stored.split("$", 2)
    except ValueError:
        return False
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 60_000).hex()
    return hmac.compare_digest(digest, expected)


def create_token(user_id: str, name: str, email: str) -> str:
    payload = {
        "sub": user_id,
        "name": name,
        "email": email,
        "exp": int(time.time()) + settings.token_ttl_hours * 3600,
    }
    raw = json.dumps(payload, separators=(",", ":")).encode()
    b64 = base64.urlsafe_b64encode(raw).decode().rstrip("=")
    sig = hmac.new(settings.secret_key.encode(), b64.encode(), hashlib.sha256).hexdigest()
    return f"{b64}.{sig}"


def decode_token(token: str) -> Optional[dict]:
    try:
        b64, sig = token.split(".", 1)
        expected_sig = hmac.new(settings.secret_key.encode(), b64.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected_sig):
            return None
        padded = b64 + "=" * (-len(b64) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded.encode()).decode())
        if payload.get("exp", 0) < int(time.time()):
            return None
        return payload
    except Exception:
        return None


def get_current_user(authorization: Optional[str] = Header(default=None)) -> dict:
    """Resolve authenticated user or gracefully fall back to the Demo Scholar workspace."""
    if authorization and authorization.startswith("Bearer "):
        token = authorization[7:].strip()
        payload = decode_token(token)
        if payload:
            return {
                "id": payload["sub"],
                "name": payload["name"],
                "email": payload["email"],
                "is_demo": payload["sub"] == DEMO_USER_ID,
            }
    return {
        "id": DEMO_USER_ID,
        "name": "Demo Scholar",
        "email": "demo@plato.edu",
        "is_demo": True,
    }


@router.post("/register")
def register(body: RegisterRequest) -> dict:
    if len(body.password) < 6:
        raise HTTPException(status_code=400, detail="Password must be at least 6 characters.")
    email = body.email.lower().strip()
    name = body.name.strip() or "Scholar"
    now = utc_now_iso()
    user_id = str(uuid.uuid4())

    with db_session() as conn:
        existing = conn.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
        if existing:
            raise HTTPException(status_code=409, detail="An account with this email already exists.")
        conn.execute(
            """
            INSERT INTO users (id, name, email, password_hash, role, created_at)
            VALUES (?, ?, ?, ?, 'student', ?)
            """,
            (user_id, name, email, _hash_password(body.password), now),
        )

    token = create_token(user_id, name, email)
    return {
        "token": token,
        "user": {"id": user_id, "name": name, "email": email, "is_demo": False},
    }


@router.post("/login")
def login(body: LoginRequest) -> dict:
    email = body.email.lower().strip()
    with db_session() as conn:
        row = conn.execute(
            "SELECT id, name, email, password_hash FROM users WHERE email = ?", (email,)
        ).fetchone()
    if not row or not _verify_password(body.password, row["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid email or password.")

    token = create_token(row["id"], row["name"], row["email"])
    return {
        "token": token,
        "user": {
            "id": row["id"],
            "name": row["name"],
            "email": row["email"],
            "is_demo": row["id"] == DEMO_USER_ID,
        },
    }


@router.get("/me")
def me(user: dict = Depends(get_current_user)) -> dict:
    return {"user": user}


@router.post("/verify-passcode")
def verify_passcode(body: PasscodeRequest) -> dict:
    required = settings.demo_access_code.strip()
    if not required:
        return {"valid": True, "required": False}
    if not hmac.compare_digest(body.code.strip(), required):
        time.sleep(0.35)
        raise HTTPException(status_code=403, detail="Invalid access passcode.")
    return {"valid": True, "required": True}
