from __future__ import annotations

import asyncio
from datetime import datetime, timezone

import pytest

from core.database import ZoroDB


@pytest.fixture
async def db() -> ZoroDB:
    d = ZoroDB(":memory:")
    await d.init()
    return d


class TestInit:
    async def test_creates_all_tables(self, db: ZoroDB) -> None:
        tables = await db.list_tables()
        assert "sessions" in tables
        assert "tickets" in tables
        assert "events" in tables
        assert "memory" in tables


class TestSessions:
    async def test_upsert_insert(self, db: ZoroDB) -> None:
        await db.upsert_session("shopify", "shopify", "~/projects/shopify", "idle")
        session = await db.get_session("shopify")
        assert session is not None
        assert session["name"] == "shopify"
        assert session["state"] == "idle"

    async def test_upsert_update(self, db: ZoroDB) -> None:
        await db.upsert_session("shopify", "shopify", "~/projects/shopify", "idle")
        await db.upsert_session("shopify", "shopify", "~/projects/shopify", "busy")
        session = await db.get_session("shopify")
        assert session is not None
        assert session["state"] == "busy"

    async def test_get_session_not_found(self, db: ZoroDB) -> None:
        result = await db.get_session("nonexistent")
        assert result is None

    async def test_get_all_sessions(self, db: ZoroDB) -> None:
        await db.upsert_session("shopify", "shopify", "~/p/shopify", "idle")
        await db.upsert_session("zenloop", "zenloop", "~/p/zenloop", "busy")
        sessions = await db.get_all_sessions()
        assert len(sessions) == 2
        names = {s["name"] for s in sessions}
        assert names == {"shopify", "zenloop"}


class TestTickets:
    async def test_upsert_insert(self, db: ZoroDB) -> None:
        await db.upsert_ticket("t1", "Fix bug", "mine", "shopify", "queued")
        ticket = await db.get_ticket("t1")
        assert ticket is not None
        assert ticket["name"] == "Fix bug"
        assert ticket["status"] == "queued"
        assert ticket["attempt_count"] == 0

    async def test_upsert_update(self, db: ZoroDB) -> None:
        await db.upsert_ticket("t1", "Fix bug", "mine", "shopify", "queued")
        await db.upsert_ticket("t1", "Fix bug", "mine", "shopify", "in_progress")
        ticket = await db.get_ticket("t1")
        assert ticket is not None
        assert ticket["status"] == "in_progress"

    async def test_get_ticket_not_found(self, db: ZoroDB) -> None:
        result = await db.get_ticket("nonexistent")
        assert result is None

    async def test_get_tickets_by_status(self, db: ZoroDB) -> None:
        await db.upsert_ticket("t1", "A", "mine", "shopify", "queued")
        await db.upsert_ticket("t2", "B", "mine", "shopify", "in_progress")
        await db.upsert_ticket("t3", "C", "mine", "zenloop", "queued")
        queued = await db.get_tickets_by_status("queued")
        assert len(queued) == 2
        assert {t["gid"] for t in queued} == {"t1", "t3"}

    async def test_get_tickets_by_session(self, db: ZoroDB) -> None:
        await db.upsert_ticket("t1", "A", "mine", "shopify", "queued")
        await db.upsert_ticket("t2", "B", "mine", "zenloop", "queued")
        await db.upsert_ticket("t3", "C", "mine", "shopify", "done")
        shopify_tickets = await db.get_tickets_by_session("shopify")
        assert len(shopify_tickets) == 2
        assert {t["gid"] for t in shopify_tickets} == {"t1", "t3"}

    async def test_increment_attempt(self, db: ZoroDB) -> None:
        await db.upsert_ticket("t1", "Fix bug", "mine", "shopify", "queued")
        await db.increment_ticket_attempt("t1")
        ticket = await db.get_ticket("t1")
        assert ticket is not None
        assert ticket["attempt_count"] == 1
        await db.increment_ticket_attempt("t1")
        ticket = await db.get_ticket("t1")
        assert ticket is not None
        assert ticket["attempt_count"] == 2


class TestEvents:
    async def test_log_event(self, db: ZoroDB) -> None:
        await db.log_event("t1", "shopify", "routed", '{"target": "shopify"}')
        events = await db.get_events("t1")
        assert len(events) == 1
        assert events[0]["event_type"] == "routed"
        assert events[0]["ticket_gid"] == "t1"
        assert events[0]["session_name"] == "shopify"

    async def test_get_events_ordered(self, db: ZoroDB) -> None:
        await db.log_event("t1", "shopify", "routed", "{}")
        await db.log_event("t1", "shopify", "started", "{}")
        await db.log_event("t1", "shopify", "done", "{}")
        events = await db.get_events("t1")
        assert len(events) == 3
        types = [e["event_type"] for e in events]
        assert types == ["routed", "started", "done"]


class TestMemory:
    async def test_set_and_get(self, db: ZoroDB) -> None:
        await db.set_memory("shopify", "last_error", "timeout")
        memory = await db.get_memory("shopify")
        assert memory == {"last_error": "timeout"}

    async def test_upsert_memory(self, db: ZoroDB) -> None:
        await db.set_memory("shopify", "retries", "1")
        await db.set_memory("shopify", "retries", "2")
        memory = await db.get_memory("shopify")
        assert memory == {"retries": "2"}

    async def test_multiple_keys(self, db: ZoroDB) -> None:
        await db.set_memory("shopify", "a", "1")
        await db.set_memory("shopify", "b", "2")
        await db.set_memory("zenloop", "a", "3")
        shopify_mem = await db.get_memory("shopify")
        assert shopify_mem == {"a": "1", "b": "2"}
        zenloop_mem = await db.get_memory("zenloop")
        assert zenloop_mem == {"a": "3"}

    async def test_get_empty_memory(self, db: ZoroDB) -> None:
        memory = await db.get_memory("nonexistent")
        assert memory == {}


class TestConcurrency:
    async def test_concurrent_writes(self, db: ZoroDB) -> None:
        async def write(i: int) -> None:
            await db.upsert_ticket(f"t{i}", f"Ticket {i}", "mine", "shopify", "queued")

        await asyncio.gather(*[write(i) for i in range(10)])
        for i in range(10):
            ticket = await db.get_ticket(f"t{i}")
            assert ticket is not None
            assert ticket["name"] == f"Ticket {i}"
