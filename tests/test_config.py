from __future__ import annotations

from pathlib import Path

import pytest

from core.config import (
    BrainConfig,
    ConfigError,
    ProviderConfig,
    SessionConfig,
    ZoroConfig,
    load_config,
)


class TestLoadConfig:
    def test_parse_valid_config(self, sample_access_txt: Path) -> None:
        config = load_config(sample_access_txt)
        assert isinstance(config, ZoroConfig)
        assert len(config.sessions) == 2
        assert "shopify" in config.sessions
        assert "zenloop" in config.sessions

    def test_session_fields(self, sample_access_txt: Path) -> None:
        config = load_config(sample_access_txt)
        shopify = config.sessions["shopify"]
        assert isinstance(shopify, SessionConfig)
        assert shopify.name == "shopify"
        assert shopify.repo_path == "~/projects/shopify"
        assert shopify.provider == "asana"
        assert shopify.project_ids == ["12345678", "98765432"]
        assert shopify.description == "Shopify storefront and backend"

    def test_session_github_project_ids(self, sample_access_txt: Path) -> None:
        config = load_config(sample_access_txt)
        zenloop = config.sessions["zenloop"]
        assert zenloop.provider == "github"
        assert zenloop.project_ids == ["org/zenloop"]

    def test_provider_fields(self, sample_access_txt: Path) -> None:
        config = load_config(sample_access_txt)
        assert "asana" in config.providers
        assert "github" in config.providers
        asana = config.providers["asana"]
        assert isinstance(asana, ProviderConfig)
        assert asana.name == "asana"
        assert asana.settings["personal_access_token"] == "xoxp-fake-token"
        assert asana.settings["my_user_gid"] == "1234567890"

    def test_zoro_fields(self, sample_access_txt: Path) -> None:
        config = load_config(sample_access_txt)
        assert config.anthropic_api_key == "sk-ant-fake-key"
        assert config.web_port == 7070
        assert config.poll_interval_seconds == 60

    def test_brain_config(self, sample_access_txt: Path) -> None:
        config = load_config(sample_access_txt)
        brain = config.brain
        assert isinstance(brain, BrainConfig)
        assert brain.model == "claude-sonnet-4-6"
        assert brain.max_tokens == 4096
        assert "Zoro" in brain.system_prompt
        assert brain.review_style == "balanced"
        assert brain.comment_style == "concise"
        assert brain.show_reasoning is False
        assert "urgent" in brain.routing_rules
        assert "existing tests" in brain.session_instructions

    def test_brain_defaults_when_missing(self, tmp_path: Path) -> None:
        content = """\
[session:shopify]
repo_path = ~/projects/shopify
provider = asana
project_ids = 12345678
description = Shopify

[provider:asana]
personal_access_token = fake
my_user_gid = 123
workspace_gid = 456

[zoro]
anthropic_api_key = sk-fake
web_port = 7070
poll_interval_seconds = 60
"""
        p = tmp_path / "access.txt"
        p.write_text(content)
        config = load_config(p)
        assert config.brain.model == "claude-sonnet-4-6"
        assert config.brain.comment_style == "concise"
        assert config.brain.review_style == "balanced"
        assert config.brain.show_reasoning is False

    def test_brain_runtime_override(self, sample_access_txt: Path) -> None:
        config = load_config(sample_access_txt)
        assert config.brain.comment_style == "concise"
        config.brain.set_runtime("comment_style", "detailed")
        assert config.brain.get("comment_style") == "detailed"
        # File value unchanged
        config2 = load_config(sample_access_txt)
        assert config2.brain.comment_style == "concise"

    def test_missing_zoro_section(self, tmp_path: Path) -> None:
        content = """\
[session:shopify]
repo_path = ~/projects/shopify
provider = asana
project_ids = 12345678
description = Shopify

[provider:asana]
personal_access_token = fake
my_user_gid = 123
workspace_gid = 456
"""
        p = tmp_path / "access.txt"
        p.write_text(content)
        with pytest.raises(ConfigError, match="zoro"):
            load_config(p)

    def test_missing_required_session_field(self, tmp_path: Path) -> None:
        content = """\
[session:shopify]
provider = asana
project_ids = 12345678
description = Shopify

[provider:asana]
personal_access_token = fake
my_user_gid = 123
workspace_gid = 456

[zoro]
anthropic_api_key = sk-fake
web_port = 7070
poll_interval_seconds = 60
"""
        p = tmp_path / "access.txt"
        p.write_text(content)
        with pytest.raises(ConfigError, match="repo_path"):
            load_config(p)

    def test_unknown_provider(self, tmp_path: Path) -> None:
        content = """\
[session:shopify]
repo_path = ~/projects/shopify
provider = jira
project_ids = 12345678
description = Shopify

[provider:jira]
token = fake

[zoro]
anthropic_api_key = sk-fake
web_port = 7070
poll_interval_seconds = 60
"""
        p = tmp_path / "access.txt"
        p.write_text(content)
        with pytest.raises(ConfigError, match="jira"):
            load_config(p)

    def test_session_references_unconfigured_provider(self, tmp_path: Path) -> None:
        content = """\
[session:shopify]
repo_path = ~/projects/shopify
provider = monday
project_ids = 12345678
description = Shopify

[provider:asana]
personal_access_token = fake
my_user_gid = 123
workspace_gid = 456

[zoro]
anthropic_api_key = sk-fake
web_port = 7070
poll_interval_seconds = 60
"""
        p = tmp_path / "access.txt"
        p.write_text(content)
        with pytest.raises(ConfigError, match="monday"):
            load_config(p)

    def test_empty_file(self, tmp_path: Path) -> None:
        p = tmp_path / "access.txt"
        p.write_text("")
        with pytest.raises(ConfigError):
            load_config(p)

    def test_hot_reload(self, tmp_path: Path) -> None:
        content = """\
[session:shopify]
repo_path = ~/projects/shopify
provider = asana
project_ids = 12345678
description = Shopify

[provider:asana]
personal_access_token = fake
my_user_gid = 123
workspace_gid = 456

[zoro]
anthropic_api_key = sk-fake
web_port = 7070
poll_interval_seconds = 60
"""
        p = tmp_path / "access.txt"
        p.write_text(content)
        config1 = load_config(p)
        assert config1.poll_interval_seconds == 60

        updated = content.replace("poll_interval_seconds = 60", "poll_interval_seconds = 30")
        p.write_text(updated)
        config2 = load_config(p)
        assert config2.poll_interval_seconds == 30

    def test_invalid_review_style(self, tmp_path: Path) -> None:
        content = """\
[session:shopify]
repo_path = ~/projects/shopify
provider = asana
project_ids = 12345678
description = Shopify

[provider:asana]
personal_access_token = fake
my_user_gid = 123
workspace_gid = 456

[zoro]
anthropic_api_key = sk-fake
web_port = 7070
poll_interval_seconds = 60

[brain]
review_style = aggressive
"""
        p = tmp_path / "access.txt"
        p.write_text(content)
        with pytest.raises(ConfigError, match="review_style"):
            load_config(p)

    def test_invalid_comment_style(self, tmp_path: Path) -> None:
        content = """\
[session:shopify]
repo_path = ~/projects/shopify
provider = asana
project_ids = 12345678
description = Shopify

[provider:asana]
personal_access_token = fake
my_user_gid = 123
workspace_gid = 456

[zoro]
anthropic_api_key = sk-fake
web_port = 7070
poll_interval_seconds = 60

[brain]
comment_style = verbose
"""
        p = tmp_path / "access.txt"
        p.write_text(content)
        with pytest.raises(ConfigError, match="comment_style"):
            load_config(p)
