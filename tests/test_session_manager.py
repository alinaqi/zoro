from __future__ import annotations

import pytest

from core.session_manager import (
    InvalidTransitionError,
    SessionState,
    ZoroSession,
    ZoroSessionManager,
)


class TestSessionState:
    def test_idle_to_busy(self) -> None:
        s = ZoroSession(name="shopify", state=SessionState.IDLE)
        s.transition(SessionState.BUSY, ticket_gid="t1")
        assert s.state == SessionState.BUSY
        assert s.current_ticket_gid == "t1"

    def test_busy_to_idle(self) -> None:
        s = ZoroSession(name="shopify", state=SessionState.BUSY)
        s.current_ticket_gid = "t1"
        s.transition(SessionState.IDLE)
        assert s.state == SessionState.IDLE
        assert s.current_ticket_gid is None
        assert s.last_ready_at is not None

    def test_busy_to_error_loop(self) -> None:
        s = ZoroSession(name="shopify", state=SessionState.BUSY)
        s.current_ticket_gid = "t1"
        s.transition(SessionState.ERROR_LOOP)
        assert s.state == SessionState.ERROR_LOOP
        assert s.current_ticket_gid == "t1"

    def test_error_loop_to_idle(self) -> None:
        s = ZoroSession(name="shopify", state=SessionState.ERROR_LOOP)
        s.transition(SessionState.IDLE)
        assert s.state == SessionState.IDLE

    def test_error_loop_to_busy(self) -> None:
        s = ZoroSession(name="shopify", state=SessionState.ERROR_LOOP)
        s.current_ticket_gid = "t1"
        s.transition(SessionState.BUSY, ticket_gid="t1")
        assert s.state == SessionState.BUSY

    def test_invalid_transition(self) -> None:
        s = ZoroSession(name="shopify", state=SessionState.UNREACHABLE)
        with pytest.raises(InvalidTransitionError):
            s.transition(SessionState.BUSY)

    def test_is_available(self) -> None:
        s = ZoroSession(name="shopify", state=SessionState.IDLE)
        assert s.is_available() is True
        s.transition(SessionState.BUSY, ticket_gid="t1")
        assert s.is_available() is False

    def test_unknown_to_idle(self) -> None:
        s = ZoroSession(name="shopify", state=SessionState.UNKNOWN)
        s.transition(SessionState.IDLE)
        assert s.state == SessionState.IDLE

    def test_paused_state(self) -> None:
        s = ZoroSession(name="shopify", state=SessionState.IDLE)
        s.transition(SessionState.PAUSED)
        assert s.state == SessionState.PAUSED
        assert s.is_available() is False
        s.transition(SessionState.IDLE)
        assert s.is_available() is True


class TestZoroSessionManager:
    def test_register_and_get(self) -> None:
        mgr = ZoroSessionManager()
        mgr.register("shopify")
        session = mgr.get("shopify")
        assert session is not None
        assert session.name == "shopify"

    def test_get_nonexistent(self) -> None:
        mgr = ZoroSessionManager()
        assert mgr.get("nonexistent") is None

    def test_get_all(self) -> None:
        mgr = ZoroSessionManager()
        mgr.register("shopify")
        mgr.register("zenloop")
        all_sessions = mgr.get_all()
        assert len(all_sessions) == 2

    def test_get_all_states(self) -> None:
        mgr = ZoroSessionManager()
        mgr.register("shopify")
        mgr.register("zenloop")
        states = mgr.get_all_states()
        assert states == {"shopify": SessionState.UNKNOWN, "zenloop": SessionState.UNKNOWN}

    def test_get_idle_sessions(self) -> None:
        mgr = ZoroSessionManager()
        mgr.register("shopify")
        mgr.register("zenloop")
        s1 = mgr.get("shopify")
        assert s1 is not None
        s1.transition(SessionState.IDLE)
        idle = mgr.get_idle_sessions()
        assert len(idle) == 1
        assert idle[0].name == "shopify"
