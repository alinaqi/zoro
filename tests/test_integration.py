"""End-to-end integration tests using real SQLite + real scheduler logic with mocked externals."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest

from brain.dispute import DisputeHandler
from brain.nudge import ReviewNudger
from brain.reviewer import ErrorLoopDetector
from core.database import ZoroDB
from core.providers.base import Ticket, TicketCategory
from core.scheduler import ZoroScheduler
from core.session_manager import SessionState, ZoroSessionManager


def make_ticket(
    id: str = "t1",
    name: str = "Fix bug",
    project_id: str = "proj1",
    category: TicketCategory = TicketCategory.MINE,
) -> Ticket:
    return Ticket(id=id, name=name, category=category, project_id=project_id, assignee="u1", url=f"https://example.com/{id}")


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
    p = AsyncMock()
    p.poll = AsyncMock(return_value=[])
    p.post_comment = AsyncMock()
    return p


@pytest.fixture
async def scheduler(db: ZoroDB, session_mgr: ZoroSessionManager, mock_provider: AsyncMock) -> ZoroScheduler:
    return ZoroScheduler(
        db=db,
        session_mgr=session_mgr,
        providers={"asana": mock_provider},
        session_project_map={"shopify": ["proj1"], "zenloop": ["proj2"]},
        session_providers={"shopify": "asana", "zenloop": "asana"},
        iterm_mgr=AsyncMock(),
    )


class TestFullNormalFlow:
    """Poll -> route -> dispatch -> READY signal -> done."""

    async def test_complete_ticket_lifecycle(
        self, scheduler: ZoroScheduler, mock_provider: AsyncMock,
        db: ZoroDB, session_mgr: ZoroSessionManager,
    ) -> None:
        # 1. Provider returns a ticket
        mock_provider.poll.return_value = [make_ticket("t1", project_id="proj1")]
        await scheduler.run_poll_cycle()

        # 2. Verify dispatched
        ticket = await db.get_ticket("t1")
        assert ticket["status"] == "in_progress"
        s = session_mgr.get("shopify")
        assert s.state == SessionState.BUSY
        assert s.current_ticket_gid == "t1"

        # 3. Session signals ready
        await scheduler.on_session_ready("shopify")

        # 4. Verify done
        ticket = await db.get_ticket("t1")
        assert ticket["status"] == "done"
        s = session_mgr.get("shopify")
        assert s.state == SessionState.IDLE
        assert s.current_ticket_gid is None

        # 5. Verify events
        events = await db.get_events("t1")
        event_types = [e["event_type"] for e in events]
        assert "routed" in event_types
        assert "started" in event_types
        assert "done" in event_types


class TestErrorLoopFlow:
    """Dispatch -> error detected -> re-approach -> done."""

    async def test_error_detection_and_reapproach(
        self, scheduler: ZoroScheduler, mock_provider: AsyncMock,
        db: ZoroDB, session_mgr: ZoroSessionManager,
    ) -> None:
        # Dispatch ticket
        mock_provider.poll.return_value = [make_ticket("t1", project_id="proj1")]
        await scheduler.run_poll_cycle()
        assert session_mgr.get("shopify").state == SessionState.BUSY

        # Simulate error loop detection
        detector = ErrorLoopDetector()
        error_lines = ["ok"] * 50 + ["Error: connection timeout"] * 5 + ["ok"] * 45
        result = detector.check_buffer(error_lines)
        assert result.detected is True

        # First re-approach
        action = detector.decide_action(attempt_count=0)
        assert action == "reapproach"

        # After second failure, escalate
        action = detector.decide_action(attempt_count=2)
        assert action == "escalate"


class TestDisputeFlow:
    """Done -> human comment -> re-queue -> done."""

    async def test_dispute_and_requeue(
        self, scheduler: ZoroScheduler, mock_provider: AsyncMock,
        db: ZoroDB, session_mgr: ZoroSessionManager,
    ) -> None:
        # Complete a ticket
        mock_provider.poll.return_value = [make_ticket("t1", project_id="proj1")]
        await scheduler.run_poll_cycle()
        await scheduler.on_session_ready("shopify")
        assert (await db.get_ticket("t1"))["status"] == "done"

        # Dispute
        handler = DisputeHandler()
        result = handler.analyze_dispute("This is not done, still broken", "Fix bug", 0)
        assert result.action == "requeue"

        # Re-queue and re-dispatch
        await db.upsert_ticket("t1", "Fix bug", "mine", "shopify", "queued")
        await db.increment_ticket_attempt("t1")
        mock_provider.poll.return_value = []

        # Clear seen tickets so scheduler picks it up from queue
        scheduler._seen_ticket_gids.discard("t1")
        await scheduler.run_poll_cycle()  # Will dequeue for idle shopify
        ticket = await db.get_ticket("t1")
        assert ticket["status"] == "in_progress"
        assert ticket["attempt_count"] == 1


class TestNudgeFlow:
    """Done -> 24h silence -> nudge posted."""

    async def test_nudge_after_threshold(self, db: ZoroDB) -> None:
        nudger = ReviewNudger(nudge_threshold_hours=24)
        completed_at = datetime.now(timezone.utc) - timedelta(hours=25)

        result = nudger.check_ticket(
            completed_at=completed_at,
            nudge_count=0,
            last_nudged_at=None,
            has_human_review=False,
            pr_url="https://github.com/org/repo/pull/42",
            reviewer_name="alice",
        )
        assert result.should_nudge is True
        assert "@alice" in result.message
        assert "pull/42" in result.message


class TestQueueOrdering:
    """3 tickets for busy session, dispatched FIFO on idle."""

    async def test_fifo_dequeue(
        self, scheduler: ZoroScheduler, mock_provider: AsyncMock,
        db: ZoroDB, session_mgr: ZoroSessionManager,
    ) -> None:
        # Make shopify busy
        s = session_mgr.get("shopify")
        s.transition(SessionState.BUSY, ticket_gid="t0")

        # Queue 3 tickets
        mock_provider.poll.return_value = [
            make_ticket("t1", name="First", project_id="proj1"),
            make_ticket("t2", name="Second", project_id="proj1"),
            make_ticket("t3", name="Third", project_id="proj1"),
        ]
        await scheduler.run_poll_cycle()

        # All queued
        for gid in ["t1", "t2", "t3"]:
            assert (await db.get_ticket(gid))["status"] == "queued"

        # Session becomes idle → first ticket dispatched
        s.transition(SessionState.IDLE)
        mock_provider.poll.return_value = []
        await scheduler.run_poll_cycle()

        t1 = await db.get_ticket("t1")
        assert t1["status"] == "in_progress"
        assert s.current_ticket_gid == "t1"

        # Complete t1 → t2 dispatched
        await scheduler.on_session_ready("shopify")
        t2 = await db.get_ticket("t2")
        assert t2["status"] == "in_progress"

        # Complete t2 → t3 dispatched
        await scheduler.on_session_ready("shopify")
        t3 = await db.get_ticket("t3")
        assert t3["status"] == "in_progress"


class TestMultiProviderRouting:
    """Asana + GitHub tickets routed to different sessions simultaneously."""

    async def test_multi_provider(self, db: ZoroDB) -> None:
        session_mgr = ZoroSessionManager()
        s1 = session_mgr.register("shopify")
        s1.transition(SessionState.IDLE)
        s2 = session_mgr.register("zenhive")
        s2.transition(SessionState.IDLE)

        asana_provider = AsyncMock()
        github_provider = AsyncMock()

        asana_provider.poll = AsyncMock(return_value=[
            make_ticket("at1", name="Asana ticket", project_id="asana_proj"),
        ])
        github_provider.poll = AsyncMock(return_value=[
            make_ticket("gh1", name="GitHub issue", project_id="org/repo"),
        ])

        scheduler = ZoroScheduler(
            db=db,
            session_mgr=session_mgr,
            providers={"asana": asana_provider, "github": github_provider},
            session_project_map={"shopify": ["asana_proj"], "zenhive": ["org/repo"]},
            session_providers={"shopify": "asana", "zenhive": "github"},
            iterm_mgr=AsyncMock(),
        )

        await scheduler.run_poll_cycle()

        at1 = await db.get_ticket("at1")
        gh1 = await db.get_ticket("gh1")
        assert at1["session_name"] == "shopify"
        assert at1["status"] == "in_progress"
        assert gh1["session_name"] == "zenhive"
        assert gh1["status"] == "in_progress"
