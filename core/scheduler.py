from __future__ import annotations

import json
from typing import Any

from brain.prompt_builder import build_ticket_prompt
from brain.reviewer import ErrorLoopDetector
from brain.router import TicketRouter
from core.database import ZoroDB
from core.providers.base import Ticket, TicketCategory
from core.session_manager import SessionState, ZoroSessionManager


class ZoroScheduler:
    def __init__(
        self,
        db: ZoroDB,
        session_mgr: ZoroSessionManager,
        providers: dict[str, Any],
        session_project_map: dict[str, list[str]],
        session_providers: dict[str, str],
        iterm_mgr: Any,
    ) -> None:
        self._db = db
        self._session_mgr = session_mgr
        self._providers = providers
        self._router = TicketRouter(session_project_map, session_providers)
        self._session_providers = session_providers
        self._iterm_mgr = iterm_mgr
        self._error_detector = ErrorLoopDetector()
        self._seen_ticket_gids: set[str] = set()

    async def run_poll_cycle(self) -> None:
        """Execute one full poll cycle: poll providers, route, dispatch, check errors."""
        # 1. Poll all providers for tickets
        new_tickets: list[tuple[str, Ticket]] = []
        for provider_name, provider in self._providers.items():
            project_ids = []
            for session_name, sp in self._session_providers.items():
                if sp == provider_name:
                    map_ids = self._router._map.get(session_name, [])
                    project_ids.extend(map_ids)
            if project_ids:
                tickets = await provider.poll(project_ids)
                for ticket in tickets:
                    new_tickets.append((provider_name, ticket))

        # 2. Route and store new tickets
        for provider_name, ticket in new_tickets:
            if ticket.id in self._seen_ticket_gids:
                continue

            route_result = self._router.route(ticket, provider_name)
            if not route_result.routable or not route_result.session_name:
                continue

            session_name = route_result.session_name
            session = self._session_mgr.get(session_name)
            if not session:
                continue

            # Only process MINE tickets for execution
            if ticket.category == TicketCategory.MINE:
                if session.is_available():
                    await self._dispatch_ticket(ticket, session_name)
                else:
                    await self._db.upsert_ticket(
                        ticket.id, ticket.name, ticket.category.value,
                        session_name, "queued"
                    )
                    await self._db.log_event(
                        ticket.id, session_name, "routed",
                        json.dumps({"note": route_result.note or ""})
                    )
            self._seen_ticket_gids.add(ticket.id)

        # 3. Dequeue tickets for idle sessions
        await self._dequeue_for_idle_sessions()

    async def _dispatch_ticket(self, ticket: Ticket, session_name: str) -> None:
        """Send a ticket to a session for execution."""
        session = self._session_mgr.get(session_name)
        if not session:
            return

        # Update DB
        await self._db.upsert_ticket(
            ticket.id, ticket.name, ticket.category.value,
            session_name, "in_progress"
        )
        await self._db.log_event(
            ticket.id, session_name, "routed",
            json.dumps({"action": "dispatched"})
        )
        await self._db.log_event(ticket.id, session_name, "started", "{}")

        # Update session state
        session.transition(SessionState.BUSY, ticket_gid=ticket.id)

        # Build and send prompt (only if iTerm is connected)
        if self._iterm_mgr is not None:
            prompt = build_ticket_prompt(
                ticket_name=ticket.name,
                ticket_gid=ticket.id,
                ticket_url=ticket.url,
            )
            await self._iterm_mgr.send_text(session_name, prompt)

    async def _dequeue_for_idle_sessions(self) -> None:
        """Check for idle sessions and dispatch queued tickets to them."""
        idle_sessions = self._session_mgr.get_idle_sessions()
        for session in idle_sessions:
            # Find queued tickets for this session
            queued = await self._db.get_tickets_by_session(session.name)
            queued = [t for t in queued if t["status"] == "queued"]
            if not queued:
                continue

            # Dispatch first queued ticket
            ticket_data = queued[0]
            ticket = Ticket(
                id=ticket_data["gid"],
                name=ticket_data["name"],
                category=TicketCategory(ticket_data["category"]),
                project_id="",
                assignee=None,
                url="",
            )
            await self._dispatch_ticket(ticket, session.name)

    async def on_session_ready(self, session_name: str) -> None:
        """Called when a session outputs READY FOR NEW TASKS."""
        session = self._session_mgr.get(session_name)
        if not session:
            return

        # Mark current ticket as done
        if session.current_ticket_gid:
            ticket = await self._db.get_ticket(session.current_ticket_gid)
            if ticket and ticket["status"] == "in_progress":
                await self._db.upsert_ticket(
                    ticket["gid"], ticket["name"], ticket["category"],
                    session_name, "done"
                )
                await self._db.log_event(
                    ticket["gid"], session_name, "done", "{}"
                )

        # Transition to idle
        if session.state == SessionState.BUSY:
            session.transition(SessionState.IDLE)

        # Try to dequeue next ticket
        await self._dequeue_for_idle_sessions()
