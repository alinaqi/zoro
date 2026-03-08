from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any


class SessionState(Enum):
    UNKNOWN = "unknown"
    IDLE = "idle"
    BUSY = "busy"
    ERROR_LOOP = "error_loop"
    UNREACHABLE = "unreachable"
    PAUSED = "paused"


# Valid state transitions: from_state -> set of allowed to_states
VALID_TRANSITIONS: dict[SessionState, set[SessionState]] = {
    SessionState.UNKNOWN: {SessionState.IDLE, SessionState.BUSY, SessionState.UNREACHABLE},
    SessionState.IDLE: {SessionState.BUSY, SessionState.UNREACHABLE, SessionState.PAUSED},
    SessionState.BUSY: {SessionState.IDLE, SessionState.ERROR_LOOP, SessionState.UNREACHABLE},
    SessionState.ERROR_LOOP: {SessionState.IDLE, SessionState.BUSY, SessionState.UNREACHABLE},
    SessionState.UNREACHABLE: {SessionState.IDLE, SessionState.UNKNOWN},
    SessionState.PAUSED: {SessionState.IDLE},
}


class InvalidTransitionError(Exception):
    pass


class ZoroSession:
    def __init__(self, name: str, state: SessionState = SessionState.UNKNOWN) -> None:
        self.name = name
        self.state = state
        self.current_ticket_gid: str | None = None
        self.last_ready_at: datetime | None = None
        self.busy_since: datetime | None = None
        self.buffer: list[str] = []

    def transition(self, to: SessionState, ticket_gid: str | None = None) -> None:
        if to not in VALID_TRANSITIONS.get(self.state, set()):
            raise InvalidTransitionError(
                f"Cannot transition from {self.state.value} to {to.value}"
            )
        self.state = to
        if to == SessionState.IDLE:
            self.current_ticket_gid = None
            self.last_ready_at = datetime.now(timezone.utc)
            self.busy_since = None
        elif to == SessionState.BUSY:
            self.current_ticket_gid = ticket_gid
            self.busy_since = datetime.now(timezone.utc)

    def is_available(self) -> bool:
        return self.state == SessionState.IDLE

    def append_buffer(self, lines: list[str], max_lines: int = 500) -> None:
        self.buffer.extend(lines)
        if len(self.buffer) > max_lines:
            self.buffer = self.buffer[-max_lines:]

    def get_buffer(self, n: int = 500) -> list[str]:
        return self.buffer[-n:]

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "state": self.state.value,
            "current_ticket_gid": self.current_ticket_gid,
            "last_ready_at": self.last_ready_at.isoformat() if self.last_ready_at else None,
            "is_available": self.is_available(),
        }


class ZoroSessionManager:
    def __init__(self) -> None:
        self._sessions: dict[str, ZoroSession] = {}

    def register(self, name: str) -> ZoroSession:
        session = ZoroSession(name=name)
        self._sessions[name] = session
        return session

    def get(self, name: str) -> ZoroSession | None:
        return self._sessions.get(name)

    def get_all(self) -> list[ZoroSession]:
        return list(self._sessions.values())

    def get_all_states(self) -> dict[str, SessionState]:
        return {name: s.state for name, s in self._sessions.items()}

    def get_idle_sessions(self) -> list[ZoroSession]:
        return [s for s in self._sessions.values() if s.is_available()]
