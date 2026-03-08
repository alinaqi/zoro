from __future__ import annotations

from datetime import datetime, timezone

import pytest

from core.providers.base import (
    Ticket,
    TicketCategory,
    TicketComment,
    TicketDetail,
    TicketProvider,
    ProviderFactory,
)


class TestTicketModels:
    def test_ticket_fields(self) -> None:
        t = Ticket(
            id="t1",
            name="Fix bug",
            category=TicketCategory.MINE,
            project_id="12345",
            assignee="user1",
            url="https://example.com/t1",
        )
        assert t.id == "t1"
        assert t.name == "Fix bug"
        assert t.category == TicketCategory.MINE
        assert t.project_id == "12345"
        assert t.assignee == "user1"
        assert t.url == "https://example.com/t1"

    def test_ticket_detail_extends_ticket(self) -> None:
        td = TicketDetail(
            id="t1",
            name="Fix bug",
            category=TicketCategory.MINE,
            project_id="12345",
            assignee="user1",
            url="https://example.com/t1",
            description="Something is broken",
            comments=[],
            metadata={"priority": "high"},
        )
        assert td.description == "Something is broken"
        assert td.comments == []
        assert td.metadata == {"priority": "high"}
        # Still has Ticket fields
        assert td.id == "t1"
        assert td.name == "Fix bug"

    def test_ticket_comment_fields(self) -> None:
        now = datetime.now(timezone.utc)
        tc = TicketComment(
            author="PM",
            text="Please fix ASAP",
            created_at=now,
            is_bot=False,
        )
        assert tc.author == "PM"
        assert tc.text == "Please fix ASAP"
        assert tc.created_at == now
        assert tc.is_bot is False

    def test_ticket_category_enum(self) -> None:
        assert TicketCategory.MINE.value == "mine"
        assert TicketCategory.WATCHED.value == "watched"
        assert TicketCategory.WAITING.value == "waiting"


class TestTicketProvider:
    def test_protocol_is_runtime_checkable(self) -> None:
        class FakeProvider:
            async def poll(self) -> list[Ticket]:
                return []

            async def read_ticket(self, ticket_id: str) -> TicketDetail:
                raise NotImplementedError

            async def post_comment(self, ticket_id: str, message: str) -> None:
                pass

            async def get_assignee(self, ticket_id: str) -> str | None:
                return None

        provider = FakeProvider()
        assert isinstance(provider, TicketProvider)

    def test_non_conforming_class_fails_check(self) -> None:
        class BadProvider:
            pass

        assert not isinstance(BadProvider(), TicketProvider)


class TestProviderFactory:
    def test_create_asana(self) -> None:
        provider = ProviderFactory.create("asana", {"personal_access_token": "x", "my_user_gid": "1", "workspace_gid": "2"})
        assert provider is not None
        assert isinstance(provider, TicketProvider)

    def test_create_monday(self) -> None:
        provider = ProviderFactory.create("monday", {"api_token": "x", "my_user_id": "1"})
        assert provider is not None
        assert isinstance(provider, TicketProvider)

    def test_create_github(self) -> None:
        provider = ProviderFactory.create("github", {"token": "x", "username": "user"})
        assert provider is not None
        assert isinstance(provider, TicketProvider)

    def test_create_unknown_raises(self) -> None:
        with pytest.raises(ValueError, match="Unknown provider"):
            ProviderFactory.create("jira", {})
