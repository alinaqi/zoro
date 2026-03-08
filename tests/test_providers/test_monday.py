from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from core.providers.monday import MondayProvider
from core.providers.base import TicketCategory


@pytest.fixture
def provider() -> MondayProvider:
    return MondayProvider({"api_token": "fake-token", "my_user_id": "user123"})


@pytest.fixture
def mock_items_response() -> list[dict]:
    return [
        {
            "id": "m1",
            "name": "Fix dashboard",
            "column_values": [{"id": "person", "value": '{"personsAndTeams":[{"id":"user123"}]}'}],
            "subscribers": [{"id": "user123"}],
            "board": {"id": "board1"},
            "updates": [],
        },
        {
            "id": "m2",
            "name": "Refactor API",
            "column_values": [{"id": "person", "value": '{"personsAndTeams":[{"id":"other"}]}'}],
            "subscribers": [{"id": "user123"}, {"id": "other"}],
            "board": {"id": "board1"},
            "updates": [],
        },
        {
            "id": "m3",
            "name": "New widget",
            "column_values": [{"id": "person", "value": None}],
            "subscribers": [],
            "board": {"id": "board1"},
            "updates": [],
        },
    ]


class TestPoll:
    async def test_mine_category(self, provider: MondayProvider, mock_items_response: list) -> None:
        with patch.object(provider, "_fetch_items", new_callable=AsyncMock, return_value=mock_items_response):
            tickets = await provider.poll(["board1"])
        mine = [t for t in tickets if t.category == TicketCategory.MINE]
        assert len(mine) == 1
        assert mine[0].id == "m1"

    async def test_watched_category(self, provider: MondayProvider, mock_items_response: list) -> None:
        with patch.object(provider, "_fetch_items", new_callable=AsyncMock, return_value=mock_items_response):
            tickets = await provider.poll(["board1"])
        watched = [t for t in tickets if t.category == TicketCategory.WATCHED]
        assert len(watched) == 1
        assert watched[0].id == "m2"

    async def test_waiting_category(self, provider: MondayProvider, mock_items_response: list) -> None:
        with patch.object(provider, "_fetch_items", new_callable=AsyncMock, return_value=mock_items_response):
            tickets = await provider.poll(["board1"])
        waiting = [t for t in tickets if t.category == TicketCategory.WAITING]
        assert len(waiting) == 1
        assert waiting[0].id == "m3"


class TestReadTicket:
    async def test_returns_detail(self, provider: MondayProvider) -> None:
        item_data = {
            "id": "m1",
            "name": "Fix dashboard",
            "column_values": [{"id": "person", "value": '{"personsAndTeams":[{"id":"user123"}]}'}],
            "subscribers": [{"id": "user123"}],
            "board": {"id": "board1"},
            "updates": [
                {"creator": {"name": "PM"}, "body": "Please fix ASAP", "created_at": "2026-03-06T10:00:00Z"},
            ],
        }
        with patch.object(provider, "_fetch_item", new_callable=AsyncMock, return_value=item_data):
            detail = await provider.read_ticket("m1")
        assert detail.id == "m1"
        assert len(detail.comments) == 1
        assert detail.comments[0].author == "PM"


class TestPostComment:
    async def test_posts_update(self, provider: MondayProvider) -> None:
        with patch.object(provider, "_create_update", new_callable=AsyncMock) as mock:
            await provider.post_comment("m1", "Done!")
        mock.assert_called_once_with("m1", "Done!")


class TestGetAssignee:
    async def test_returns_assignee(self, provider: MondayProvider) -> None:
        item_data = {"column_values": [{"id": "person", "value": '{"personsAndTeams":[{"id":"user123"}]}'}]}
        with patch.object(provider, "_fetch_item", new_callable=AsyncMock, return_value=item_data):
            result = await provider.get_assignee("m1")
        assert result == "user123"

    async def test_returns_none_when_unassigned(self, provider: MondayProvider) -> None:
        item_data = {"column_values": [{"id": "person", "value": None}]}
        with patch.object(provider, "_fetch_item", new_callable=AsyncMock, return_value=item_data):
            result = await provider.get_assignee("m1")
        assert result is None
