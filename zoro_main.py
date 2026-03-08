"""
Zoro main module — shared startup logic.

The actual iTerm2 entry point (zoro.py) imports from here.
This module is testable without iTerm2.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from core.config import ZoroConfig, load_config
from core.database import ZoroDB
from core.providers.base import ProviderFactory
from core.session_manager import ZoroSessionManager

ZORO_SECTION = """
## Zoro Integration

You are operating under Zoro, an autonomous engineering manager.

**Required conventions:**
- When you have completed all work and are ready for a new task, output exactly:
  `READY FOR NEW TASKS`
  on its own line.
- Post a ticket comment at each pipeline stage using the project's MCP or CLI tool available in this project.
- If you are blocked and cannot proceed, post your specific question as a ticket comment, then output `READY FOR NEW TASKS`.
- Do not wait for human input inside a session — always surface blocks to the ticket and signal ready.
"""


def inject_zoro_claude_md(claude_md_path: Path) -> None:
    """Inject the Zoro section into a CLAUDE.md file."""
    if claude_md_path.exists():
        content = claude_md_path.read_text()
        if "## Zoro Integration" in content:
            return
        content = content.rstrip() + "\n" + ZORO_SECTION
        claude_md_path.write_text(content)
    else:
        claude_md_path.write_text(ZORO_SECTION.lstrip())


async def init_database(db: ZoroDB) -> None:
    """Initialize the database (create tables if needed)."""
    await db.init()


def build_session_maps(config: ZoroConfig) -> tuple[dict[str, list[str]], dict[str, str]]:
    """Build session -> project_ids and session -> provider maps from config."""
    project_map: dict[str, list[str]] = {}
    provider_map: dict[str, str] = {}
    for name, session in config.sessions.items():
        project_map[name] = session.project_ids
        provider_map[name] = session.provider
    return project_map, provider_map


def build_providers(config: ZoroConfig) -> dict[str, Any]:
    """Instantiate ticket providers from config."""
    providers: dict[str, Any] = {}
    for name, provider_config in config.providers.items():
        providers[name] = ProviderFactory.create(name, provider_config.settings)
    return providers


def inject_all_claude_mds(config: ZoroConfig) -> None:
    """Inject Zoro section into all configured project CLAUDE.md files."""
    for session in config.sessions.values():
        repo_path = Path(session.repo_path).expanduser()
        claude_md = repo_path / "CLAUDE.md"
        if repo_path.exists():
            inject_zoro_claude_md(claude_md)
