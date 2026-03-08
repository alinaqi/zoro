from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

MAX_REAPPROACH_ATTEMPTS = 2
ERROR_REPEAT_THRESHOLD = 3
STALE_BUSY_MINUTES = 30
STALE_REPO_MINUTES = 20


@dataclass
class DetectionResult:
    detected: bool
    reason: str = ""


class ErrorLoopDetector:
    def check_buffer(self, lines: list[str], last_n: int = 100) -> DetectionResult:
        """Check if the same error string appears >= threshold times in last N lines."""
        recent = lines[-last_n:]
        # Look for lines that look like errors
        error_lines: list[str] = []
        for line in recent:
            stripped = line.strip()
            if not stripped:
                continue
            # Match common error patterns
            if any(pat in stripped.lower() for pat in ["error", "exception", "traceback", "failed", "fatal"]):
                error_lines.append(stripped)

        if not error_lines:
            return DetectionResult(detected=False)

        counts = Counter(error_lines)
        for error_text, count in counts.most_common(1):
            if count >= ERROR_REPEAT_THRESHOLD:
                return DetectionResult(
                    detected=True,
                    reason=f"Error repeated {count}x in last {last_n} lines: {error_text[:100]}",
                )

        return DetectionResult(detected=False)

    def check_stale_busy(
        self,
        busy_since: datetime | None,
        last_comment_at: datetime | None = None,
    ) -> DetectionResult:
        """Check if session has been busy too long without posting a comment."""
        if busy_since is None:
            return DetectionResult(detected=False)

        now = datetime.now(timezone.utc)
        busy_duration = now - busy_since

        if busy_duration < timedelta(minutes=STALE_BUSY_MINUTES):
            return DetectionResult(detected=False)

        # If there was a recent comment, not stale
        if last_comment_at:
            since_comment = now - last_comment_at
            if since_comment < timedelta(minutes=STALE_BUSY_MINUTES):
                return DetectionResult(detected=False)

        return DetectionResult(
            detected=True,
            reason=f"Session busy for {int(busy_duration.total_seconds() // 60)} min with no ticket comment posted",
        )

    def check_stale_repo(
        self,
        last_file_change: datetime | None,
    ) -> DetectionResult:
        """Check if no file changes in repo for > threshold while busy."""
        if last_file_change is None:
            return DetectionResult(detected=False)

        now = datetime.now(timezone.utc)
        since_change = now - last_file_change

        if since_change > timedelta(minutes=STALE_REPO_MINUTES):
            return DetectionResult(
                detected=True,
                reason=f"No file changes in repo for {int(since_change.total_seconds() // 60)} min",
            )

        return DetectionResult(detected=False)

    def decide_action(self, attempt_count: int) -> str:
        """Decide whether to re-approach or escalate based on attempt count."""
        if attempt_count < MAX_REAPPROACH_ATTEMPTS:
            return "reapproach"
        return "escalate"
