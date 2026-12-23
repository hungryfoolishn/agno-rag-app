"""SQLite 会话/消息存储（同步 sqlite3，WAL 模式）。"""
import sqlite3
import threading
import uuid
from datetime import datetime, timezone


class SessionStore:
    def __init__(self, path: str):
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        self._init()

    def _init(self):
        with self._lock, self._conn:
            self._conn.executescript(
                """
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS sessions (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    citations TEXT,
                    trace_url TEXT,
                    created_at TEXT NOT NULL
                );
                """
            )

    def _now(self) -> str:
        return datetime.now(timezone.utc).isoformat(timespec="seconds")

    def ensure_session(self, session_id: str | None) -> str:
        sid = session_id or uuid.uuid4().hex
        with self._lock, self._conn:
            row = self._conn.execute("SELECT 1 FROM sessions WHERE id=?", (sid,)).fetchone()
            if row is None:
                now = self._now()
                self._conn.execute(
                    "INSERT INTO sessions (id, title, created_at, updated_at) VALUES (?, ?, ?, ?)",
                    (sid, "新对话", now, now),
                )
        return sid

    def add_message(
        self,
        session_id: str,
        role: str,
        content: str,
        citations: str | None = None,
        trace_url: str | None = None,
    ) -> int:
        with self._lock, self._conn:
            cur = self._conn.execute(
                "INSERT INTO messages (session_id, role, content, citations, trace_url, created_at)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (session_id, role, content, citations, trace_url, self._now()),
            )
            return cur.lastrowid

    def rename_session(self, session_id: str, title: str):
        with self._lock, self._conn:
            self._conn.execute(
                "UPDATE sessions SET title=?, updated_at=? WHERE id=?",
                (title.strip()[:60] or "未命名", self._now(), session_id),
            )
            self._conn.execute(
                "UPDATE sessions SET updated_at=? WHERE id=?", (self._now(), session_id)
            )

    def set_title_if_default(self, session_id: str, first_message: str):
        title = first_message.strip()[:30] or "新对话"
        with self._lock, self._conn:
            self._conn.execute(
                "UPDATE sessions SET title=? WHERE id=? AND title='新对话'",
                (title, session_id),
            )

    def list_sessions(self) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, title, created_at, updated_at FROM sessions ORDER BY updated_at DESC"
            ).fetchall()
        return [dict(r) for r in rows]

    def get_messages(self, session_id: str) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, role, content, citations, trace_url, created_at FROM messages"
                " WHERE session_id=? ORDER BY id",
                (session_id,),
            ).fetchall()
        return [dict(r) for r in rows]

    def delete_session(self, session_id: str):
        with self._lock, self._conn:
            self._conn.execute("DELETE FROM messages WHERE session_id=?", (session_id,))
            self._conn.execute("DELETE FROM sessions WHERE id=?", (session_id,))
