from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from core.iterm_manager import ITermManager


def make_mock_session(cwd: str) -> MagicMock:
    session = MagicMock()
    session.session_id = f"session-{cwd}"
    session.async_get_variable = AsyncMock(return_value=cwd)
    session.async_send_text = AsyncMock()
    return session


def make_mock_tab(sessions: list[MagicMock]) -> MagicMock:
    tab = MagicMock()
    tab.sessions = sessions
    return tab


def make_mock_app(tabs: list[MagicMock]) -> MagicMock:
    app = MagicMock()
    window = MagicMock()
    window.tabs = tabs
    app.windows = [window]
    return app


class TestDiscover:
    async def test_matches_by_working_directory(self) -> None:
        s1 = make_mock_session("/Users/admin/projects/shopify")
        s2 = make_mock_session("/Users/admin/projects/zenloop")
        s3 = make_mock_session("/Users/admin/random")
        tab1 = make_mock_tab([s1])
        tab2 = make_mock_tab([s2])
        tab3 = make_mock_tab([s3])
        app = make_mock_app([tab1, tab2, tab3])

        mgr = ITermManager(repo_path_map={
            "shopify": "/Users/admin/projects/shopify",
            "zenloop": "/Users/admin/projects/zenloop",
        })
        await mgr.discover(app)

        assert "shopify" in mgr.sessions
        assert "zenloop" in mgr.sessions
        assert len(mgr.sessions) == 2

    async def test_ignores_unmatched_sessions(self) -> None:
        s1 = make_mock_session("/Users/admin/random")
        tab = make_mock_tab([s1])
        app = make_mock_app([tab])

        mgr = ITermManager(repo_path_map={"shopify": "/Users/admin/projects/shopify"})
        await mgr.discover(app)

        assert len(mgr.sessions) == 0

    async def test_skips_sessions_without_cwd(self) -> None:
        s1 = make_mock_session("")
        tab = make_mock_tab([s1])
        app = make_mock_app([tab])

        mgr = ITermManager(repo_path_map={"shopify": "/Users/admin/projects/shopify"})
        await mgr.discover(app)

        assert len(mgr.sessions) == 0

    async def test_first_match_wins_for_same_repo(self) -> None:
        """If two iTerm sessions have the same cwd, the first one matched wins."""
        s1 = make_mock_session("/Users/admin/projects/shopify")
        s2 = make_mock_session("/Users/admin/projects/shopify")
        tab1 = make_mock_tab([s1])
        tab2 = make_mock_tab([s2])
        app = make_mock_app([tab1, tab2])

        mgr = ITermManager(repo_path_map={"shopify": "/Users/admin/projects/shopify"})
        await mgr.discover(app)

        assert mgr.sessions["shopify"] is s1

    async def test_multiple_sessions_in_one_tab(self) -> None:
        """Split panes in a tab — each pane is a separate session."""
        s1 = make_mock_session("/Users/admin/projects/shopify")
        s2 = make_mock_session("/Users/admin/projects/zenloop")
        tab = make_mock_tab([s1, s2])
        app = make_mock_app([tab])

        mgr = ITermManager(repo_path_map={
            "shopify": "/Users/admin/projects/shopify",
            "zenloop": "/Users/admin/projects/zenloop",
        })
        await mgr.discover(app)

        assert "shopify" in mgr.sessions
        assert "zenloop" in mgr.sessions


class TestSendText:
    async def test_sends_text_with_newline(self) -> None:
        s1 = make_mock_session("/Users/admin/projects/shopify")
        tab = make_mock_tab([s1])
        app = make_mock_app([tab])
        mgr = ITermManager(repo_path_map={"shopify": "/Users/admin/projects/shopify"})
        await mgr.discover(app)

        await mgr.send_text("shopify", "hello world")
        s1.async_send_text.assert_called_once_with("hello world\n")

    async def test_send_to_unknown_session(self) -> None:
        mgr = ITermManager(repo_path_map={"shopify": "/Users/admin/projects/shopify"})
        with pytest.raises(KeyError):
            await mgr.send_text("nonexistent", "hello")


class TestBuffer:
    async def test_append_and_read(self) -> None:
        s1 = make_mock_session("/Users/admin/projects/shopify")
        tab = make_mock_tab([s1])
        app = make_mock_app([tab])
        mgr = ITermManager(repo_path_map={"shopify": "/Users/admin/projects/shopify"})
        await mgr.discover(app)

        mgr.append_buffer("shopify", ["line 1", "line 2"])
        assert mgr.get_buffer("shopify") == ["line 1", "line 2"]

    async def test_buffer_max_500(self) -> None:
        s1 = make_mock_session("/Users/admin/projects/shopify")
        tab = make_mock_tab([s1])
        app = make_mock_app([tab])
        mgr = ITermManager(repo_path_map={"shopify": "/Users/admin/projects/shopify"})
        await mgr.discover(app)

        mgr.append_buffer("shopify", [f"line {i}" for i in range(600)])
        buf = mgr.get_buffer("shopify")
        assert len(buf) == 500
        assert buf[0] == "line 100"
        assert buf[-1] == "line 599"

    async def test_ready_signal_detection(self) -> None:
        s1 = make_mock_session("/Users/admin/projects/shopify")
        tab = make_mock_tab([s1])
        app = make_mock_app([tab])
        mgr = ITermManager(repo_path_map={"shopify": "/Users/admin/projects/shopify"})
        await mgr.discover(app)

        mgr.append_buffer("shopify", ["some output", "READY FOR NEW TASKS", "more output"])
        mgr.check_ready_signal("shopify")
        assert mgr._ready_detected["shopify"] is True

    async def test_no_ready_without_signal(self) -> None:
        s1 = make_mock_session("/Users/admin/projects/shopify")
        tab = make_mock_tab([s1])
        app = make_mock_app([tab])
        mgr = ITermManager(repo_path_map={"shopify": "/Users/admin/projects/shopify"})
        await mgr.discover(app)

        mgr.append_buffer("shopify", ["just normal output"])
        mgr.check_ready_signal("shopify")
        assert mgr._ready_detected.get("shopify") is not True


class TestDisconnect:
    async def test_handles_missing_session(self) -> None:
        mgr = ITermManager(repo_path_map={"shopify": "/Users/admin/projects/shopify"})
        mgr.remove_session("nonexistent")

    async def test_remove_session(self) -> None:
        s1 = make_mock_session("/Users/admin/projects/shopify")
        tab = make_mock_tab([s1])
        app = make_mock_app([tab])
        mgr = ITermManager(repo_path_map={"shopify": "/Users/admin/projects/shopify"})
        await mgr.discover(app)

        mgr.remove_session("shopify")
        assert "shopify" not in mgr.sessions
