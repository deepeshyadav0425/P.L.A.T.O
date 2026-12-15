"""End-to-end integration tests against live Uvicorn + FastAPI server."""

from __future__ import annotations

import os
import socket
import tempfile
import threading
import time
import unittest
from pathlib import Path

import requests
import uvicorn

# Point test suite to an isolated temporary data directory before importing app
_TMP_DIR = tempfile.TemporaryDirectory()
os.environ["SCHOLARIUM_DATA_DIR"] = _TMP_DIR.name
os.environ["SQLITE_PATH"] = str(Path(_TMP_DIR.name) / "test_scholarium.db")
os.environ["GROQ_API_KEY"] = ""
os.environ["GEMINI_API_KEY"] = ""
os.environ["DEMO_ACCESS_CODE"] = ""

from backend.main import app  # noqa: E402
from backend.services.rag_service import retrieve_document_context  # noqa: E402


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


class ScholariumE2ETests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.port = _free_port()
        cls.base_url = f"http://127.0.0.1:{cls.port}"
        config = uvicorn.Config(app, host="127.0.0.1", port=cls.port, log_level="warning")
        cls.server = uvicorn.Server(config)
        cls.thread = threading.Thread(target=cls.server.run, daemon=True)
        cls.thread.start()

        deadline = time.time() + 10.0
        while time.time() < deadline:
            try:
                r = requests.get(f"{cls.base_url}/health", timeout=1)
                if r.status_code == 200:
                    break
            except Exception:
                time.sleep(0.15)
        else:
            raise RuntimeError("Uvicorn test server failed to start in time.")

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.should_exit = True
        cls.thread.join(timeout=5)
        try:
            _TMP_DIR.cleanup()
        except PermissionError:
            pass

    def test_health_and_frontend_assets(self) -> None:
        for path in (
            "/health",
            "/api/status",
            "/",
            "/study.html",
            "/vault.html",
            "/auth.html",
            "/manifest.json",
            "/sw.js",
            "/styles/tokens.css",
            "/styles/animations.css",
            "/scripts/chat-controller.js",
            "/scripts/study-tools.js",
        ):
            resp = requests.get(f"{self.base_url}{path}", timeout=5)
            self.assertEqual(resp.status_code, 200, f"Expected 200 for {path}, got {resp.status_code}")

    def test_demo_seed_data_present(self) -> None:
        docs = requests.get(f"{self.base_url}/api/documents", timeout=5).json()["documents"]
        self.assertGreaterEqual(len(docs), 2)

        convs = requests.get(f"{self.base_url}/api/chat/conversations", timeout=5).json()["conversations"]
        self.assertGreaterEqual(len(convs), 1)

        cards = requests.get(f"{self.base_url}/api/study/flashcards", timeout=5).json()["flashcards"]
        self.assertGreaterEqual(len(cards), 4)

        vault = requests.get(f"{self.base_url}/api/study/vault", timeout=5).json()["items"]
        self.assertGreaterEqual(len(vault), 2)

    def test_auth_register_login_and_me(self) -> None:
        reg = requests.post(
            f"{self.base_url}/api/auth/register",
            json={"name": "Aarav Test", "email": "aarav@college.edu", "password": "password123"},
            timeout=5,
        )
        self.assertEqual(reg.status_code, 200)
        token = reg.json()["token"]

        me = requests.get(
            f"{self.base_url}/api/auth/me",
            headers={"Authorization": f"Bearer {token}"},
            timeout=5,
        )
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.json()["user"]["email"], "aarav@college.edu")
        self.assertFalse(me.json()["user"]["is_demo"])

        login = requests.post(
            f"{self.base_url}/api/auth/login",
            json={"email": "aarav@college.edu", "password": "password123"},
            timeout=5,
        )
        self.assertEqual(login.status_code, 200)

    def test_document_upload_and_rag_retrieval(self) -> None:
        sample = b"Quantum entanglement links the states of two particles regardless of spatial separation."
        up = requests.post(
            f"{self.base_url}/api/documents/upload",
            files={"file": ("quantum_notes.txt", sample, "text/plain")},
            data={"subject": "Physics"},
            timeout=5,
        )
        self.assertEqual(up.status_code, 200)
        doc_id = up.json()["document"]["id"]

        rag = retrieve_document_context("What is quantum entanglement?", "demo-student")
        self.assertTrue(rag["has_hits"])
        self.assertGreater(rag["best_confidence_pct"], 20)

        chunks = requests.get(f"{self.base_url}/api/documents/{doc_id}/chunks", timeout=5)
        self.assertEqual(chunks.status_code, 200)
        self.assertEqual(len(chunks.json()["chunks"]), 1)

        deleted = requests.delete(f"{self.base_url}/api/documents/{doc_id}", timeout=5)
        self.assertEqual(deleted.status_code, 200)

    def test_sm2_flashcards_vault_and_exports(self) -> None:
        cards = requests.get(f"{self.base_url}/api/study/flashcards", timeout=5).json()["flashcards"]
        first_id = cards[0]["id"]
        rev = requests.post(
            f"{self.base_url}/api/study/flashcards/{first_id}/review",
            json={"quality": 4},
            timeout=5,
        )
        self.assertEqual(rev.status_code, 200)
        self.assertEqual(rev.json()["flashcard"]["repetitions"], 1)

        anki = requests.get(f"{self.base_url}/api/study/flashcards/export/anki", timeout=5)
        self.assertEqual(anki.status_code, 200)
        self.assertIn("Front,Back,Tags", anki.text)

        md = requests.get(f"{self.base_url}/api/chat/conversations/demo-conv-welcome/export", timeout=5)
        self.assertEqual(md.status_code, 200)
        self.assertIn("Deadlocks", md.text)

        sess = requests.post(
            f"{self.base_url}/api/study/sessions",
            json={"subject": "DBMS", "minutes": 25},
            timeout=5,
        )
        self.assertEqual(sess.status_code, 200)

    def test_strict_pdf_guard_and_missing_key_error_handling(self) -> None:
        resp = requests.post(
            f"{self.base_url}/api/chat/stream",
            json={
                "message": "xyznonexistentterm12345",
                "strict_pdf_only": True,
                "mode": "direct",
            },
            timeout=5,
        )
        self.assertEqual(resp.status_code, 200)
        self.assertIn("Strict PDF-Only Mode is active", resp.text)

        err_resp = requests.post(
            f"{self.base_url}/api/chat/stream",
            json={
                "message": "What is binary search?",
                "strict_pdf_only": False,
                "mode": "direct",
                "provider": "groq",
            },
            timeout=5,
        )
        self.assertEqual(err_resp.status_code, 200)
        self.assertIn("event: error", err_resp.text)

    def test_demo_access_passcode_gate(self) -> None:
        from backend.config.settings import settings

        original = settings.demo_access_code
        object.__setattr__(settings, "demo_access_code", "TEST_CODE_123")
        try:
            # Missing passcode -> 403
            denied = requests.post(
                f"{self.base_url}/api/chat/stream",
                json={"message": "hello", "strict_pdf_only": True},
                timeout=5,
            )
            self.assertEqual(denied.status_code, 403)

            # Wrong passcode -> 403 on verify endpoint
            bad_verify = requests.post(
                f"{self.base_url}/api/auth/verify-passcode",
                json={"code": "WRONG"},
                timeout=5,
            )
            self.assertEqual(bad_verify.status_code, 403)

            # Valid passcode -> 200
            good_verify = requests.post(
                f"{self.base_url}/api/auth/verify-passcode",
                json={"code": "TEST_CODE_123"},
                timeout=5,
            )
            self.assertEqual(good_verify.status_code, 200)
            self.assertTrue(good_verify.json()["valid"])

            allowed = requests.post(
                f"{self.base_url}/api/chat/stream",
                headers={"X-Access-Code": "TEST_CODE_123"},
                json={"message": "xyznonexistentterm12345", "strict_pdf_only": True},
                timeout=5,
            )
            self.assertEqual(allowed.status_code, 200)

            # Missing passcode on transcribe -> 403
            denied_audio = requests.post(
                f"{self.base_url}/api/chat/transcribe",
                files={"file": ("voice.webm", b"dummy-audio", "audio/webm")},
                timeout=5,
            )
            self.assertEqual(denied_audio.status_code, 403)

            # Empty audio with valid passcode -> 400
            empty_audio = requests.post(
                f"{self.base_url}/api/chat/transcribe",
                headers={"X-Access-Code": "TEST_CODE_123", "X-Groq-Key": "gsk_test"},
                files={"file": ("voice.webm", b"", "audio/webm")},
                timeout=5,
            )
            self.assertEqual(empty_audio.status_code, 400)
            own_key = requests.post(
                f"{self.base_url}/api/chat/stream",
                headers={"X-Groq-Key": "gsk_user_own_key"},
                json={"message": "xyznonexistentterm12345", "strict_pdf_only": True},
                timeout=5,
            )
            self.assertEqual(own_key.status_code, 200)

            orig_gemini = settings.gemini_api_key
            object.__setattr__(settings, "gemini_api_key", "server_secret_gemini_key_should_not_be_used")
            try:
                from backend.services.llm_service import LLMConfigurationError, stream_llm_response
                import asyncio

                async def _check_isolated() -> None:
                    await stream_llm_response(
                        messages=[{"role": "user", "content": "hi"}],
                        preferred_provider="gemini",
                        override_groq_key="gsk_fake",
                        override_gemini_key=None,
                        allow_server_keys=False,
                    )

                with self.assertRaises(LLMConfigurationError) as ctx:
                    asyncio.run(_check_isolated())
                self.assertNotIn("server_secret_gemini_key_should_not_be_used", str(ctx.exception))
            finally:
                object.__setattr__(settings, "gemini_api_key", orig_gemini)
        finally:
            object.__setattr__(settings, "demo_access_code", original)

    def test_web_search_relevance_filter_and_live_prompt_grounding(self) -> None:
        from backend.services.prompt_router import build_system_prompt
        from backend.services.web_search_service import _is_news_query, _is_relevant_result

        query = "The latest news about Narendra Modi visit to Canada"
        self.assertTrue(_is_news_query(query))
        self.assertFalse(
            _is_relevant_result(
                query,
                "Top games tagged Porn - itch.io",
                "Explore indie games on itch.io",
                "https://itch.io/games",
            )
        )
        self.assertTrue(
            _is_relevant_result(
                query,
                "PM Modi arrives in Canada for official talks",
                "Prime Minister Narendra Modi met Canadian leaders in Ottawa.",
                "https://example.com/news",
            )
        )

        prompt = build_system_prompt(
            mode="deep",
            citations=[
                {
                    "index": 1,
                    "type": "news",
                    "title": "PM Modi visits Canada",
                    "url": "https://example.com/news",
                    "snippet": "[Tue, 15 Dec 2026] Official visit updates.",
                }
            ],
        )
        self.assertIn("Current Date (UTC):", prompt)
        self.assertIn("Do NOT say 'I do not have access to real-time information'", prompt)

        empty_tts = requests.post(
            f"{self.base_url}/api/chat/tts",
            json={"text": "   "},
            timeout=5,
        )
        self.assertEqual(empty_tts.status_code, 400)


if __name__ == "__main__":
    unittest.main(verbosity=2)
