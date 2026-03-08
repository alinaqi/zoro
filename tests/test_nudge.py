from __future__ import annotations

from datetime import datetime, timedelta, timezone

from brain.nudge import ReviewNudger


class TestNudgeCheck:
    def test_no_nudge_if_reviewed(self) -> None:
        nudger = ReviewNudger()
        result = nudger.check_ticket(
            completed_at=datetime.now(timezone.utc) - timedelta(hours=48),
            nudge_count=0,
            last_nudged_at=None,
            has_human_review=True,
        )
        assert result.should_nudge is False

    def test_first_nudge_after_24h(self) -> None:
        nudger = ReviewNudger()
        result = nudger.check_ticket(
            completed_at=datetime.now(timezone.utc) - timedelta(hours=25),
            nudge_count=0,
            last_nudged_at=None,
            has_human_review=False,
            pr_url="https://github.com/org/repo/pull/1",
            reviewer_name="alice",
        )
        assert result.should_nudge is True
        assert result.nudge_count == 1
        assert "@alice" in result.message
        assert "pull/1" in result.message

    def test_no_nudge_before_threshold(self) -> None:
        nudger = ReviewNudger()
        result = nudger.check_ticket(
            completed_at=datetime.now(timezone.utc) - timedelta(hours=12),
            nudge_count=0,
            last_nudged_at=None,
            has_human_review=False,
        )
        assert result.should_nudge is False

    def test_second_nudge_after_48h(self) -> None:
        nudger = ReviewNudger()
        first_nudge = datetime.now(timezone.utc) - timedelta(hours=50)
        result = nudger.check_ticket(
            completed_at=datetime.now(timezone.utc) - timedelta(hours=72),
            nudge_count=1,
            last_nudged_at=first_nudge,
            has_human_review=False,
        )
        assert result.should_nudge is True
        assert result.nudge_count == 2
        assert "Follow-up" in result.message

    def test_overdue_after_max_nudges(self) -> None:
        nudger = ReviewNudger()
        result = nudger.check_ticket(
            completed_at=datetime.now(timezone.utc) - timedelta(hours=96),
            nudge_count=2,
            last_nudged_at=datetime.now(timezone.utc) - timedelta(hours=48),
            has_human_review=False,
        )
        assert result.should_nudge is False
        assert result.is_overdue is True
        assert "OVERDUE" in result.message

    def test_custom_thresholds(self) -> None:
        nudger = ReviewNudger(nudge_threshold_hours=12, escalate_threshold_hours=24, max_nudges=1)
        result = nudger.check_ticket(
            completed_at=datetime.now(timezone.utc) - timedelta(hours=13),
            nudge_count=0,
            last_nudged_at=None,
            has_human_review=False,
        )
        assert result.should_nudge is True

    def test_tags_team_when_no_reviewer(self) -> None:
        nudger = ReviewNudger()
        result = nudger.check_ticket(
            completed_at=datetime.now(timezone.utc) - timedelta(hours=25),
            nudge_count=0,
            last_nudged_at=None,
            has_human_review=False,
        )
        assert result.should_nudge is True
        assert "@team" in result.message
