from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Protocol, runtime_checkable


class TicketCategory(Enum):
    MINE = "mine"
    WATCHED = "watched"
    WAITING = "waiting"


@dataclass
class Ticket:
    id: str
    name: str
    category: TicketCategory
    project_id: str
    assignee: str | None
    url: str


@dataclass
class TicketComment:
    author: str
    text: str
    created_at: datetime
    is_bot: bool


@dataclass
class TicketDetail(Ticket):
    description: str = ""
    comments: list[TicketComment] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)


@runtime_checkable
class TicketProvider(Protocol):
    async def poll(self) -> list[Ticket]: ...

    async def read_ticket(self, ticket_id: str) -> TicketDetail: ...

    async def post_comment(self, ticket_id: str, message: str) -> None: ...

    async def get_assignee(self, ticket_id: str) -> str | None: ...


class ProviderFactory:
    @staticmethod
    def create(name: str, settings: dict[str, str]) -> TicketProvider:
        if name == "asana":
            from core.providers.asana import AsanaProvider

            return AsanaProvider(settings)
        elif name == "monday":
            from core.providers.monday import MondayProvider

            return MondayProvider(settings)
        elif name == "github":
            from core.providers.github import GitHubProvider

            return GitHubProvider(settings)
        else:
            raise ValueError(f"Unknown provider: '{name}'")
