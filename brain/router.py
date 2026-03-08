from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from core.providers.base import Ticket


@dataclass
class RouteResult:
    routable: bool
    session_name: str | None = None
    note: str | None = None


class TicketRouter:
    def __init__(
        self,
        session_project_map: dict[str, list[str]],
        session_providers: dict[str, str],
    ) -> None:
        self._map = session_project_map
        self._providers = session_providers

    def route(self, ticket: Ticket, provider_name: str) -> RouteResult:
        matches: list[str] = []
        for session_name, project_ids in self._map.items():
            if self._providers.get(session_name) != provider_name:
                continue
            if ticket.project_id in project_ids:
                matches.append(session_name)

        if not matches:
            return RouteResult(
                routable=False,
                note=f"No session mapped to project '{ticket.project_id}' for provider '{provider_name}'",
            )

        if len(matches) == 1:
            return RouteResult(routable=True, session_name=matches[0])

        return RouteResult(
            routable=True,
            session_name=matches[0],
            note=f"Ambiguous match: ticket in projects mapped to {matches}. Assigned to first match.",
        )
