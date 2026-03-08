from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import aiosqlite

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    name          TEXT PRIMARY KEY,
    iterm_tab     TEXT,
    repo_path     TEXT,
    state         TEXT,
    current_ticket_gid TEXT,
    last_ready_at TIMESTAMP,
    updated_at    TIMESTAMP
);

CREATE TABLE IF NOT EXISTS tickets (
    gid           TEXT PRIMARY KEY,
    name          TEXT,
    category      TEXT,
    session_name  TEXT,
    status        TEXT,
    attempt_count INTEGER DEFAULT 0,
    pr_url        TEXT,
    nudge_count   INTEGER DEFAULT 0,
    last_nudged_at TIMESTAMP,
    reviewed_at   TIMESTAMP,
    reviewer_gid  TEXT,
    first_seen_at TIMESTAMP,
    last_updated  TIMESTAMP
);

CREATE TABLE IF NOT EXISTS events (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    ticket_gid    TEXT,
    session_name  TEXT,
    event_type    TEXT,
    payload       TEXT,
    created_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS memory (
    session_name  TEXT,
    key           TEXT,
    value         TEXT,
    updated_at    TIMESTAMP,
    PRIMARY KEY (session_name, key)
);
"""


class ZoroDB:
    def __init__(self, db_path: str) -> None:
        self._db_path = db_path
        self._conn: aiosqlite.Connection | None = None

    async def init(self) -> None:
        self._conn = await aiosqlite.connect(self._db_path)
        self._conn.row_factory = aiosqlite.Row
        await self._conn.executescript(SCHEMA)
        await self._conn.commit()

    async def _get_conn(self) -> aiosqlite.Connection:
        if self._conn is None:
            raise RuntimeError("Database not initialized. Call init() first.")
        return self._conn

    async def close(self) -> None:
        if self._conn:
            await self._conn.close()
            self._conn = None

    def _now(self) -> str:
        return datetime.now(timezone.utc).isoformat()

    # --- Tables ---

    async def list_tables(self) -> list[str]:
        conn = await self._get_conn()
        cursor = await conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        )
        rows = await cursor.fetchall()
        return [row[0] for row in rows]

    # --- Sessions ---

    async def upsert_session(
        self, name: str, iterm_tab: str, repo_path: str, state: str
    ) -> None:
        conn = await self._get_conn()
        await conn.execute(
            """INSERT INTO sessions (name, iterm_tab, repo_path, state, updated_at)
               VALUES (?, ?, ?, ?, ?)
               ON CONFLICT(name) DO UPDATE SET
                 iterm_tab=excluded.iterm_tab,
                 repo_path=excluded.repo_path,
                 state=excluded.state,
                 updated_at=excluded.updated_at""",
            (name, iterm_tab, repo_path, state, self._now()),
        )
        await conn.commit()

    async def get_session(self, name: str) -> dict[str, Any] | None:
        conn = await self._get_conn()
        cursor = await conn.execute("SELECT * FROM sessions WHERE name=?", (name,))
        row = await cursor.fetchone()
        return dict(row) if row else None

    async def get_all_sessions(self) -> list[dict[str, Any]]:
        conn = await self._get_conn()
        cursor = await conn.execute("SELECT * FROM sessions")
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]

    # --- Tickets ---

    async def upsert_ticket(
        self,
        gid: str,
        name: str,
        category: str,
        session_name: str,
        status: str,
    ) -> None:
        conn = await self._get_conn()
        now = self._now()
        await conn.execute(
            """INSERT INTO tickets (gid, name, category, session_name, status, first_seen_at, last_updated)
               VALUES (?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(gid) DO UPDATE SET
                 name=excluded.name,
                 category=excluded.category,
                 session_name=excluded.session_name,
                 status=excluded.status,
                 last_updated=excluded.last_updated""",
            (gid, name, category, session_name, status, now, now),
        )
        await conn.commit()

    async def get_ticket(self, gid: str) -> dict[str, Any] | None:
        conn = await self._get_conn()
        cursor = await conn.execute("SELECT * FROM tickets WHERE gid=?", (gid,))
        row = await cursor.fetchone()
        return dict(row) if row else None

    async def get_tickets_by_status(self, status: str) -> list[dict[str, Any]]:
        conn = await self._get_conn()
        cursor = await conn.execute("SELECT * FROM tickets WHERE status=?", (status,))
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]

    async def get_tickets_by_session(self, session_name: str) -> list[dict[str, Any]]:
        conn = await self._get_conn()
        cursor = await conn.execute(
            "SELECT * FROM tickets WHERE session_name=?", (session_name,)
        )
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]

    async def increment_ticket_attempt(self, gid: str) -> None:
        conn = await self._get_conn()
        await conn.execute(
            "UPDATE tickets SET attempt_count = attempt_count + 1, last_updated=? WHERE gid=?",
            (self._now(), gid),
        )
        await conn.commit()

    # --- Events ---

    async def log_event(
        self, ticket_gid: str, session_name: str, event_type: str, payload: str
    ) -> None:
        conn = await self._get_conn()
        await conn.execute(
            "INSERT INTO events (ticket_gid, session_name, event_type, payload) VALUES (?, ?, ?, ?)",
            (ticket_gid, session_name, event_type, payload),
        )
        await conn.commit()

    async def get_events(self, ticket_gid: str) -> list[dict[str, Any]]:
        conn = await self._get_conn()
        cursor = await conn.execute(
            "SELECT * FROM events WHERE ticket_gid=? ORDER BY created_at, id",
            (ticket_gid,),
        )
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]

    # --- Memory ---

    async def set_memory(self, session_name: str, key: str, value: str) -> None:
        conn = await self._get_conn()
        await conn.execute(
            """INSERT INTO memory (session_name, key, value, updated_at)
               VALUES (?, ?, ?, ?)
               ON CONFLICT(session_name, key) DO UPDATE SET
                 value=excluded.value,
                 updated_at=excluded.updated_at""",
            (session_name, key, value, self._now()),
        )
        await conn.commit()

    async def get_memory(self, session_name: str) -> dict[str, str]:
        conn = await self._get_conn()
        cursor = await conn.execute(
            "SELECT key, value FROM memory WHERE session_name=?", (session_name,)
        )
        rows = await cursor.fetchall()
        return {row[0]: row[1] for row in rows}
