# P.L.A.T.O — Personal Learning & Academic Tutor Online

<p align="center">
  <img src="logos/logo-1-column-book.jpg" alt="P.L.A.T.O Logo" width="96" />
</p>

A full-stack, zero-cost (`$0`) AI academic assistant for students across all subjects. Built with a Warm Paper / Late-Night Library editorial UI, a 3-tier knowledge engine (LLM reasoning, local PDF RAG, and free live web/arXiv search), an in-browser Python/HTML sandbox, and SM-2 spaced repetition study tools.

---

## Architecture

```mermaid
flowchart LR
  U[Browser UI\nHTML / CSS / ES Modules] -->|REST & SSE Stream| API[FastAPI Backend]
  U -->|Pyodide WASM / Tesseract OCR / Web Speech| Client[Client Sandbox]
  API --> Router[Mode & Prompt Router]
  API --> RAG[PDF/Notes RAG\nTF-IDF Cosine Similarity]
  API --> Web[Live Search\nDuckDuckGo + Wikipedia + arXiv]
  RAG --> DB[(SQLite)]
  Router --> LLM{Free LLM Providers}
  LLM --> Groq[Groq Free Tier]
  LLM --> Gemini[Gemini Free Tier]
  LLM --> Ollama[Ollama Offline]
```

---

## Key Features

- **Adaptive Answer Modes:** *Direct*, *Deep Dive*, *Exam-Ready (10-Mark)*, *Step-by-Step Tutor*, and *Code & Examples*.
- **Hybrid Knowledge & Citations:** Upload PDFs, TXT, MD, or CSV notes for page-cited RAG answers with cosine-similarity confidence `%` and a **Strict PDF-Only** toggle, plus free live DuckDuckGo, Wikipedia, and arXiv search.
- **Academic Rendering & Client Tools:** KaTeX math, colorful syntax highlighting (`highlight.js`), Mermaid diagrams, in-browser Python (**Pyodide**) & HTML preview sandbox, client-side image OCR (**Tesseract.js**), and browser voice input/read-aloud.
- **Active Recall & Revision:** SM-2 spaced repetition flashcards, AI MCQ quiz generator, Knowledge Vault, Pomodoro focus tracker (`Chart.js`), Anki `.csv` / Markdown `.md` / PDF print exports, and PWA support.
- **Optional Quota Lock:** Protect server-side API keys on public deployments using `DEMO_ACCESS_CODE`, while allowing visitors to enter their own free Groq/Gemini key in Settings.

---

## Project Structure

```text
P.L.A.T.O/
├── backend/
│   ├── config/          # Settings & env loader
│   ├── db/              # SQLite schema, vector store, demo seed data
│   ├── routes/          # Auth, chat SSE, documents, study tools
│   ├── services/        # LLM fallback, prompt router, PDF parser, RAG, search
│   └── main.py          # FastAPI entry point & static serving
├── frontend/
│   ├── pages/           # index.html, study.html, vault.html, auth.html
│   ├── styles/          # tokens, layout, components, animations, print CSS
│   ├── scripts/         # Modular ES6 controllers, renderer, sandbox, OCR
│   └── pwa/             # manifest.json, sw.js, icon.svg
├── logos/               # Project logo assets
├── tests/               # End-to-end API, RAG & security tests
├── Dockerfile
├── requirements.txt
└── .env.example
```

---

## Local Setup

1. **Install dependencies**
   ```bash
   python -m venv .venv
   # Windows PowerShell:
   .venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```
2. **Configure environment**
   Copy `.env.example` to `.env` and add at least one free AI provider:
   - `GROQ_API_KEY` from [console.groq.com](https://console.groq.com)
   - `GEMINI_API_KEY` from [aistudio.google.com](https://aistudio.google.com)
   - Or run `ollama run llama3.2` locally for offline use.
   *(Optional: set `DEMO_ACCESS_CODE` to lock server keys behind a passcode.)*
3. **Run the server**
   ```bash
   uvicorn backend.main:app --host 127.0.0.1 --port 8000
   ```
   Open `http://127.0.0.1:8000`.

---

## Free Cloud Deployment

Deploy using the included `Dockerfile` on **Hugging Face Spaces (Docker Blank)** or **Render (Free Docker Web Service)**:
1. Connect or upload the repository files (never upload `.env`).
2. Add `GROQ_API_KEY`, `GEMINI_API_KEY`, `SECRET_KEY`, and (optionally) `DEMO_ACCESS_CODE` in the platform's **Secrets / Environment Variables** settings.
3. Access the generated public URL—both frontend and backend run from a single container.
