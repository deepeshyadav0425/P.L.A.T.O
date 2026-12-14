# P.L.A.T.O — Personal Learning & Academic Tutor Online

A full-stack, **100% free ($0 cost)** AI academic assistant built as a **College Final Year Capstone Project**. It pairs a bespoke **"Warm Paper / Late-Night Library"** editorial interface with a **3-Tier Hybrid Knowledge Engine** (LLM Reasoning + Free Live Web/Wikipedia/arXiv Search + Local Document RAG).

---

## System Architecture

```mermaid
flowchart LR
  U[Student Browser\nHTML/CSS/ES Modules] -->|SSE Stream / REST| API[FastAPI Backend]
  U -->|Pyodide WASM / Tesseract OCR / Web Speech| ClientTools[Zero-Cost Client Sandbox]
  API --> Router[Prompt & Mode Router]
  API --> RAG[RAG Service\nTF-IDF Cosine Similarity]
  API --> Web[Free Search\nDuckDuckGo + Wikipedia + arXiv]
  RAG --> DB[(SQLite + Vector Chunks)]
  Router --> LLM{Free LLM Fallback}
  LLM --> Groq[Groq Free Tier]
  LLM --> Gemini[Gemini Free Tier]
  LLM --> Ollama[Ollama Offline]
```

---

## Key Capabilities

- **Answer Strictly As Asked**: Switch instantly between *Direct*, *Deep Dive*, *Exam-Ready (10-Mark)*, *Step-by-Step Tutor*, and *Code & Examples* modes—or instruct the format directly in natural language.
- **Hybrid 3-Tier Knowledge Grounding**:
  - **Student PDF/Notes RAG** with page citations and **cosine-similarity groundedness %** + **Strict PDF-Only Mode**.
  - **Free Live Search** via DuckDuckGo, Wikipedia API, and arXiv research paper API.
  - **Free LLM Providers**: Groq Free Tier, Google Gemini Free Tier, and 100% offline **Ollama** fallback.
- **Academic Rendering & Client Tools**: KaTeX math, Highlight.js code blocks, Mermaid diagrams, **Pyodide (in-browser Python runner)**, sandboxed HTML preview, **Tesseract.js OCR**, and **Web Speech API** voice ask/read-aloud.
- **Active Recall & Vault**: **SM-2 Spaced Repetition Flashcards**, AI MCQ Quiz Generator, Knowledge Vault, Pomodoro Focus Timer + Chart.js analytics, Anki `.csv` / Markdown `.md` / PDF `print.css` exports, and PWA support.

---

## Modular Project Structure

```text
AI chatbot/
├── backend/
│   ├── config/settings.py
│   ├── db/
│   │   ├── database.py
│   │   ├── schema.sql
│   │   ├── vector_store.py
│   │   └── seed_data.py
│   ├── routes/
│   │   ├── auth.py
│   │   ├── chat.py
│   │   ├── documents.py
│   │   └── study.py
│   ├── services/
│   │   ├── llm_service.py
│   │   ├── pdf_parser.py
│   │   ├── prompt_router.py
│   │   ├── rag_service.py
│   │   └── web_search_service.py
│   └── main.py
├── frontend/
│   ├── pages/ (index.html, study.html, vault.html, auth.html)
│   ├── styles/ (tokens.css, layout.css, components.css, animations.css, print.css)
│   ├── scripts/ (config.js, api-client.js, theme.js, animations.js, markdown-renderer.js, voice-and-ocr.js, code-sandbox.js, chat-controller.js, study-tools.js, vault-controller.js, auth-controller.js)
│   └── pwa/ (manifest.json, sw.js, icon.svg)
├── Dockerfile
├── requirements.txt
├── .env.example
├── README.md
└── SYNOPSIS.md
```

---

## Local Setup ($0)

1. **Install Python dependencies**:
   ```bash
   python -m venv .venv
   # Windows PowerShell:
   .venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```
2. **Configure a Free AI Provider**:
   Copy `.env.example` to `.env` and add **at least one** free key (no credit card required):
   - **Groq Free Tier**: `GROQ_API_KEY=...` from [console.groq.com](https://console.groq.com)
   - **Google Gemini Free Tier**: `GEMINI_API_KEY=...` from [aistudio.google.com](https://aistudio.google.com)
   - **Offline Local (Ollama)**: Run `ollama run llama3.2` locally.
   *(You can also paste your key directly in the app's Settings icon at runtime!)*
3. **Start the server**:
   ```bash
   uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload
   ```
4. Open `http://localhost:8000` in your browser.

---

## Free Live Deployment Guide (For Examiner Demo)

### Option A: Single-URL Deployment on Hugging Face Spaces ($0, 16GB RAM)
1. Create a free account on [huggingface.co](https://huggingface.co) and click **New Space** → choose **Docker (Blank)**.
2. Upload this repository (including `Dockerfile`, `requirements.txt`, `backend/`, and `frontend/`).
3. In Space **Settings → Variables and secrets**, add `GROQ_API_KEY` or `GEMINI_API_KEY` and `SECRET_KEY`.
4. Your live public URL (`https://huggingface.co/spaces/<user>/<space>`) serves both the UI and API with pre-seeded Demo Notes ready for examiners.

### Option B: Render Free Tier (Backend) + Vercel/Netlify (Frontend)
1. Deploy the root directory as a **Docker Web Service** on Render (it automatically binds `$PORT`).
2. Optionally deploy `frontend/` to Vercel/Netlify and set your Render URL inside the app's **Settings → Backend API URL**.
