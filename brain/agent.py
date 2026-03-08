from __future__ import annotations

from typing import Any


class ZoroTools:
    """All tools available to Zoro's Claude Agent SDK brain."""

    def __init__(
        self,
        db: Any,
        session_mgr: Any,
        iterm_mgr: Any,
        providers: dict[str, Any],
        config: Any,
    ) -> None:
        self._db = db
        self._session_mgr = session_mgr
        self._iterm_mgr = iterm_mgr
        self._providers = providers
        self._config = config

    async def read_session_buffer(self, session_name: str) -> str:
        session = self._session_mgr.get(session_name)
        if not session:
            return f"Error: session '{session_name}' not found"
        lines = session.get_buffer(100)
        return "\n".join(lines)

    async def send_to_session(self, session_name: str, message: str) -> str:
        await self._iterm_mgr.send_text(session_name, message)
        return f"Sent to {session_name}"

    async def post_ticket_comment(self, ticket_id: str, message: str, provider_name: str) -> str:
        provider = self._providers.get(provider_name)
        if not provider:
            return f"Error: provider '{provider_name}' not configured"
        await provider.post_comment(ticket_id, message)
        return f"Comment posted to {ticket_id}"

    async def read_ticket(self, ticket_id: str, provider_name: str) -> Any:
        provider = self._providers.get(provider_name)
        if not provider:
            raise ValueError(f"Provider '{provider_name}' not configured")
        return await provider.read_ticket(ticket_id)

    def read_access_config(self) -> dict[str, Any]:
        return {
            "sessions": {name: "configured" for name in getattr(self._config, "sessions", {})},
            "providers": {name: "configured" for name in getattr(self._config, "providers", {})},
            "brain_model": self._config.brain.model,
        }

    async def get_zoro_memory(self, session_name: str) -> dict[str, str]:
        return await self._db.get_memory(session_name)

    async def update_zoro_memory(self, session_name: str, key: str, value: str) -> str:
        await self._db.set_memory(session_name, key, value)
        return f"Memory updated: {session_name}/{key}"

    def get_brain_config(self) -> dict[str, Any]:
        brain = self._config.brain
        return {
            "model": brain.model,
            "max_tokens": brain.max_tokens,
            "system_prompt": brain.system_prompt[:100] + "..." if len(brain.system_prompt) > 100 else brain.system_prompt,
            "comment_style": brain.get("comment_style"),
            "review_style": brain.get("review_style"),
        }

    def set_brain_config(self, key: str, value: str) -> str:
        self._config.brain.set_runtime(key, value)
        return f"Brain config updated: {key}={value}"


class ZoroAgent:
    """Wraps ZoroTools and provides the agent interface for Claude SDK."""

    def __init__(
        self,
        db: Any,
        session_mgr: Any,
        iterm_mgr: Any,
        providers: dict[str, Any],
        config: Any,
    ) -> None:
        self.tools = ZoroTools(
            db=db,
            session_mgr=session_mgr,
            iterm_mgr=iterm_mgr,
            providers=providers,
            config=config,
        )
        self._config = config

    def get_tool_names(self) -> list[str]:
        return [
            name for name in dir(self.tools)
            if not name.startswith("_") and callable(getattr(self.tools, name))
        ]

    async def chat(self, message: str) -> str:
        """Process a chat message from the cockpit.

        In production this will use the Claude Agent SDK to reason
        and invoke tools. For now, handle simple commands directly.
        """
        msg = message.strip().lower()

        if msg == "status":
            sessions = self.tools._session_mgr.get_all()
            lines = [f"{s.to_dict()['name']}: {s.to_dict()['state']}" for s in sessions]
            return "Sessions:\n" + "\n".join(lines)

        if msg.startswith("brain set "):
            parts = message.strip().split(" ", 3)
            if len(parts) >= 4:
                key, value = parts[2], parts[3]
                return self.tools.set_brain_config(key, value)
            return "Usage: brain set <key> <value>"

        if msg.startswith("buffer "):
            session_name = message.strip().split(" ", 1)[1]
            result = await self.tools.read_session_buffer(session_name)
            return result

        if msg.startswith("send "):
            parts = message.strip().split(" ", 2)
            if len(parts) >= 3:
                session_name, text = parts[1], parts[2]
                return await self.tools.send_to_session(session_name, text)
            return "Usage: send <session> <message>"

        if msg == "config show":
            config = self.tools.read_access_config()
            return str(config)

        # Default: acknowledge and note that full Claude SDK integration is TODO-013
        return f"Zoro received: {message}"
