from __future__ import annotations

import pytest

from brain.router import RouteResult, TicketRouter
from core.providers.base import Ticket, TicketCategory


@pytest.fixture
def session_map() -> dict[str, list[str]]:
    return {
        "shopify": ["proj1", "proj2"],
        "zenloop": ["proj3"],
        "zenhive": ["org/zenhive"],
    }


@pytest.fixture
def session_providers() -> dict[str, str]:
    return {
        "shopify": "asana",
        "zenloop": "asana",
        "zenhive": "github",
    }


@pytest.fixture
def router(session_map: dict, session_providers: dict) -> TicketRouter:
    return TicketRouter(session_map, session_providers)


class TestRouting:
    def test_routes_to_matching_session(self, router: TicketRouter) -> None:
        ticket = Ticket(id="t1", name="Fix", category=TicketCategory.MINE, project_id="proj1", assignee="u1", url="")
        result = router.route(ticket, provider_name="asana")
        assert result.session_name == "shopify"
        assert result.routable is True

    def test_unroutable_ticket(self, router: TicketRouter) -> None:
        ticket = Ticket(id="t1", name="Fix", category=TicketCategory.MINE, project_id="unknown_proj", assignee="u1", url="")
        result = router.route(ticket, provider_name="asana")
        assert result.routable is False
        assert result.session_name is None

    def test_ambiguous_match_first_wins(self, router: TicketRouter) -> None:
        router2 = TicketRouter(
            {"shopify": ["proj1"], "zenloop": ["proj1"]},
            {"shopify": "asana", "zenloop": "asana"},
        )
        ticket = Ticket(id="t1", name="Fix", category=TicketCategory.MINE, project_id="proj1", assignee="u1", url="")
        result = router2.route(ticket, provider_name="asana")
        assert result.routable is True
        assert result.session_name is not None
        assert result.note is not None and "ambiguous" in result.note.lower()

    def test_cross_provider_blocked(self, router: TicketRouter) -> None:
        ticket = Ticket(id="t1", name="Fix", category=TicketCategory.MINE, project_id="proj1", assignee="u1", url="")
        result = router.route(ticket, provider_name="github")
        assert result.routable is False

    def test_github_repo_routing(self, router: TicketRouter) -> None:
        ticket = Ticket(id="org/zenhive#1", name="Issue", category=TicketCategory.MINE, project_id="org/zenhive", assignee="u1", url="")
        result = router.route(ticket, provider_name="github")
        assert result.session_name == "zenhive"
        assert result.routable is True
