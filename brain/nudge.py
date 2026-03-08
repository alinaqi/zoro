from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

DEFAULT_NUDGE_THRESHOLD_HOURS = 24
DEFAULT_ESCALATE_THRESHOLD_HOURS = 48
DEFAULT_MAX_NUDGES = 2


@dataclass
class NudgeResult:
    should_nudge: bool
    nudge_count: int = 0
    message: str = ""
    is_overdue: bool = False


class ReviewNudger:
    def __init__(
        self,
        nudge_threshold_hours: int = DEFAULT_NUDGE_THRESHOLD_HOURS,
        escalate_threshold_hours: int = DEFAULT_ESCALATE_THRESHOLD_HOURS,
        max_nudges: int = DEFAULT_MAX_NUDGES,
    ) -> None:
        self._nudge_hours = nudge_threshold_hours
        self._escalate_hours = escalate_threshold_hours
        self._max_nudges = max_nudges

    def check_ticket(
        self,
        completed_at: datetime,
        nudge_count: int,
        last_nudged_at: datetime | None,
        has_human_review: bool,
        pr_url: str | None = None,
        reviewer_name: str | None = None,
    ) -> NudgeResult:
        """Determine if a completed ticket needs a review nudge."""
        if has_human_review:
            return NudgeResult(should_nudge=False)

        now = datetime.now(timezone.utc)
        since_completion = now - completed_at

        # Already at max nudges -> flag as overdue
        if nudge_count >= self._max_nudges:
            return NudgeResult(
                should_nudge=False,
                nudge_count=nudge_count,
                is_overdue=True,
                message="REVIEW OVERDUE — max nudges sent, no human review received.",
            )

        # Determine threshold based on nudge count
        if nudge_count == 0:
            threshold = timedelta(hours=self._nudge_hours)
        else:
            threshold = timedelta(hours=self._escalate_hours)

        # Check from last nudge or completion
        reference_time = last_nudged_at or completed_at
        since_reference = now - reference_time

        if since_reference < threshold:
            return NudgeResult(should_nudge=False, nudge_count=nudge_count)

        # Build nudge message
        reviewer = reviewer_name or "team"
        urgency = "Friendly reminder" if nudge_count == 0 else "Follow-up"
        pr_info = f"\nPR: {pr_url}" if pr_url else ""

        message = (
            f"{urgency}: This ticket was completed on "
            f"{completed_at.strftime('%Y-%m-%d')}.{pr_info}\n"
            f"No review has been recorded yet.\n"
            f"@{reviewer} — could you review and confirm this is resolved "
            f"or flag if anything is still open?"
        )

        return NudgeResult(
            should_nudge=True,
            nudge_count=nudge_count + 1,
            message=message,
        )
