from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from web.server import create_app
from core.session_manager import ZoroSessionManager, SessionState
from core.database import ZoroDB


@pytest.fixture
async def db() -> ZoroDB:
    d = ZoroDB(":memory:")
    await d.init()
    return d


@pytest.fixture
def session_mgr() -> ZoroSessionManager:
    mgr = ZoroSessionManager()
    mgr.register("shopify")
    mgr.register("zenloop")
    s = mgr.get("shopify")
    assert s is not None
    s.transition(SessionState.IDLE)
    return mgr


@pytest.fixture
async def client(db: ZoroDB, session_mgr: ZoroSessionManager) -> TestClient:
    app = create_app(db=db, session_mgr=session_mgr)
    return TestClient(app)


class TestSessionEndpoints:
    async def test_get_sessions(self, client: TestClient) -> None:
        resp = client.get("/api/sessions")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 2
        names = {s["name"] for s in data}
        assert names == {"shopify", "zenloop"}

    async def test_get_sessions_includes_state(self, client: TestClient) -> None:
        resp = client.get("/api/sessions")
        data = resp.json()
        shopify = next(s for s in data if s["name"] == "shopify")
        assert shopify["state"] == "idle"

    async def test_force_idle(self, client: TestClient, session_mgr: ZoroSessionManager) -> None:
        s = session_mgr.get("shopify")
        assert s is not None
        s.transition(SessionState.BUSY, ticket_gid="t1")
        resp = client.post("/api/sessions/shopify/force-idle")
        assert resp.status_code == 200
        assert s.state == SessionState.IDLE

    async def test_pause_session(self, client: TestClient, session_mgr: ZoroSessionManager) -> None:
        resp = client.post("/api/sessions/shopify/pause")
        assert resp.status_code == 200
        s = session_mgr.get("shopify")
        assert s is not None
        assert s.state == SessionState.PAUSED

    async def test_resume_session(self, client: TestClient, session_mgr: ZoroSessionManager) -> None:
        s = session_mgr.get("shopify")
        assert s is not None
        s.transition(SessionState.PAUSED)
        resp = client.post("/api/sessions/shopify/resume")
        assert resp.status_code == 200
        assert s.state == SessionState.IDLE

    async def test_invalid_session_404(self, client: TestClient) -> None:
        resp = client.post("/api/sessions/nonexistent/force-idle")
        assert resp.status_code == 404

    async def test_send_message(self, client: TestClient) -> None:
        resp = client.post("/api/sessions/shopify/send", json={"message": "hello"})
        assert resp.status_code == 200

    async def test_get_buffer(self, client: TestClient, session_mgr: ZoroSessionManager) -> None:
        s = session_mgr.get("shopify")
        assert s is not None
        s.append_buffer(["line 1", "line 2", "line 3"])
        resp = client.get("/api/sessions/shopify/buffer")
        assert resp.status_code == 200
        assert resp.json()["lines"] == ["line 1", "line 2", "line 3"]


class TestTicketEndpoints:
    async def test_get_tickets(self, client: TestClient, db: ZoroDB) -> None:
        await db.upsert_ticket("t1", "Fix bug", "mine", "shopify", "queued")
        await db.upsert_ticket("t2", "Add feature", "mine", "zenloop", "done")
        resp = client.get("/api/tickets")
        assert resp.status_code == 200
        assert len(resp.json()) == 2

    async def test_get_tickets_filter_status(self, client: TestClient, db: ZoroDB) -> None:
        await db.upsert_ticket("t1", "Fix bug", "mine", "shopify", "queued")
        await db.upsert_ticket("t2", "Add feature", "mine", "zenloop", "done")
        resp = client.get("/api/tickets?status=queued")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 1
        assert data[0]["gid"] == "t1"

    async def test_get_events(self, client: TestClient, db: ZoroDB) -> None:
        await db.log_event("t1", "shopify", "routed", "{}")
        await db.log_event("t1", "shopify", "started", "{}")
        resp = client.get("/api/events?ticket_gid=t1")
        assert resp.status_code == 200
        assert len(resp.json()) == 2


class TestCockpitUI:
    async def test_serves_index(self, client: TestClient) -> None:
        resp = client.get("/")
        assert resp.status_code == 200
        assert "text/html" in resp.headers["content-type"]
        assert "ZORO" in resp.text
