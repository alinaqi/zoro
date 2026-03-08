from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, Coroutine


class ITermManager:
    """Manages iTerm2 sessions — discovery by working directory, text I/O, buffer management."""

    def __init__(self, repo_path_map: dict[str, str]) -> None:
        """
        Args:
            repo_path_map: session_name -> repo_path (e.g. {"shopify": "~/projects/shopify"})
        """
        # Normalize paths for matching
        self._repo_path_map: dict[str, Path] = {
            name: Path(path).expanduser().resolve()
            for name, path in repo_path_map.items()
        }
        self.sessions: dict[str, Any] = {}  # name -> iterm2 session object
        self._buffers: dict[str, list[str]] = {}
        self._ready_detected: dict[str, bool] = {}
        self.on_ready_callback: Callable[..., Coroutine[Any, Any, None]] | None = None

    async def discover(self, app: Any) -> None:
        """Scan iTerm2 sessions and match by working directory against configured repo paths."""
        for window in app.windows:
            for tab in window.tabs:
                for session in tab.sessions:
                    cwd = await session.async_get_variable("path")
                    if not cwd:
                        continue
                    cwd_path = Path(cwd).resolve()

                    for name, repo_path in self._repo_path_map.items():
                        if name in self.sessions:
                            continue  # Already matched
                        if cwd_path == repo_path:
                            self.sessions[name] = session
                            self._buffers[name] = []
                            self._ready_detected[name] = False
                            break

    async def send_text(self, name: str, message: str) -> None:
        """Send text to a session as if typed by user."""
        if name not in self.sessions:
            raise KeyError(f"Session '{name}' not found")
        await self.sessions[name].async_send_text(message + "\n")

    def append_buffer(self, name: str, lines: list[str], max_lines: int = 500) -> None:
        """Append lines to the session's rolling buffer."""
        if name not in self._buffers:
            self._buffers[name] = []
        self._buffers[name].extend(lines)
        if len(self._buffers[name]) > max_lines:
            self._buffers[name] = self._buffers[name][-max_lines:]

    def get_buffer(self, name: str, n: int = 500) -> list[str]:
        """Get the last N lines from a session's buffer."""
        return self._buffers.get(name, [])[-n:]

    def check_ready_signal(self, name: str) -> bool:
        """Check if READY FOR NEW TASKS appears in recent buffer lines."""
        buf = self._buffers.get(name, [])
        recent = buf[-50:]
        for line in recent:
            if "READY FOR NEW TASKS" in line:
                self._ready_detected[name] = True
                return True
        return False

    def clear_ready_signal(self, name: str) -> None:
        """Reset the ready flag after dispatching a task."""
        self._ready_detected[name] = False

    def is_ready(self, name: str) -> bool:
        """Check if a session has signaled ready."""
        return self._ready_detected.get(name, False)

    def remove_session(self, name: str) -> None:
        """Remove a session (e.g., tab closed)."""
        self.sessions.pop(name, None)
        self._buffers.pop(name, None)
        self._ready_detected.pop(name, None)

    def get_all_names(self) -> list[str]:
        return list(self.sessions.keys())
