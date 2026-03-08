from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from brain.reviewer import ErrorLoopDetector, DetectionResult


class TestErrorDetection:
    def test_repeated_error_detected(self) -> None:
        lines = ["ok"] * 50 + ["Error: connection refused"] * 3 + ["ok"] * 47
        detector = ErrorLoopDetector()
        result = detector.check_buffer(lines)
        assert result.detected is True
        assert "connection refused" in result.reason

    def test_below_threshold_not_detected(self) -> None:
        lines = ["ok"] * 50 + ["Error: connection refused"] * 2 + ["ok"] * 48
        detector = ErrorLoopDetector()
        result = detector.check_buffer(lines)
        assert result.detected is False

    def test_stale_busy_detected(self) -> None:
        detector = ErrorLoopDetector()
        busy_since = datetime.now(timezone.utc) - timedelta(minutes=35)
        result = detector.check_stale_busy(busy_since, last_comment_at=None)
        assert result.detected is True
        assert "30 min" in result.reason.lower() or "busy" in result.reason.lower()

    def test_busy_with_recent_comment_not_detected(self) -> None:
        detector = ErrorLoopDetector()
        busy_since = datetime.now(timezone.utc) - timedelta(minutes=35)
        last_comment = datetime.now(timezone.utc) - timedelta(minutes=5)
        result = detector.check_stale_busy(busy_since, last_comment_at=last_comment)
        assert result.detected is False

    def test_busy_20_min_not_detected(self) -> None:
        detector = ErrorLoopDetector()
        busy_since = datetime.now(timezone.utc) - timedelta(minutes=20)
        result = detector.check_stale_busy(busy_since, last_comment_at=None)
        assert result.detected is False

    def test_no_file_changes_detected(self) -> None:
        detector = ErrorLoopDetector()
        last_change = datetime.now(timezone.utc) - timedelta(minutes=25)
        result = detector.check_stale_repo(last_change)
        assert result.detected is True

    def test_recent_file_changes_not_detected(self) -> None:
        detector = ErrorLoopDetector()
        last_change = datetime.now(timezone.utc) - timedelta(minutes=5)
        result = detector.check_stale_repo(last_change)
        assert result.detected is False


class TestReapproachLimit:
    def test_first_attempt_returns_reapproach(self) -> None:
        detector = ErrorLoopDetector()
        action = detector.decide_action(attempt_count=0)
        assert action == "reapproach"

    def test_second_attempt_returns_reapproach(self) -> None:
        detector = ErrorLoopDetector()
        action = detector.decide_action(attempt_count=1)
        assert action == "reapproach"

    def test_third_attempt_returns_escalate(self) -> None:
        detector = ErrorLoopDetector()
        action = detector.decide_action(attempt_count=2)
        assert action == "escalate"

    def test_beyond_limit_always_escalates(self) -> None:
        detector = ErrorLoopDetector()
        action = detector.decide_action(attempt_count=5)
        assert action == "escalate"
