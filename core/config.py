from __future__ import annotations

import configparser
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

VALID_PROVIDERS = {"asana", "monday", "github"}
VALID_REVIEW_STYLES = {"technical", "high-level", "balanced"}
VALID_COMMENT_STYLES = {"concise", "detailed", "bullet"}

SESSION_REQUIRED_FIELDS = {"repo_path", "provider", "project_ids", "description"}


class ConfigError(Exception):
    pass


@dataclass
class SessionConfig:
    name: str
    repo_path: str
    provider: str
    project_ids: list[str]
    description: str


@dataclass
class ProviderConfig:
    name: str
    settings: dict[str, str]


@dataclass
class BrainConfig:
    model: str = "claude-sonnet-4-6"
    max_tokens: int = 4096
    system_prompt: str = ""
    review_style: str = "balanced"
    comment_style: str = "concise"
    show_reasoning: bool = False
    routing_rules: str = ""
    session_instructions: str = ""
    _runtime_overrides: dict[str, Any] = field(default_factory=dict, repr=False)

    def set_runtime(self, key: str, value: Any) -> None:
        self._runtime_overrides[key] = value

    def get(self, key: str) -> Any:
        if key in self._runtime_overrides:
            return self._runtime_overrides[key]
        return getattr(self, key)


@dataclass
class ZoroConfig:
    sessions: dict[str, SessionConfig]
    providers: dict[str, ProviderConfig]
    brain: BrainConfig
    anthropic_api_key: str
    web_port: int
    poll_interval_seconds: int


def _parse_multiline(value: str) -> str:
    lines = [line.strip() for line in value.strip().splitlines() if line.strip()]
    return "\n".join(lines)


def load_config(path: Path) -> ZoroConfig:
    parser = configparser.ConfigParser()
    parser.read(path)

    sections = parser.sections()
    if not sections:
        raise ConfigError("Empty or invalid config file")

    # Parse [zoro]
    if "zoro" not in parser:
        raise ConfigError("Missing required [zoro] section")
    zoro_section = dict(parser["zoro"])
    anthropic_api_key = zoro_section.get("anthropic_api_key", "")
    web_port = int(zoro_section.get("web_port", "7070"))
    poll_interval_seconds = int(zoro_section.get("poll_interval_seconds", "120"))

    # Parse [provider:X] sections
    providers: dict[str, ProviderConfig] = {}
    for section in sections:
        if section.startswith("provider:"):
            name = section.split(":", 1)[1]
            if name not in VALID_PROVIDERS:
                raise ConfigError(
                    f"Unknown provider '{name}'. Valid providers: {VALID_PROVIDERS}"
                )
            providers[name] = ProviderConfig(
                name=name,
                settings=dict(parser[section]),
            )

    # Parse [session:X] sections
    sessions: dict[str, SessionConfig] = {}
    for section in sections:
        if section.startswith("session:"):
            name = section.split(":", 1)[1]
            data = dict(parser[section])

            # Validate required fields
            for req in SESSION_REQUIRED_FIELDS:
                if req not in data:
                    raise ConfigError(
                        f"Session '{name}' missing required field: {req}"
                    )

            provider = data["provider"]
            if provider not in VALID_PROVIDERS:
                raise ConfigError(
                    f"Session '{name}' uses unknown provider '{provider}'. "
                    f"Valid providers: {VALID_PROVIDERS}"
                )
            if provider not in providers:
                raise ConfigError(
                    f"Session '{name}' references provider '{provider}' "
                    f"which is not configured. Add a [provider:{provider}] section."
                )

            project_ids_raw = data["project_ids"]
            if "/" in project_ids_raw and "," not in project_ids_raw:
                project_ids = [project_ids_raw.strip()]
            else:
                project_ids = [pid.strip() for pid in project_ids_raw.split(",")]

            sessions[name] = SessionConfig(
                name=name,
                repo_path=data["repo_path"],
                provider=provider,
                project_ids=project_ids,
                description=data["description"],
            )

    # Parse [brain] section (optional, with defaults)
    brain = BrainConfig()
    if "brain" in parser:
        brain_data = dict(parser["brain"])
        if "model" in brain_data:
            brain.model = brain_data["model"]
        if "max_tokens" in brain_data:
            brain.max_tokens = int(brain_data["max_tokens"])
        if "system_prompt" in brain_data:
            brain.system_prompt = _parse_multiline(brain_data["system_prompt"])
        if "review_style" in brain_data:
            val = brain_data["review_style"]
            if val not in VALID_REVIEW_STYLES:
                raise ConfigError(
                    f"Invalid review_style '{val}'. Valid: {VALID_REVIEW_STYLES}"
                )
            brain.review_style = val
        if "comment_style" in brain_data:
            val = brain_data["comment_style"]
            if val not in VALID_COMMENT_STYLES:
                raise ConfigError(
                    f"Invalid comment_style '{val}'. Valid: {VALID_COMMENT_STYLES}"
                )
            brain.comment_style = val
        if "show_reasoning" in brain_data:
            brain.show_reasoning = brain_data["show_reasoning"].lower() in ("true", "1", "yes")
        if "routing_rules" in brain_data:
            brain.routing_rules = _parse_multiline(brain_data["routing_rules"])
        if "session_instructions" in brain_data:
            brain.session_instructions = _parse_multiline(brain_data["session_instructions"])

    return ZoroConfig(
        sessions=sessions,
        providers=providers,
        brain=brain,
        anthropic_api_key=anthropic_api_key,
        web_port=web_port,
        poll_interval_seconds=poll_interval_seconds,
    )
