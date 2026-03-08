from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from brain.agent import ZoroAgent, ZoroTools


@pytest.fixture
def mock_deps() -> dict:
    db = AsyncMock()
    db.get_memory = AsyncMock(return_value={"last_error": "timeout"})
    db.set_memory = AsyncMock()

    session_mgr = MagicMock()
    session = MagicMock()
    session.get_buffer.return_value = ["line 1", "line 2", "READY FOR NEW TASKS"]
    session.to_dict.return_value = {"name": "shopify", "state": "idle"}
    session_mgr.get.return_value = session
    session_mgr.get_all.return_value = [session]

    iterm_mgr = AsyncMock()
    iterm_mgr.send_text = AsyncMock()

    providers = {"asana": AsyncMock()}
    providers["asana"].read_ticket = AsyncMock(return_value=MagicMock(
        id="t1", name="Fix bug", description="broken", comments=[]
    ))
    providers["asana"].post_comment = AsyncMock()

    brain_config = MagicMock()
    brain_config.model = "claude-sonnet-4-6"
    brain_config.max_tokens = 4096
    brain_config.system_prompt = "You are Zoro."
    brain_config.get.return_value = "concise"
    brain_config.set_runtime = MagicMock()

    config = MagicMock()
    config.brain = brain_config
    config.anthropic_api_key = "sk-fake"
    config.sessions = {}
    config.providers = {}

    return {
        "db": db,
        "session_mgr": session_mgr,
        "iterm_mgr": iterm_mgr,
        "providers": providers,
        "config": config,
    }


@pytest.fixture
def tools(mock_deps: dict) -> ZoroTools:
    return ZoroTools(**mock_deps)


class TestZoroTools:
    async def test_read_session_buffer(self, tools: ZoroTools) -> None:
        result = await tools.read_session_buffer("shopify")
        assert "line 1" in result
        assert "READY FOR NEW TASKS" in result

    async def test_read_session_buffer_unknown(self, tools: ZoroTools, mock_deps: dict) -> None:
        mock_deps["session_mgr"].get.return_value = None
        result = await tools.read_session_buffer("nonexistent")
        assert "not found" in result.lower()

    async def test_send_to_session(self, tools: ZoroTools, mock_deps: dict) -> None:
        await tools.send_to_session("shopify", "hello")
        mock_deps["iterm_mgr"].send_text.assert_called_once_with("shopify", "hello")

    async def test_post_ticket_comment(self, tools: ZoroTools, mock_deps: dict) -> None:
        await tools.post_ticket_comment("t1", "Done!", provider_name="asana")
        mock_deps["providers"]["asana"].post_comment.assert_called_once_with("t1", "Done!")

    async def test_read_ticket(self, tools: ZoroTools) -> None:
        result = await tools.read_ticket("t1", provider_name="asana")
        assert result.id == "t1"

    async def test_read_config(self, tools: ZoroTools) -> None:
        result = tools.read_access_config()
        assert result is not None

    async def test_get_memory(self, tools: ZoroTools) -> None:
        result = await tools.get_zoro_memory("shopify")
        assert result == {"last_error": "timeout"}

    async def test_set_memory(self, tools: ZoroTools, mock_deps: dict) -> None:
        await tools.update_zoro_memory("shopify", "retries", "2")
        mock_deps["db"].set_memory.assert_called_once_with("shopify", "retries", "2")

    async def test_get_brain_config(self, tools: ZoroTools) -> None:
        result = tools.get_brain_config()
        assert "model" in result

    async def test_set_brain_config(self, tools: ZoroTools, mock_deps: dict) -> None:
        tools.set_brain_config("comment_style", "detailed")
        mock_deps["config"].brain.set_runtime.assert_called_once_with("comment_style", "detailed")


class TestZoroAgent:
    def test_initializes(self, mock_deps: dict) -> None:
        agent = ZoroAgent(**mock_deps)
        assert agent.tools is not None

    def test_has_all_tools(self, mock_deps: dict) -> None:
        agent = ZoroAgent(**mock_deps)
        tool_names = agent.get_tool_names()
        expected = [
            "read_session_buffer",
            "send_to_session",
            "post_ticket_comment",
            "read_ticket",
            "read_access_config",
            "get_zoro_memory",
            "update_zoro_memory",
            "get_brain_config",
            "set_brain_config",
        ]
        for name in expected:
            assert name in tool_names, f"Missing tool: {name}"
