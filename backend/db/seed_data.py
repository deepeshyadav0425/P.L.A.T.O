"""Pre-seeded Demo Study Pack so fresh local or cloud cold-starts work immediately."""

from __future__ import annotations

import hashlib
import json
import uuid

from backend.db.database import db_session, utc_now_iso
from backend.db.vector_store import index_document_chunks

DEMO_USER_ID = "demo-student"

SAMPLE_NOTES = [
    {
        "id": "demo-doc-os",
        "filename": "Operating_Systems_Deadlocks_Scheduling.txt",
        "subject": "Operating Systems",
        "pages": [
            (
                1,
                "Operating Systems — CPU Scheduling Algorithms: "
                "FCFS (First-Come, First-Served) is non-preemptive and suffers from the Convoy Effect. "
                "SJF (Shortest Job First) gives minimum average waiting time for a given set of processes, "
                "while SRTF is its preemptive variant. Round Robin (RR) uses a fixed time quantum q; "
                "if q is very large RR behaves like FCFS, and if q is very small context-switch overhead dominates. "
                "Multilevel Feedback Queue (MLFQ) dynamically moves processes between priority queues based on CPU burst behavior.",
            ),
            (
                2,
                "Deadlocks and Coffman Conditions: A deadlock occurs when processes wait indefinitely for resources held by one another. "
                "Four necessary conditions (Coffman conditions) must hold simultaneously: "
                "1) Mutual Exclusion (non-shareable resource), "
                "2) Hold and Wait (holding at least one resource while waiting for more), "
                "3) No Preemption (resources cannot be forcibly taken), and "
                "4) Circular Wait (closed chain of waiting processes). "
                "Banker's Algorithm by Edsger Dijkstra performs deadlock avoidance by checking whether granting a request leaves the system in a Safe State.",
            ),
        ],
    },
    {
        "id": "demo-doc-dbms",
        "filename": "DBMS_Normalization_ACID_Transactions.txt",
        "subject": "DBMS",
        "pages": [
            (
                1,
                "DBMS ACID Properties: A transaction is a logical unit of database work preserving consistency. "
                "Atomicity guarantees all-or-nothing execution (managed by Recovery Manager via Write-Ahead Logging). "
                "Consistency ensures database invariants hold before and after the transaction. "
                "Isolation ensures concurrent transactions do not interfere (implemented via Two-Phase Locking 2PL or MVCC). "
                "Durability guarantees committed changes survive system crashes.",
            ),
            (
                2,
                "Normalization Forms: 1NF eliminates repeating groups and ensures atomic attribute values. "
                "2NF removes partial functional dependencies on composite candidate keys. "
                "3NF removes transitive dependencies (A -> B -> C where B is non-prime). "
                "BCNF (Boyce-Codd Normal Form) requires that for every non-trivial functional dependency X -> Y, "
                "X must be a superkey. BCNF is strictly stronger than 3NF and eliminates all FD-based redundancy.",
            ),
        ],
    },
]

SAMPLE_FLASHCARDS = [
    (
        "Operating Systems",
        "What are the 4 Coffman conditions required for a Deadlock?",
        "1. Mutual Exclusion\n2. Hold and Wait\n3. No Preemption\n4. Circular Wait",
    ),
    (
        "Operating Systems",
        "Why does SJF achieve optimal average waiting time?",
        "Because executing shorter CPU bursts first reduces the cumulative waiting delay for all queued processes (provable via exchange argument).",
    ),
    (
        "DBMS",
        "How does BCNF differ from 3NF?",
        "3NF allows X -> Y if Y is a prime attribute, whereas BCNF strictly requires X to be a superkey for every non-trivial dependency X -> Y.",
    ),
    (
        "DBMS",
        "What guarantees Atomicity and Durability in relational databases?",
        "Write-Ahead Logging (WAL) with Undo/Redo logs managed by the Recovery Manager.",
    ),
]

SAMPLE_VAULT = [
    (
        "Operating Systems",
        "Deadlock Prevention vs Avoidance (Quick Exam Summary)",
        "### Deadlock Prevention vs Avoidance\n\n"
        "- **Prevention**: Breaks at least one of the 4 Coffman conditions structurally (e.g., imposing a global lock order to break Circular Wait).\n"
        "- **Avoidance**: Uses a priori resource-claim knowledge (e.g., **Banker's Algorithm**, complexity $O(m \\cdot n^2)$) to ensure every allocation keeps a **Safe State**.",
    ),
    (
        "DBMS",
        "ACID Properties Cheat Sheet",
        "| Property | Meaning | Primary Mechanism |\n"
        "|---|---|---|\n"
        "| **Atomicity** | All or nothing | Undo Log / WAL |\n"
        "| **Consistency** | Valid state transitions | Constraints + App logic |\n"
        "| **Isolation** | Concurrent safety | 2PL / MVCC |\n"
        "| **Durability** | Survives crash | Redo Log / Checkpoints |",
    ),
]


def _hash_demo_password(raw: str) -> str:
    salt = "scholarium_demo_salt"
    digest = hashlib.pbkdf2_hmac("sha256", raw.encode(), salt.encode(), 60_000).hex()
    return f"pbkdf2${salt}${digest}"


