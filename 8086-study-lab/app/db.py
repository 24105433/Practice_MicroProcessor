"""SQLite progress tracking: attempts, accuracy, weak spots, mistakes, drafts, completed lessons."""
from __future__ import annotations

import json
import os
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB = ROOT / "study_progress.db"
_lock = threading.Lock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS attempts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    module TEXT NOT NULL,      -- drill | decoder | lesson | boss
    chip TEXT NOT NULL,        -- 8255 | 8253 | 8259 | decoding | asm
    topic TEXT NOT NULL,       -- e.g. 8255_mode, decoder_exam, t6-2, b3-stage2
    correct INTEGER NOT NULL,
    detail TEXT
);
CREATE INDEX IF NOT EXISTS ix_attempts_topic ON attempts(topic);
CREATE TABLE IF NOT EXISTS drafts (
    lesson_id TEXT PRIMARY KEY,
    code TEXT NOT NULL,
    updated TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS completed_lessons (
    lesson_id TEXT PRIMARY KEY,
    ts TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS boss_progress (
    challenge_id TEXT NOT NULL,
    stage INTEGER NOT NULL,
    ts TEXT NOT NULL,
    PRIMARY KEY (challenge_id, stage)
);
"""

TOPIC_LABELS = {
    "8255_mode": "8255 mode-set word", "8255_bsr": "8255 BSR word", "8253_cw": "8253 control word",
    "8259_icw1": "8259 ICW1", "8259_icw2": "8259 ICW2", "8259_icw3m": "8259 ICW3 (master)",
    "8259_icw3s": "8259 ICW3 (slave)", "8259_icw4": "8259 ICW4", "8259_ocw1": "8259 OCW1 (IMR)",
    "8259_ocw2": "8259 OCW2 (EOI)", "decoder_beginner": "Decoding: beginner 8-bit",
    "decoder_intermediate": "Decoding: 16-bit 74LS138", "decoder_exam": "Decoding: exam (banks + don't-care)",
}


def db_path() -> Path:
    return Path(os.environ.get("STUDY_DB", DEFAULT_DB))


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    with _lock:
        conn = sqlite3.connect(db_path())
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()


def init_db() -> None:
    db_path().parent.mkdir(parents=True, exist_ok=True)
    with connect() as c:
        c.executescript(SCHEMA)


def record_attempt(module: str, chip: str, topic: str, correct: bool, detail: Any = None) -> None:
    with connect() as c:
        c.execute("INSERT INTO attempts(ts, module, chip, topic, correct, detail) VALUES (?,?,?,?,?,?)",
                  (_now(), module, chip, topic, int(bool(correct)), json.dumps(detail) if detail is not None else None))


def save_draft(lesson_id: str, code: str) -> None:
    with connect() as c:
        c.execute("INSERT INTO drafts(lesson_id, code, updated) VALUES (?,?,?) "
                  "ON CONFLICT(lesson_id) DO UPDATE SET code=excluded.code, updated=excluded.updated",
                  (lesson_id, code, _now()))


def get_draft(lesson_id: str) -> str | None:
    with connect() as c:
        row = c.execute("SELECT code FROM drafts WHERE lesson_id=?", (lesson_id,)).fetchone()
    return row["code"] if row else None


def mark_complete(lesson_id: str) -> None:
    with connect() as c:
        c.execute("INSERT OR IGNORE INTO completed_lessons(lesson_id, ts) VALUES (?,?)", (lesson_id, _now()))


def completed_lessons() -> set[str]:
    with connect() as c:
        return {r["lesson_id"] for r in c.execute("SELECT lesson_id FROM completed_lessons")}


def mark_boss_stage(cid: str, stage: int) -> None:
    with connect() as c:
        c.execute("INSERT OR IGNORE INTO boss_progress(challenge_id, stage, ts) VALUES (?,?,?)", (cid, stage, _now()))


def boss_progress() -> dict[str, list[int]]:
    out: dict[str, list[int]] = {}
    with connect() as c:
        for r in c.execute("SELECT challenge_id, stage FROM boss_progress ORDER BY stage"):
            out.setdefault(r["challenge_id"], []).append(r["stage"])
    return out


def accuracy_by(column: str) -> dict[str, dict[str, Any]]:
    if column not in ("chip", "topic", "module"):
        raise ValueError(column)
    with connect() as c:
        rows = c.execute(f"SELECT {column} AS k, COUNT(*) AS n, SUM(correct) AS ok FROM attempts GROUP BY {column}")
        return {r["k"]: {"attempts": r["n"], "correct": r["ok"] or 0,
                         "accuracy": round(100 * (r["ok"] or 0) / r["n"], 1)} for r in rows}


def weak_spots(limit: int = 5, min_attempts: int = 2) -> list[dict[str, Any]]:
    """Topics ranked by accuracy over the last 20 attempts each (lowest first)."""
    with connect() as c:
        rows = c.execute("""
            SELECT topic, chip, module, COUNT(*) AS n, SUM(correct) AS ok FROM (
                SELECT topic, chip, module, correct,
                       ROW_NUMBER() OVER (PARTITION BY topic ORDER BY id DESC) AS rn
                FROM attempts WHERE module IN ('drill', 'decoder')
            ) WHERE rn <= 20 GROUP BY topic HAVING n >= ? ORDER BY (1.0 * ok / n) ASC, n DESC LIMIT ?
        """, (min_attempts, limit)).fetchall()
    out = []
    for r in rows:
        acc = round(100 * (r["ok"] or 0) / r["n"], 1)
        if acc >= 90:
            continue
        out.append({"topic": r["topic"], "label": TOPIC_LABELS.get(r["topic"], r["topic"]), "chip": r["chip"],
                    "module": r["module"], "attempts": r["n"], "accuracy": acc})
    return out


def recent_mistakes(limit: int = 10) -> list[dict[str, Any]]:
    with connect() as c:
        rows = c.execute("SELECT ts, module, chip, topic, detail FROM attempts WHERE correct=0 "
                         "ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    out = []
    for r in rows:
        detail = json.loads(r["detail"]) if r["detail"] else None
        out.append({"ts": r["ts"], "module": r["module"], "chip": r["chip"], "topic": r["topic"],
                    "label": TOPIC_LABELS.get(r["topic"], r["topic"]), "detail": detail})
    return out


def totals() -> dict[str, int]:
    with connect() as c:
        r = c.execute("SELECT COUNT(*) AS n, COALESCE(SUM(correct),0) AS ok FROM attempts").fetchone()
    return {"attempts": r["n"], "correct": r["ok"]}


def reset_all() -> None:
    with connect() as c:
        for t in ("attempts", "drafts", "completed_lessons", "boss_progress"):
            c.execute(f"DELETE FROM {t}")
