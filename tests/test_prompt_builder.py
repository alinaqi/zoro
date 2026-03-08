from __future__ import annotations

import pytest

from brain.prompt_builder import build_ticket_prompt


class TestBuildTicketPrompt:
    def test_full_prompt(self) -> None:
        prompt = build_ticket_prompt(
            ticket_name="Fix login bug",
            ticket_gid="t1",
            ticket_url="https://app.asana.com/0/proj/t1",
            priority="high",
            description="Users can't log in with SSO",
            comments_summary="PM: This is blocking customers.",
            extra_instructions="Always run existing tests first.",
        )
        assert "Fix login bug" in prompt
        assert "t1" in prompt
        assert "https://app.asana.com/0/proj/t1" in prompt
        assert "high" in prompt
        assert "Users can't log in with SSO" in prompt
        assert "PM: This is blocking customers." in prompt
        assert "Always run existing tests first." in prompt
        assert "READY FOR NEW TASKS" in prompt
        assert "claude-bootstrap" in prompt

    def test_missing_optional_fields(self) -> None:
        prompt = build_ticket_prompt(
            ticket_name="Fix bug",
            ticket_gid="t1",
            ticket_url="https://example.com/t1",
        )
        assert "Fix bug" in prompt
        assert "READY FOR NEW TASKS" in prompt
        assert "PRIORITY" not in prompt or "N/A" in prompt

    def test_dispute_context(self) -> None:
        prompt = build_ticket_prompt(
            ticket_name="Fix bug",
            ticket_gid="t1",
            ticket_url="https://example.com/t1",
            dispute_context="PM said: button still broken. Previous approach: changed CSS.",
        )
        assert "DISPUTE CONTEXT" in prompt
        assert "button still broken" in prompt
        assert "Previous approach" in prompt

    def test_reapproach_context(self) -> None:
        prompt = build_ticket_prompt(
            ticket_name="Fix bug",
            ticket_gid="t1",
            ticket_url="https://example.com/t1",
            reapproach_context="Previous attempt failed with timeout. Try a different caching strategy.",
        )
        assert "RE-APPROACH" in prompt
        assert "different caching strategy" in prompt

    def test_truncates_long_description(self) -> None:
        long_desc = "A" * 6000
        prompt = build_ticket_prompt(
            ticket_name="Fix bug",
            ticket_gid="t1",
            ticket_url="https://example.com/t1",
            description=long_desc,
        )
        assert len(prompt) < len(long_desc) + 1000
        assert "[truncated]" in prompt

    def test_formats_multiple_comments(self) -> None:
        comments = "PM (2026-03-06): Fix ASAP\nDev (2026-03-06): On it\nQA (2026-03-06): Verified"
        prompt = build_ticket_prompt(
            ticket_name="Fix bug",
            ticket_gid="t1",
            ticket_url="https://example.com/t1",
            comments_summary=comments,
        )
        assert "PM" in prompt
        assert "Dev" in prompt
        assert "QA" in prompt
