"""SQLite storage for questions, interview sessions and their message history."""

import json
import sqlite3
import time
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "preppy.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS questions (
    id INTEGER PRIMARY KEY,
    title TEXT NOT NULL,
    company TEXT NOT NULL,
    summary TEXT NOT NULL,
    parts TEXT NOT NULL,          -- JSON list of parts
    source_name TEXT,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
    id INTEGER PRIMARY KEY,
    question_id INTEGER NOT NULL REFERENCES questions(id) ON DELETE CASCADE,
    stage TEXT NOT NULL DEFAULT 'clarify',
    part_index INTEGER NOT NULL DEFAULT 0,
    code TEXT NOT NULL DEFAULT '',
    scratchpad TEXT NOT NULL DEFAULT '',
    last_run TEXT,                -- JSON
    feedback TEXT,                -- JSON
    started_at REAL NOT NULL,
    ended_at REAL,
    paused_at REAL,               -- set while the timer is paused
    paused_secs REAL NOT NULL DEFAULT 0,  -- total time spent paused before paused_at
    ai_assist INTEGER NOT NULL DEFAULT 0,  -- AI coding assistant enabled
    assist_seen INTEGER NOT NULL DEFAULT 0,  -- last assistant-channel message id the interviewer was shown
    assist_part INTEGER NOT NULL DEFAULT -1  -- last part the assistant was shown
);
-- API message history, append-only. `content` is the exact content sent to or
-- returned by the API; `display` is the text shown in the chat UI (NULL = hidden).
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY,
    session_id INTEGER NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    channel TEXT NOT NULL DEFAULT 'interviewer',  -- 'interviewer' or 'assistant'
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    display TEXT,
    created_at REAL NOT NULL
);
"""


def connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init():
    with connect() as conn:
        conn.executescript(SCHEMA)
        # Add columns that older databases are missing.
        for table, col, ddl in [
            ("sessions", "paused_at", "REAL"),
            ("sessions", "paused_secs", "REAL NOT NULL DEFAULT 0"),
            ("sessions", "ai_assist", "INTEGER NOT NULL DEFAULT 0"),
            ("sessions", "assist_seen", "INTEGER NOT NULL DEFAULT 0"),
            ("sessions", "assist_part", "INTEGER NOT NULL DEFAULT -1"),
            ("messages", "channel", "TEXT NOT NULL DEFAULT 'interviewer'"),
        ]:
            if col not in {r["name"] for r in conn.execute(f"PRAGMA table_info({table})")}:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}")


def _question(row) -> dict:
    return {**dict(row), "parts": json.loads(row["parts"])}


def _session(row) -> dict:
    d = dict(row)
    for k in ("last_run", "feedback"):
        d[k] = json.loads(d[k]) if d[k] else None
    return d


# --- questions ---

def add_question(title, company, summary, parts, source_name=None) -> int:
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO questions (title, company, summary, parts, source_name, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (title, company, summary, json.dumps(parts), source_name, time.time()),
        )
        return cur.lastrowid


def list_questions() -> list[dict]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM questions ORDER BY company, created_at DESC").fetchall()
    return [_question(r) for r in rows]


def get_question(qid: int) -> dict | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM questions WHERE id = ?", (qid,)).fetchone()
    return _question(row) if row else None


def update_question(qid: int, fields: dict):
    allowed = {"title", "company", "summary", "parts"}
    fields = {k: (json.dumps(v) if k == "parts" else v) for k, v in fields.items() if k in allowed}
    if not fields:
        return
    sets = ", ".join(f"{k} = ?" for k in fields)
    with connect() as conn:
        conn.execute(f"UPDATE questions SET {sets} WHERE id = ?", (*fields.values(), qid))


def delete_question(qid: int):
    with connect() as conn:
        conn.execute("DELETE FROM questions WHERE id = ?", (qid,))


# --- sessions ---

def create_session(question_id: int, code: str, ai_assist: bool = False) -> int:
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO sessions (question_id, code, started_at, ai_assist) VALUES (?, ?, ?, ?)",
            (question_id, code, time.time(), int(ai_assist)),
        )
        return cur.lastrowid


def get_session(sid: int) -> dict | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM sessions WHERE id = ?", (sid,)).fetchone()
    return _session(row) if row else None


def list_sessions() -> list[dict]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT s.*, q.title, q.company FROM sessions s JOIN questions q ON q.id = s.question_id"
            " ORDER BY s.started_at DESC"
        ).fetchall()
    return [_session(r) for r in rows]


def update_session(sid: int, **fields):
    for k in ("last_run", "feedback"):
        if k in fields and fields[k] is not None:
            fields[k] = json.dumps(fields[k])
    sets = ", ".join(f"{k} = ?" for k in fields)
    with connect() as conn:
        conn.execute(f"UPDATE sessions SET {sets} WHERE id = ?", (*fields.values(), sid))


# --- messages ---

def add_message(sid: int, role: str, content, display: str | None = None, channel: str = "interviewer"):
    with connect() as conn:
        conn.execute(
            "INSERT INTO messages (session_id, channel, role, content, display, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (sid, channel, role, json.dumps(content), display, time.time()),
        )


def get_api_messages(sid: int, channel: str = "interviewer") -> list[dict]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT role, content FROM messages WHERE session_id = ? AND channel = ? ORDER BY id", (sid, channel)
        ).fetchall()
    return [{"role": r["role"], "content": json.loads(r["content"])} for r in rows]


def get_transcript(sid: int, channel: str = "interviewer", after_id: int = 0) -> list[dict]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT id, role, display, created_at FROM messages"
            " WHERE session_id = ? AND channel = ? AND id > ? AND display IS NOT NULL ORDER BY id",
            (sid, channel, after_id),
        ).fetchall()
    return [dict(r) for r in rows]
