from __future__ import annotations

from datetime import datetime, timezone

from core.providers.base import TicketComment
from brain.dispute import DisputeHandler


class TestAnalyzeDispute:
    def test_rejection_requeues(self) -> None:
        handler = DisputeHandler()
        result = handler.analyze_dispute("This is not done, button still broken", "Fix button", 0)
        assert result.action == "requeue"

    def test_unclear_comment_clarifies(self) -> None:
        handler = DisputeHandler()
        result = handler.analyze_dispute("Thanks for looking into this", "Fix button", 0)
        assert result.action == "clarify"

    def test_max_attempts_escalates(self) -> None:
        handler = DisputeHandler()
        result = handler.analyze_dispute("not done", "Fix button", 2)
        assert result.action == "escalate"

    def test_second_attempt_still_requeues(self) -> None:
        handler = DisputeHandler()
        result = handler.analyze_dispute("still broken", "Fix button", 1)
        assert result.action == "requeue"


class TestHumanCommentDetection:
    def test_finds_human_comment_after_completion(self) -> None:
        handler = DisputeHandler()
        comments = [
            TicketComment(author="Bot", text="PR created", created_at=datetime.now(timezone.utc), is_bot=True),
            TicketComment(author="PM", text="Not done", created_at=datetime.now(timezone.utc), is_bot=False),
        ]
        result = handler.is_human_comment_after_completion(comments, 0)
        assert result is not None
        assert result.author == "PM"

    def test_no_human_comment(self) -> None:
        handler = DisputeHandler()
        comments = [
            TicketComment(author="Bot", text="PR created", created_at=datetime.now(timezone.utc), is_bot=True),
            TicketComment(author="Bot", text="Tests passed", created_at=datetime.now(timezone.utc), is_bot=True),
        ]
        result = handler.is_human_comment_after_completion(comments, 0)
        assert result is None


class TestDisputeContext:
    def test_builds_context_string(self) -> None:
        handler = DisputeHandler()
        ctx = handler.build_dispute_context("button still broken", "Changed CSS margin")
        assert "button still broken" in ctx
        assert "Changed CSS margin" in ctx
        assert "DISPUTE CONTEXT" in ctx
