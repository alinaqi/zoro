from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from core.config import load_config


class TestCLAUDEMDInjection:
    """Test the CLAUDE.md Zoro section injection logic."""

    def test_injects_section_if_missing(self, tmp_path: Path) -> None:
        from zoro_main import inject_zoro_claude_md
        claude_md = tmp_path / "CLAUDE.md"
        claude_md.write_text("# My Project\n\nSome existing content.\n")

        inject_zoro_claude_md(claude_md)

        content = claude_md.read_text()
        assert "## Zoro Integration" in content
        assert "READY FOR NEW TASKS" in content
        assert "Some existing content." in content

    def test_skips_if_already_present(self, tmp_path: Path) -> None:
        from zoro_main import inject_zoro_claude_md
        claude_md = tmp_path / "CLAUDE.md"
        original = "# My Project\n\n## Zoro Integration\n\nAlready here.\n"
        claude_md.write_text(original)

        inject_zoro_claude_md(claude_md)

        content = claude_md.read_text()
        assert content == original

    def test_creates_file_if_missing(self, tmp_path: Path) -> None:
        from zoro_main import inject_zoro_claude_md
        claude_md = tmp_path / "CLAUDE.md"

        inject_zoro_claude_md(claude_md)

        assert claude_md.exists()
        content = claude_md.read_text()
        assert "## Zoro Integration" in content


class TestStartupSequence:
    async def test_startup_creates_db_tables(self) -> None:
        from zoro_main import init_database
        from core.database import ZoroDB
        db = ZoroDB(":memory:")
        await init_database(db)
        tables = await db.list_tables()
        assert "sessions" in tables
        assert "tickets" in tables

    def test_build_session_maps(self, sample_access_txt: Path) -> None:
        from zoro_main import build_session_maps
        config = load_config(sample_access_txt)
        project_map, provider_map = build_session_maps(config)
        assert "shopify" in project_map
        assert project_map["shopify"] == ["12345678", "98765432"]
        assert provider_map["shopify"] == "asana"
        assert provider_map["zenloop"] == "github"