def seed_demo_data() -> None:
    """Populate initial demo account, notes, flashcards, vault items, and sample conversation."""
    now = utc_now_iso()
    with db_session() as conn:
        existing_user = conn.execute("SELECT id FROM users WHERE id = ?", (DEMO_USER_ID,)).fetchone()
        if not existing_user:
            conn.execute(
                """
                INSERT INTO users (id, name, email, password_hash, role, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    DEMO_USER_ID,
                    "Demo Scholar",
                    "demo@plato.edu",
                    _hash_demo_password("scholar123"),
                    "student",
                    now,
                ),
            )

        existing_docs = conn.execute("SELECT COUNT(*) AS cnt FROM documents WHERE is_demo = 1").fetchone()
        if existing_docs["cnt"] == 0:
            for doc in SAMPLE_NOTES:
                chunks = []
                for page_num, text in doc["pages"]:
                    chunks.append(
                        {
                            "id": f"{doc['id']}-p{page_num}",
                            "page_number": page_num,
                            "content": text,
                        }
                    )
                conn.execute(
                    """
                    INSERT INTO documents (id, user_id, filename, subject, file_type, page_count, chunk_count, is_demo, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?)
                    """,
                    (
                        doc["id"],
                        DEMO_USER_ID,
                        doc["filename"],
                        doc["subject"],
                        "txt",
                        len(doc["pages"]),
                        len(chunks),
                        now,
                    ),
                )
                index_document_chunks(doc["id"], chunks, conn=conn)

        existing_cards = conn.execute(
            "SELECT COUNT(*) AS cnt FROM flashcards WHERE user_id = ?", (DEMO_USER_ID,)
        ).fetchone()
        if existing_cards["cnt"] == 0:
            for subject, front, back in SAMPLE_FLASHCARDS:
                conn.execute(
                    """
                    INSERT INTO flashcards (id, user_id, subject, front, back, repetitions, interval_days, ease_factor, due_at, created_at)
                    VALUES (?, ?, ?, ?, ?, 0, 1, 2.5, ?, ?)
                    """,
                    (str(uuid.uuid4()), DEMO_USER_ID, subject, front, back, now, now),
                )

        existing_vault = conn.execute(
            "SELECT COUNT(*) AS cnt FROM vault_items WHERE user_id = ?", (DEMO_USER_ID,)
        ).fetchone()
        if existing_vault["cnt"] == 0:
            for subject, title, content in SAMPLE_VAULT:
                conn.execute(
                    """
                    INSERT INTO vault_items (id, user_id, subject, title, content, citations_json, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (str(uuid.uuid4()), DEMO_USER_ID, subject, title, content, "[]", now),
                )

        existing_conv = conn.execute(
            "SELECT COUNT(*) AS cnt FROM conversations WHERE user_id = ?", (DEMO_USER_ID,)
        ).fetchone()
        if existing_conv["cnt"] == 0:
            conv_id = "demo-conv-welcome"
            conn.execute(
                """
                INSERT INTO conversations (id, user_id, title, subject, mode, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (conv_id, DEMO_USER_ID, "Welcome: Deadlocks & Banker's Algorithm", "Operating Systems", "exam", now, now),
            )
            conn.execute(
                """
                INSERT INTO messages (id, conversation_id, role, content, mode, citations_json, telemetry_json, created_at)
                VALUES (?, ?, 'user', ?, 'exam', '[]', '{}', ?)
                """,
                (
                    str(uuid.uuid4()),
                    conv_id,
                    "Explain the 4 Coffman conditions for Deadlock in an exam-ready 10-mark format.",
                    now,
                ),
            )
            sample_citations = [
                {
                    "index": 1,
                    "type": "document",
                    "title": "Operating_Systems_Deadlocks_Scheduling.txt (p. 2)",
                    "snippet": "Four necessary conditions (Coffman conditions) must hold simultaneously: 1) Mutual Exclusion, 2) Hold and Wait, 3) No Preemption, 4) Circular Wait.",
                    "confidence_pct": 94,
                    "url": None,
                }
            ]
            sample_telemetry = {
                "source": "Uploaded Docs (RAG)",
                "provider": "Demo Seed Pack",
                "confidence_pct": 94,
                "latency_ms": 140,
                "tokens_est": 215,
            }
            conn.execute(
                """
                INSERT INTO messages (id, conversation_id, role, content, mode, citations_json, telemetry_json, created_at)
                VALUES (?, ?, 'assistant', ?, 'exam', ?, ?, ?)
                """,
                (
                    str(uuid.uuid4()),
                    conv_id,
                    "### Deadlock & The Four Coffman Conditions\n\n"
                    "A **deadlock** occurs when a set of processes are permanently blocked because each process holds a resource and waits for another resource acquired by another process in the set [1].\n\n"
                    "#### 1. Four Necessary Conditions (Coffman, 1971)\n"
                    "1. **Mutual Exclusion**: At least one resource must be held in a non-shareable mode.\n"
                    "2. **Hold and Wait**: A process holds at least one resource while waiting to acquire additional resources held by other processes.\n"
                    "3. **No Preemption**: Resources cannot be forcibly reclaimed; they are released only voluntarily.\n"
                    "4. **Circular Wait**: A closed chain $\\{P_0, P_1, \\dots, P_n\\}$ exists where each $P_i$ waits for a resource held by $P_{(i+1) \\bmod n}$ [1].\n\n"
                    "```mermaid\ngraph LR\n  P1[Process P1] -->|Holds R1 / Waits R2| P2[Process P2]\n  P2 -->|Holds R2 / Waits R1| P1\n```\n\n"
                    "#### 2. Handling Strategies\n"
                    "- **Prevention**: Break at least one Coffman condition (e.g., total ordering of lock acquisition prevents Circular Wait).\n"
                    "- **Avoidance**: Use **Banker's Algorithm** to verify a **Safe State** before granting requests [1].\n\n"
                    "> **Exam Tip**: Always emphasize that *all four* conditions must hold simultaneously for a deadlock to occur.",
                    json.dumps(sample_citations),
                    json.dumps(sample_telemetry),
                    now,
                ),
            )
