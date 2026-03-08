from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from core.providers.base import TicketComment

MAX_DISPUTE_ATTEMPTS = 2


@dataclass
class DisputeResult:
    action: str  # "requeue" | "clarify" | "escalate"
    message: str


class DisputeHandler:
    def analyze_dispute(
        self,
        human_comment: str,
        ticket_name: str,
        attempt_count: int,
    ) -> DisputeResult:
        """Decide how to handle a dispute on a completed ticket.

        In production, this will call the Claude brain for analysis.
        For now, use simple heuristics.
        """
        if attempt_count >= MAX_DISPUTE_ATTEMPTS:
            return DisputeResult(
                action="escalate",
                message=f"Ticket '{ticket_name}' has been disputed {attempt_count} times. "
                "Escalating to human review with full analysis.",
            )

        # Simple heuristic: if the comment contains rejection keywords, requeue
        rejection_keywords = [
            "not done", "not working", "still broken", "incomplete",
            "doesn't work", "bug still", "issue remains", "not fixed",
        ]
        comment_lower = human_comment.lower()
        is_rejection = any(kw in comment_lower for kw in rejection_keywords)

        if is_rejection:
            return DisputeResult(
                action="requeue",
                message=f"Dispute detected: PM indicated work is incomplete. "
                f"Re-queuing with dispute context (attempt {attempt_count + 1}).",
            )

        return DisputeResult(
            action="clarify",
            message="The comment doesn't clearly indicate incomplete work. "
            "Posting a clarification question.",
        )

    def is_human_comment_after_completion(
        self,
        comments: list[TicketComment],
        completion_comment_index: int,
    ) -> TicketComment | None:
        """Find the first human (non-bot) comment after the completion comment."""
        for comment in comments[completion_comment_index + 1:]:
            if not comment.is_bot:
                return comment
        return None

    def build_dispute_context(self, human_comment: str, previous_approach: str) -> str:
        return (
            f"DISPUTE CONTEXT: PM said \"{human_comment}\". "
            f"Previous approach: {previous_approach}. "
            "Address this specifically."
        )
