"""Scholarium FastAPI entry point: routes, CORS, health telemetry, and static frontend mounting."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.config.settings import BASE_DIR, settings
from backend.db.database import init_db
from backend.db.seed_data import seed_demo_data
from backend.routes import auth, chat, documents, study

FRONTEND_DIR = BASE_DIR / "frontend"


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    seed_demo_data()
    yield


app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    description="Tactile Editorial AI Student Assistant with Hybrid RAG, Free Live Search & Study Tools",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins or ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def add_no_cache_for_frontend(request, call_next):
    response = await call_next(request)
    path = request.url.path
    if path in ("/", "/sw.js") or path.endswith(".html") or path.startswith(("/scripts/", "/styles/")):
        response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    return response

app.include_router(auth.router)
app.include_router(chat.router)
app.include_router(documents.router)
app.include_router(study.router)


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "app": settings.app_name, "environment": settings.environment}


@app.get("/api/status")
def system_status() -> dict:
    return {
        "app": settings.app_name,
        "providers": {
            "groq_configured": bool(settings.groq_api_key),
            "gemini_configured": bool(settings.gemini_api_key),
            "ollama_url": settings.ollama_base_url,
            "default_provider": settings.default_provider,
        },
        "web_search_enabled": settings.enable_web_search,
        "passcode_required": bool(settings.demo_access_code.strip()),
    }


# Serve modular frontend HTML pages cleanly at root and clean paths
@app.get("/")
def serve_home():
    return FileResponse(FRONTEND_DIR / "pages" / "index.html")


@app.get("/study")
@app.get("/study.html")
def serve_study():
    return FileResponse(FRONTEND_DIR / "pages" / "study.html")


@app.get("/vault")
@app.get("/vault.html")
def serve_vault():
    return FileResponse(FRONTEND_DIR / "pages" / "vault.html")


@app.get("/auth")
@app.get("/auth.html")
def serve_auth():
    return FileResponse(FRONTEND_DIR / "pages" / "auth.html")


@app.get("/manifest.json")
def serve_manifest():
    return FileResponse(FRONTEND_DIR / "pwa" / "manifest.json", media_type="application/manifest+json")


@app.get("/sw.js")
def serve_sw():
    return FileResponse(FRONTEND_DIR / "pwa" / "sw.js", media_type="application/javascript")


if FRONTEND_DIR.exists():
    app.mount("/styles", StaticFiles(directory=str(FRONTEND_DIR / "styles")), name="styles")
    app.mount("/scripts", StaticFiles(directory=str(FRONTEND_DIR / "scripts")), name="scripts")
    app.mount("/pwa", StaticFiles(directory=str(FRONTEND_DIR / "pwa")), name="pwa")

LOGOS_DIR = BASE_DIR / "logos"
if LOGOS_DIR.exists():
    app.mount("/logos", StaticFiles(directory=str(LOGOS_DIR)), name="logos")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("backend.main:app", host="0.0.0.0", port=settings.port, reload=settings.environment == "development")
