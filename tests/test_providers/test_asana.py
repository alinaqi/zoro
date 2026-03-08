from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from core.providers.asana import AsanaProvider
from core.providers.base import TicketCategory


@pytest.fixture
def provider() -> AsanaProvider:
    return AsanaProvider({
        "personal_access_token": "fake-token",
        "my_user_gid": "user123",
        "workspace_gid": "ws456",
    })


@pytest.fixture
def mock_tasks_response() -> list[dict]:
    return [
        {
            "gid": "t1",
            "name": "Fix login",
            "assignee": {"gid": "user123"},
            "followers": [{"gid": "user123"}],
            "permalink_url": "https://app.asana.com/0/proj1/t1",
            "memberships": [{"project": {"gid": "proj1"}}],
        },
        {
            "gid": "t2",
            "name": "Update docs",
            "assignee": {"gid": "other_user"},
            "followers": [{"gid": "user123"}, {"gid": "other_user"}],
            "permalink_url": "https://app.asana.com/0/proj1/t2",
            "memberships": [{"project": {"gid": "proj1"}}],
        },
        {
            "gid": "t3",
            "name": "New feature",
            "assignee": None,
            "followers": [],
            "permalink_url": "https://app.asana.com/0/proj1/t3",
            "memberships": [{"project": {"gid": "proj1"}}],
        },
    ]


class TestPoll:
    async def test_mine_category(self, provider: AsanaProvider, mock_tasks_response: list) -> None:
        with patch.object(provider, "_fetch_tasks", new_callable=AsyncMock, return_value=mock_tasks_response):
            tickets = await provider.poll(["proj1"])
        mine = [t for t in tickets if t.category == TicketCategory.MINE]
        assert len(mine) == 1
        assert mine[0].id == "t1"
        assert mine[0].name == "Fix login"

    async def test_watched_category(self, provider: AsanaProvider, mock_tasks_response: list) -> None:
        with patch.object(provider, "_fetch_tasks", new_callable=AsyncMock, return_value=mock_tasks_response):
            tickets = await provider.poll(["proj1"])
        watched = [t for t in tickets if t.category == TicketCategory.WATCHED]
        assert len(watched) == 1
        assert watched[0].id == "t2"

    async def test_waiting_category(self, provider: AsanaProvider, mock_tasks_response: list) -> None:
        with patch.object(provider, "_fetch_tasks", new_callable=AsyncMock, return_value=mock_tasks_response):
            tickets = await provider.poll(["proj1"])
        waiting = [t for t in tickets if t.category == TicketCategory.WAITING]
        assert len(waiting) == 1
        assert waiting[0].id == "t3"


class TestReadTicket:
    async def test_returns_detail(self, provider: AsanaProvider) -> None:
        task_data = {
            "gid": "t1",
            "name": "Fix login",
            "assignee": {"gid": "user123"},
            "followers": [{"gid": "user123"}],
            "permalink_url": "https://app.asana.com/0/proj1/t1",
            "memberships": [{"project": {"gid": "proj1"}}],
            "notes": "Users can't log in with SSO",
        }
        stories_data = [
            {"type": "comment", "created_by": {"name": "PM"}, "text": "Blocking!", "created_at": "2026-03-06T10:00:00.000Z", "resource_subtype": "comment_added"},
            {"type": "system", "text": "moved to In Progress", "created_at": "2026-03-06T11:00:00.000Z", "resource_subtype": "added_to_project"},
        ]
        with patch.object(provider, "_fetch_task", new_callable=AsyncMock, return_value=task_data), \
             patch.object(provider, "_fetch_stories", new_callable=AsyncMock, return_value=stories_data):
            detail = await provider.read_ticket("t1")
        assert detail.id == "t1"
        assert detail.description == "Users can't log in with SSO"
        assert len(detail.comments) == 1
        assert detail.comments[0].author == "PM"


class TestPostComment:
    async def test_posts_comment(self, provider: AsanaProvider) -> None:
        with patch.object(provider, "_post_story", new_callable=AsyncMock) as mock_post:
            await provider.post_comment("t1", "Done!")
        mock_post.assert_called_once_with("t1", "Done!")


class TestGetAssignee:
    async def test_returns_assignee(self, provider: AsanaProvider) -> None:
        task_data = {"assignee": {"gid": "user123"}}
        with patch.object(provider, "_fetch_task", new_callable=AsyncMock, return_value=task_data):
            result = await provider.get_assignee("t1")
        assert result == "user123"

    async def test_returns_none_when_unassigned(self, provider: AsanaProvider) -> None:
        task_data = {"assignee": None}
        with patch.object(provider, "_fetch_task", new_callable=AsyncMock, return_value=task_data):
            result = await provider.get_assignee("t1")
        assert result is None


class TestErrorHandling:
    async def test_handles_401(self, provider: AsanaProvider) -> None:
        with patch.object(provider, "_fetch_tasks", new_callable=AsyncMock, side_effect=PermissionError("401 Unauthorized")):
            with pytest.raises(PermissionError):
                await provider.poll(["proj1"])

    async def test_handles_404(self, provider: AsanaProvider) -> None:
        with patch.object(provider, "_fetch_task", new_callable=AsyncMock, side_effect=LookupError("404 Not Found")):
            with pytest.raises(LookupError):
                await provider.read_ticket("nonexistent")
