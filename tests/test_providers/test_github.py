from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from core.providers.github import GitHubProvider
from core.providers.base import TicketCategory


@pytest.fixture
def provider() -> GitHubProvider:
    return GitHubProvider({"token": "ghp_fake", "username": "myuser"})


@pytest.fixture
def mock_issues_response() -> list[dict]:
    return [
        {
            "number": 1,
            "title": "Fix crash",
            "assignee": {"login": "myuser"},
            "html_url": "https://github.com/org/repo/issues/1",
            "repository_url": "https://api.github.com/repos/org/repo",
            "body": "App crashes on startup",
            "user": {"login": "pm_user"},
        },
        {
            "number": 2,
            "title": "Add tests",
            "assignee": {"login": "other_user"},
            "html_url": "https://github.com/org/repo/issues/2",
            "repository_url": "https://api.github.com/repos/org/repo",
            "body": "Need more tests",
            "user": {"login": "pm_user"},
        },
        {
            "number": 3,
            "title": "New endpoint",
            "assignee": None,
            "html_url": "https://github.com/org/repo/issues/3",
            "repository_url": "https://api.github.com/repos/org/repo",
            "body": "Add /api/v2/users",
            "user": {"login": "pm_user"},
        },
    ]


@pytest.fixture
def mock_subscriptions() -> set[int]:
    return {2}  # subscribed to issue 2


class TestPoll:
    async def test_mine_category(self, provider: GitHubProvider, mock_issues_response: list, mock_subscriptions: set) -> None:
        with patch.object(provider, "_fetch_issues", new_callable=AsyncMock, return_value=mock_issues_response), \
             patch.object(provider, "_get_subscribed_issues", new_callable=AsyncMock, return_value=mock_subscriptions):
            tickets = await provider.poll(["org/repo"])
        mine = [t for t in tickets if t.category == TicketCategory.MINE]
        assert len(mine) == 1
        assert mine[0].id == "org/repo#1"

    async def test_watched_category(self, provider: GitHubProvider, mock_issues_response: list, mock_subscriptions: set) -> None:
        with patch.object(provider, "_fetch_issues", new_callable=AsyncMock, return_value=mock_issues_response), \
             patch.object(provider, "_get_subscribed_issues", new_callable=AsyncMock, return_value=mock_subscriptions):
            tickets = await provider.poll(["org/repo"])
        watched = [t for t in tickets if t.category == TicketCategory.WATCHED]
        assert len(watched) == 1
        assert watched[0].id == "org/repo#2"

    async def test_waiting_category(self, provider: GitHubProvider, mock_issues_response: list, mock_subscriptions: set) -> None:
        with patch.object(provider, "_fetch_issues", new_callable=AsyncMock, return_value=mock_issues_response), \
             patch.object(provider, "_get_subscribed_issues", new_callable=AsyncMock, return_value=mock_subscriptions):
            tickets = await provider.poll(["org/repo"])
        waiting = [t for t in tickets if t.category == TicketCategory.WAITING]
        assert len(waiting) == 1
        assert waiting[0].id == "org/repo#3"


class TestReadTicket:
    async def test_returns_detail(self, provider: GitHubProvider) -> None:
        issue_data = {
            "number": 1,
            "title": "Fix crash",
            "assignee": {"login": "myuser"},
            "html_url": "https://github.com/org/repo/issues/1",
            "repository_url": "https://api.github.com/repos/org/repo",
            "body": "App crashes on startup",
            "user": {"login": "pm_user"},
        }
        comments_data = [
            {"user": {"login": "pm_user"}, "body": "This is urgent", "created_at": "2026-03-06T10:00:00Z"},
        ]
        with patch.object(provider, "_fetch_issue", new_callable=AsyncMock, return_value=issue_data), \
             patch.object(provider, "_fetch_comments", new_callable=AsyncMock, return_value=comments_data):
            detail = await provider.read_ticket("org/repo#1")
        assert detail.id == "org/repo#1"
        assert detail.description == "App crashes on startup"
        assert len(detail.comments) == 1
        assert detail.comments[0].author == "pm_user"


class TestPostComment:
    async def test_posts_comment(self, provider: GitHubProvider) -> None:
        with patch.object(provider, "_post_issue_comment", new_callable=AsyncMock) as mock:
            await provider.post_comment("org/repo#1", "Fixed!")
        mock.assert_called_once_with("org", "repo", 1, "Fixed!")


class TestGetAssignee:
    async def test_returns_assignee(self, provider: GitHubProvider) -> None:
        issue_data = {"assignee": {"login": "myuser"}}
        with patch.object(provider, "_fetch_issue", new_callable=AsyncMock, return_value=issue_data):
            result = await provider.get_assignee("org/repo#1")
        assert result == "myuser"

    async def test_returns_none_when_unassigned(self, provider: GitHubProvider) -> None:
        issue_data = {"assignee": None}
        with patch.object(provider, "_fetch_issue", new_callable=AsyncMock, return_value=issue_data):
            result = await provider.get_assignee("org/repo#1")
        assert result is None
