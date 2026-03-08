from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from core.scheduler import ZoroScheduler
from core.session_manager import SessionState, ZoroSessionManager
from core.database import ZoroDB
from core.providers.base import Ticket, TicketCategory


@pytest.fixture
async def db() -> ZoroDB:
    d = ZoroDB(":memory:")
    await d.init()
    return d


@pytest.fixture
def session_mgr() -> ZoroSessionManager:
    mgr = ZoroSessionManager()
    s1 = mgr.register("shopify")
    s1.transition(SessionState.IDLE)
    s2 = mgr.register("zenloop")
    s2.transition(SessionState.IDLE)
    return mgr


@pytest.fixture
def mock_provider() -> AsyncMock:
    provider = AsyncMock()
    provider.poll = AsyncMock(return_value=[])
    provider.post_comment = AsyncMock()
    return provider


@pytest.fixture
async def scheduler(db: ZoroDB, session_mgr: ZoroSessionManager, mock_provider: AsyncMock) -> ZoroScheduler:
    providers = {"asana": mock_provider}
    session_project_map = {"shopify": ["proj1"], "zenloop": ["proj2"]}
    session_providers = {"shopify": "asana", "zenloop": "asana"}
    iterm_mgr = AsyncMock()
    return ZoroScheduler(
        db=db,
        session_mgr=session_mgr,
        providers=providers,
        session_project_map=session_project_map,
        session_providers=session_providers,
        iterm_mgr=iterm_mgr,
    )


def make_ticket(id: str = "t1", name: str = "Fix bug", project_id: str = "proj1", category: TicketCategory = TicketCategory.MINE) -> Ticket:
    return Ticket(id=id, name=name, category=category, project_id=project_id, assignee="u1", url=f"https://example.com/{id}")


class TestPollCycle:
    async def test_discovers_new_tickets(self, scheduler: ZoroScheduler, mock_provider: AsyncMock, db: ZoroDB) -> None:
        mock_provider.poll.return_value = [make_ticket("t1", project_id="proj1")]
        await scheduler.run_poll_cycle()
        ticket = await db.get_ticket("t1")
        assert ticket is not None
        assert ticket["name"] == "Fix bug"

    async def test_idle_session_gets_dispatched(self, scheduler: ZoroScheduler, mock_provider: AsyncMock, db: ZoroDB, session_mgr: ZoroSessionManager) -> None:
        mock_provider.poll.return_value = [make_ticket("t1", project_id="proj1")]
        await scheduler.run_poll_cycle()
        ticket = await db.get_ticket("t1")
        assert ticket is not None
        assert ticket["status"] == "in_progress"
        s = session_mgr.get("shopify")
        assert s is not None
        assert s.state == SessionState.BUSY
        assert s.current_ticket_gid == "t1"

    async def test_busy_session_queues_ticket(self, scheduler: ZoroScheduler, mock_provider: AsyncMock, db: ZoroDB, session_mgr: ZoroSessionManager) -> None:
        s = session_mgr.get("shopify")
        assert s is not None
        s.transition(SessionState.BUSY, ticket_gid="t0")

        mock_provider.poll.return_value = [make_ticket("t1", project_id="proj1")]
        await scheduler.run_poll_cycle()
        ticket = await db.get_ticket("t1")
        assert ticket is not None
        assert ticket["status"] == "queued"

    async def test_duplicate_ticket_not_reinserted(self, scheduler: ZoroScheduler, mock_provider: AsyncMock, db: ZoroDB) -> None:
        mock_provider.poll.return_value = [make_ticket("t1", project_id="proj1")]
        await scheduler.run_poll_cycle()
        # Poll again with same ticket
        await scheduler.run_poll_cycle()
        events = await db.get_events("t1")
        routed_events = [e for e in events if e["event_type"] == "routed"]
        assert len(routed_events) == 1

    async def test_dequeues_on_session_idle(self, scheduler: ZoroScheduler, mock_provider: AsyncMock, db: ZoroDB, session_mgr: ZoroSessionManager) -> None:
        s = session_mgr.get("shopify")
        assert s is not None
        s.transition(SessionState.BUSY, ticket_gid="t0")

        # Queue a ticket
        mock_provider.poll.return_value = [make_ticket("t1", project_id="proj1")]
        await scheduler.run_poll_cycle()
        assert (await db.get_ticket("t1"))["status"] == "queued"

        # Session becomes idle
        s.transition(SessionState.IDLE)
        mock_provider.poll.return_value = []
        await scheduler.run_poll_cycle()
        ticket = await db.get_ticket("t1")
        assert ticket["status"] == "in_progress"


class TestMultiProvider:
    async def test_routes_to_correct_provider_session(self, scheduler: ZoroScheduler, mock_provider: AsyncMock, db: ZoroDB) -> None:
        mock_provider.poll.return_value = [
            make_ticket("t1", project_id="proj1"),
            make_ticket("t2", project_id="proj2"),
        ]
        await scheduler.run_poll_cycle()
        t1 = await db.get_ticket("t1")
        t2 = await db.get_ticket("t2")
        assert t1["session_name"] == "shopify"
        assert t2["session_name"] == "zenloop"
