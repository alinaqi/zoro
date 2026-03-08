from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest


@pytest.fixture
def tmp_dir(tmp_path: Path) -> Path:
    return tmp_path


@pytest.fixture
def sample_access_txt(tmp_path: Path) -> Path:
    content = """\
[session:shopify]
repo_path = ~/projects/shopify
provider = asana
project_ids = 12345678,98765432
description = Shopify storefront and backend

[session:zenloop]
repo_path = ~/projects/zenloop
provider = github
project_ids = org/zenloop
description = NPS survey platform

[provider:asana]
personal_access_token = xoxp-fake-token
my_user_gid = 1234567890
workspace_gid = 9876543210

[provider:github]
token = ghp_faketoken123
username = testuser

[zoro]
anthropic_api_key = sk-ant-fake-key
web_port = 7070
poll_interval_seconds = 60

[brain]
model = claude-sonnet-4-6
max_tokens = 4096
system_prompt = You are Zoro, an autonomous engineering manager.
review_style = balanced
comment_style = concise
show_reasoning = false
routing_rules =
  If a ticket mentions "urgent", prioritize it above the queue.
session_instructions =
  Always run existing tests before writing new ones.
"""
    p = tmp_path / "access.txt"
    p.write_text(content)
    return p


@pytest.fixture
def sample_ticket_data() -> dict[str, Any]:
    return {
        "id": "ticket-001",
        "name": "Fix login bug",
        "category": "mine",
        "project_id": "12345678",
        "assignee": "1234567890",
        "url": "https://app.asana.com/0/12345678/ticket-001",
        "description": "Users can't log in when using SSO.",
        "comments": [
            {
                "author": "PM",
                "text": "This is blocking customers.",
                "created_at": "2026-03-06T10:00:00Z",
                "is_bot": False,
            }
        ],
    }


@pytest.fixture
def sample_session_config() -> dict[str, str]:
    return {
        "name": "shopify",
        "repo_path": "~/projects/shopify",
        "provider": "asana",
        "project_ids": "12345678,98765432",
        "description": "Shopify storefront and backend",
    }
