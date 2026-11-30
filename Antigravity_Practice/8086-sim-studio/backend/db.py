"""
SQLite persistence for 8086 Live Hardware & Interfacing Studio (`studio_progress.db`).

Stores:
- Per-topic mastery statistics (attempts, correct, streak)
- Mistake log with expected vs submitted answers
- Weak-bit analytics (which address/control bits are missed most often)
- Saved assembly code and completion status per guided lab
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = ROOT_DIR / "studio_progress.db"


class ProgressDB:
    def __init__(self, db_path: Path | str = DEFAULT_DB_PATH) -> None:
        self.db_path = Path(db_path)
        self._initialized = False

    def _raw_connect(self) -> sqlite3.Connection:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def _connect(self) -> sqlite3.Connection:
        if not self._initialized:
            self.init_db()
        return self._raw_connect()

    def init_db(self) -> None:
        with self._raw_connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS topic_mastery (
                    topic TEXT PRIMARY KEY,
                    category TEXT NOT NULL DEFAULT 'general',
                    attempts INTEGER NOT NULL DEFAULT 0,
                    correct INTEGER NOT NULL DEFAULT 0,
                    streak INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS mistake_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    category TEXT NOT NULL,
                    topic TEXT NOT NULL,
                    prompt TEXT NOT NULL,
                    expected TEXT NOT NULL,
                    submitted TEXT NOT NULL,
                    wrong_bits TEXT NOT NULL DEFAULT '[]',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS weak_bits (
                    bit_key TEXT PRIMARY KEY,
                    category TEXT NOT NULL,
                    bit_label TEXT NOT NULL,
                    miss_count INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS lab_progress (
                    lab_id TEXT PRIMARY KEY,
                    passed INTEGER NOT NULL DEFAULT 0,
                    attempts INTEGER NOT NULL DEFAULT 0,
                    saved_code TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL
                );
                """
            )
        self._initialized = True

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat(timespec="seconds")

    def record_attempt(
        self,
        topic: str,
        passed: bool,
        category: str,
        prompt: str = "",
        expected: str = "",
        submitted: str = "",
        wrong_bits: list[str] | None = None,
    ) -> None:
        now = self._now()
        wbits = wrong_bits or []
        with self._connect() as conn:
            row = conn.execute(
                "SELECT attempts, correct, streak FROM topic_mastery WHERE topic = ?", (topic,)
            ).fetchone()
            if row is None:
                conn.execute(
                    """
                    INSERT INTO topic_mastery (topic, category, attempts, correct, streak, updated_at)
                    VALUES (?, ?, 1, ?, ?, ?)
                    """,
                    (topic, category, 1 if passed else 0, 1 if passed else 0, now),
                )
            else:
                attempts = row["attempts"] + 1
                correct = row["correct"] + (1 if passed else 0)
                streak = (row["streak"] + 1) if passed else 0
                conn.execute(
                    """
                    UPDATE topic_mastery
                    SET category = ?, attempts = ?, correct = ?, streak = ?, updated_at = ?
                    WHERE topic = ?
                    """,
                    (category, attempts, correct, streak, now, topic),
                )

            if not passed:
                conn.execute(
                    """
                    INSERT INTO mistake_log (category, topic, prompt, expected, submitted, wrong_bits, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (category, topic, prompt[:300], expected[:200], submitted[:200], json.dumps(wbits), now),
                )
                for bit in wbits:
                    bkey = f"{category}:{bit}"
                    conn.execute(
                        """
                        INSERT INTO weak_bits (bit_key, category, bit_label, miss_count, updated_at)
                        VALUES (?, ?, ?, 1, ?)
                        ON CONFLICT(bit_key) DO UPDATE SET
                            miss_count = miss_count + 1,
                            updated_at = excluded.updated_at
                        """,
                        (bkey, category, bit, now),
                    )

    def save_lab_progress(self, lab_id: str, code: str, passed: bool | None = None) -> None:
        now = self._now()
        with self._connect() as conn:
            row = conn.execute(
                "SELECT passed, attempts FROM lab_progress WHERE lab_id = ?", (lab_id,)
            ).fetchone()
            if row is None:
                conn.execute(
                    """
                    INSERT INTO lab_progress (lab_id, passed, attempts, saved_code, updated_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (lab_id, 1 if passed else 0, 1 if passed is not None else 0, code, now),
                )
            else:
                new_passed = 1 if (row["passed"] or passed) else 0
                new_attempts = row["attempts"] + (1 if passed is not None else 0)
                conn.execute(
                    """
                    UPDATE lab_progress
                    SET passed = ?, attempts = ?, saved_code = ?, updated_at = ?
                    WHERE lab_id = ?
                    """,
                    (new_passed, new_attempts, code, now, lab_id),
                )

    def get_all_lab_progress(self) -> dict[str, dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT lab_id, passed, attempts, saved_code, updated_at FROM lab_progress").fetchall()
        return {
            r["lab_id"]: {
                "passed": bool(r["passed"]),
                "attempts": r["attempts"],
                "saved_code": r["saved_code"],
                "updated_at": r["updated_at"],
            }
            for r in rows
        }

    def get_lab_saved_code(self, lab_id: str) -> str | None:
        with self._connect() as conn:
            row = conn.execute("SELECT saved_code FROM lab_progress WHERE lab_id = ?", (lab_id,)).fetchone()
        return row["saved_code"] if (row and row["saved_code"]) else None

    def get_dashboard(self, total_labs: int = 24) -> dict[str, Any]:
        with self._connect() as conn:
            topics_rows = conn.execute(
                "SELECT topic, category, attempts, correct, streak, updated_at FROM topic_mastery ORDER BY (CAST(correct AS REAL)/MAX(attempts,1)) ASC, attempts DESC"
            ).fetchall()
            weak_bit_rows = conn.execute(
                "SELECT bit_key, category, bit_label, miss_count, updated_at FROM weak_bits ORDER BY miss_count DESC LIMIT 12"
            ).fetchall()
            mistake_rows = conn.execute(
                "SELECT id, category, topic, prompt, expected, submitted, wrong_bits, created_at FROM mistake_log ORDER BY id DESC LIMIT 20"
            ).fetchall()
            lab_rows = conn.execute("SELECT lab_id, passed, attempts FROM lab_progress").fetchall()

        topics = []
        total_attempts = 0
        total_correct = 0
        for r in topics_rows:
            att = r["attempts"]
            cor = r["correct"]
            total_attempts += att
            total_correct += cor
            pct = round((cor / att) * 100.0, 1) if att > 0 else 0.0
            topics.append({
                "topic": r["topic"],
                "category": r["category"],
                "attempts": att,
                "correct": cor,
                "mastery_pct": pct,
                "streak": r["streak"],
                "updated_at": r["updated_at"],
            })

        labs_completed = sum(1 for r in lab_rows if r["passed"])
        overall_accuracy = round((total_correct / total_attempts) * 100.0, 1) if total_attempts > 0 else 0.0

        weakest_topics = [t for t in topics if t["mastery_pct"] < 85.0][:5]
        if not weakest_topics and topics:
            weakest_topics = topics[:3]

        return {
            "summary": {
                "labs_completed": labs_completed,
                "total_labs": total_labs,
                "total_attempts": total_attempts,
                "total_correct": total_correct,
                "overall_accuracy_pct": overall_accuracy,
            },
            "topics": topics,
            "weakest_topics": weakest_topics,
            "weak_bits": [
                {
                    "bit_key": r["bit_key"],
                    "category": r["category"],
                    "bit_label": r["bit_label"],
                    "miss_count": r["miss_count"],
                }
                for r in weak_bit_rows
            ],
            "recent_mistakes": [
                {
                    "id": r["id"],
                    "category": r["category"],
                    "topic": r["topic"],
                    "prompt": r["prompt"],
                    "expected": r["expected"],
                    "submitted": r["submitted"],
                    "wrong_bits": json.loads(r["wrong_bits"] or "[]"),
                    "created_at": r["created_at"],
                }
                for r in mistake_rows
            ],
        }

    def reset_progress(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                DELETE FROM topic_mastery;
                DELETE FROM mistake_log;
                DELETE FROM weak_bits;
                DELETE FROM lab_progress;
                """
            )
