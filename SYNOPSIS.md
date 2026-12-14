# PROJECT SYNOPSIS

## 1. Title of the Project
**P.L.A.T.O (Personal Learning & Academic Tutor Online): A Citation-Grounded, Multi-Modal AI Academic Assistant and Active Recall Study Platform**

---

## 2. Abstract
Students across universities increasingly rely on conversational AI tools for exam preparation, coding assistance, and concept revision. However, conventional chatbots suffer from three major limitations in academic contexts: (1) **hallucinations** due to lack of syllabus/source grounding, (2) **rigid response formatting** that ignores specific university exam or pedagogical structures, and (3) **passive learning workflows** disconnected from flashcards, spaced repetition, and hands-on code verification.

**P.L.A.T.O** (*Personal Learning & Academic Tutor Online*) addresses these gaps through a full-stack, zero-cost ($0) web platform engineered with a **3-Tier Hybrid Knowledge Engine**: frontier LLM reasoning (supporting Groq, Google Gemini, and offline Ollama), real-time open web & academic search (DuckDuckGo, Wikipedia, and arXiv APIs), and a local Retrieval-Augmented Generation (RAG) pipeline over student-uploaded PDFs and notes using TF-IDF cosine similarity scoring. The platform features an intent-adaptive **Prompt Router** (*Direct, Deep Dive, Exam-Ready, Socratic Tutor, Code*), in-browser WebAssembly Python execution (**Pyodide**), client-side OCR (**Tesseract.js**), browser Voice I/O, and an **SM-2 Spaced Repetition** flashcard engine—all packaged inside a custom editorial interface and deployable live at zero cost.

---

## 3. Problem Statement
1. **Unverified Academic Answers**: Standard chatbots frequently fabricate citations or answer outside a student's prescribed syllabus.
2. **One-Size-Fits-All Outputs**: Generic responses rarely match university answer formats (e.g., structured 10-mark answers, step-by-step Socratic hints, or concise revision bullets).
3. **Fragmented Study Ecosystem**: Students switch between separate apps for PDF reading, web/paper search, Python code testing, note bookmarking, and Anki flashcards.
4. **Cost Barriers**: Many AI capstone projects depend on paid APIs or proprietary cloud vector databases, making live demonstrations unsustainable for students.

---

## 4. Objectives
- Build an **instruction-adherent, multi-disciplinary AI chatbot** capable of answering questions across STEM, humanities, coding, and general knowledge strictly in the format requested by the student.
- Implement a **local RAG pipeline** with page-level citations, cosine-similarity confidence telemetry, and a **Strict PDF-Only Mode** to minimize hallucinations.
- Integrate **free real-time web and scholarly search** (DuckDuckGo, Wikipedia, arXiv) without paid search APIs.
- Provide **interactive academic tools**—KaTeX math, Mermaid diagrams, in-browser Python/HTML execution, client-side OCR for handwritten/printed notes, voice interaction, and SM-2 spaced repetition flashcards.
- Ensure **zero-cost ($0) local and live cloud deployment** with clean modular separation across HTML, CSS, ES-Module JavaScript, and Python FastAPI services.

---

## 5. Existing System vs. Proposed System

| Parameter | Existing Generic AI Chatbots | Proposed System (P.L.A.T.O) |
|---|---|---|
| **Source Grounding** | Primarily parametric memory; prone to hallucination | Hybrid RAG (PDF/Notes) + Live Web/Wikipedia/arXiv + Strict PDF-Only Mode |
| **Hallucination Transparency** | No confidence metric shown | Displays source type, matched page chunk, and cosine similarity % |
| **Pedagogical Adaptation** | Uniform conversational tone | 5 dedicated modes (*Direct, Deep, Exam-Ready, Tutor, Code*) + custom format adherence |
| **Code Verification** | Static text blocks only | Live in-browser Python (Pyodide WASM) & sandboxed HTML/CSS/JS preview |
| **Retention & Revision** | Chat ends after reading | 1-click Knowledge Vault, SM-2 Flashcards, MCQ Quizzes, Anki CSV & PDF print export |
| **Operational Cost** | Paid subscriptions / cloud vector DB fees | $0 architecture (Free API tiers + local SQLite/TF-IDF + Ollama offline fallback) |

---

## 6. System Architecture

```mermaid
flowchart TD
  Client[Modular Frontend\nHTML5 + CSS3 + ES Modules + PWA] -->|REST & SSE Stream| Gateway[FastAPI Application Server]
  Client --> ClientEngines[Client-Side Free Engines\nPyodide WASM | Tesseract OCR | Web Speech API]

  Gateway --> Auth[Auth & PBKDF2 / HMAC Module]
  Gateway --> Router[Intent & Mode Prompt Router]
  Gateway --> RAG[RAG Engine\npypdf + Semantic Chunker + TF-IDF Cosine Store]
  Gateway --> Search[Free Search Aggregator\nDuckDuckGo + Wikipedia + arXiv]
  Gateway --> Study[Study Engine\nSM-2 Scheduler + Quiz Generator + Vault]

  RAG --> SQLite[(SQLite Persistent Storage)]
  Study --> SQLite
  Router --> Providers{Provider Adapter & Fallback}
  Providers --> Groq[Groq Free Tier]
  Providers --> Gemini[Gemini Free Tier]
  Providers --> Ollama[Ollama Local Offline]
```

---

## 7. Technology Stack ($0 Free Stack)
- **Frontend**: Modular HTML5, CSS3 (custom Warm Paper / Late-Night Library design system), ES6+ JavaScript Modules, GSAP Core, `@formkit/auto-animate`, Lucide Icons, Marked, DOMPurify, KaTeX, Highlight.js, Mermaid.js, Chart.js, Pyodide (WebAssembly), Tesseract.js, Web Speech API, PWA Service Worker.
- **Backend**: Python 3.12, FastAPI, Uvicorn (ASGI), Server-Sent Events (SSE) for real-time token streaming, Pydantic.
- **AI & Search Layer**: Groq Free Tier (`openai/gpt-oss-120b`), Google Gemini Free Tier (`gemini-3.5-flash-lite`), Ollama (`llama3.2`) local fallback, `duckduckgo-search`, Wikipedia API, arXiv Atom API.
- **Data & Retrieval**: SQLite (WAL mode), `pypdf` document extractor, `scikit-learn` TF-IDF + n-gram Cosine Similarity vector retrieval.
- **Deployment**: Docker containerization compatible with Hugging Face Spaces (Free Tier), Render Free Tier, and Vercel/Netlify.

---

## 8. Key Modules & Algorithms
1. **Prompt Router & Mode Engine (`prompt_router.py`)**: Dynamically composes hardened system prompts enforcing length/format instructions, inline citation rules `[1]`, and untrusted-context isolation to mitigate prompt injection from external documents.
2. **RAG & Vector Retrieval (`pdf_parser.py`, `vector_store.py`, `rag_service.py`)**: Extracts per-page text, performs sentence-boundary overlapping chunking, and computes TF-IDF unigram/bigram + lexical-overlap cosine similarity scores (`0–99%`).
3. **SM-2 Spaced Repetition Engine (`routes/study.py`)**: Implements the SuperMemo SM-2 algorithm updating repetition count, easiness factor ($EF \ge 1.3$), and next review interval ($I_n$) based on student recall ratings (*Again, Hard, Good, Easy*).
4. **Client-Side Execution & OCR (`code-sandbox.js`, `voice-and-ocr.js`)**: Offloads Python execution (Pyodide) and image OCR (Tesseract.js) to the student's browser, preserving backend memory on free cloud tiers.

---

## 9. Hardware & Software Requirements
- **Minimum Hardware (Local / Demo)**: Dual-core CPU, 4 GB RAM (8 GB recommended if running Ollama locally), 500 MB free disk space.
- **Software**: Python 3.10+, modern web browser (Chrome/Edge/Firefox), optional Docker for containerized cloud deployment.

---

## 10. Feasibility, Advantages & Applications
- **Economic Feasibility**: Zero licensing or cloud API costs; operates entirely on free tiers and open-source tools.
- **Technical Feasibility**: Lightweight modular REST + SSE architecture avoids heavy GPU requirements on the host server.
- **Applications**: University exam preparation, laboratory coding practice, research paper summarization, self-paced active recall revision, and offline campus study environments.

---

## 11. Future Scope
- Support for collaborative peer study rooms with shared Knowledge Vaults.
- Integration of `pgvector` and multi-user OAuth2 institutional SSO.
- Automated syllabus-to-semester-calendar planner and past-paper question trend analyzer.

---

## 12. Conclusion
**P.L.A.T.O** demonstrates how combining hybrid retrieval, adaptive prompt engineering, client-side WebAssembly execution, and spaced-repetition algorithms produces a trustworthy, engaging, and zero-cost academic companion—bridging the gap between generic AI chatbots and practical university learning.
