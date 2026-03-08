# CLAUDE.md

## Skills
Read and follow these skills before writing any code:
- .claude/skills/base.md
- .claude/skills/security.md
- .claude/skills/project-tooling.md
- .claude/skills/session-management.md
- .claude/skills/commit-hygiene.md
- .claude/skills/credentials.md
- .claude/skills/iterative-development.md
- .claude/skills/python.md
- .claude/skills/llm-patterns.md
- .claude/skills/ai-models.md
- .claude/skills/agentic-development.md
- .claude/skills/database-schema.md
- .claude/skills/ui-web.md
- .claude/skills/ui-testing.md
- .claude/skills/user-journeys.md

## Project Overview
Zoro is an always-on autonomous engineering manager that runs as an iTerm2 Python extension. It monitors ticket providers (Asana, Monday.com, GitHub Issues), routes work to the correct Claude Code session running in iTerm2 tabs, supervises execution, detects failure loops, and surfaces a single web cockpit (localhost:7070) for human oversight. Each Claude Code session is a self-contained executioner that follows the claude-bootstrap pipeline. Zoro is the orchestrator above them all — built on the Claude Agent SDK.

## Tech Stack
- Language: Python 3.10+
- Framework: FastAPI (web cockpit), iTerm2 Python API (session management)
- AI: Claude Agent SDK (Zoro's brain for routing, error diagnosis, disputes)
- Database: SQLite via aiosqlite (zoro.db — sessions, tickets, events, memory)
- Transport: WebSocket (live session streaming to cockpit)
- Ticket Providers: Asana REST API, Monday.com GraphQL API, GitHub REST/GraphQL API
- Deployment: Local — iTerm2 AutoLaunch Full Environment script

## Architecture
```
ZORO PROCESS (iTerm2 Python Extension)
  ├── Ticket Poller (multi-provider: Asana / Monday / GitHub)
  ├── Claude Agent SDK Brain (routing, error review, disputes, cockpit chat)
  ├── Web Cockpit (FastAPI + WebSocket on localhost:7070)
  └── SQLite (zoro.db)
        │
        │ iTerm2 Python API
        ▼
  iTerm2 Tabs (one per project, each running Claude Code)
```

## Key Commands
```bash
# Verify all CLI tools are working
./scripts/verify-tooling.sh

# Install dependencies
pip install -e ".[dev]"

# Run tests
pytest

# Run tests with coverage
pytest --cov=core --cov=brain --cov=web

# Lint
ruff check .

# Type check
mypy core/ brain/ web/

# Format
ruff format .

# Security check
./scripts/security-check.sh
```

## File Structure
```
~/zoro/
├── access.txt              # master config (sessions, provider keys)
├── zoro.db                 # SQLite state
├── zoro.py                 # main entry point (iTerm2 extension)
├── requirements.txt
├── pyproject.toml
│
├── core/
│   ├── config.py           # access.txt parser
│   ├── database.py         # SQLite operations
│   ├── iterm_manager.py    # iTerm2 API: read/write sessions
│   ├── session_manager.py  # session state machine
│   ├── scheduler.py        # poll loop, queue management
│   └── providers/
│       ├── base.py         # TicketProvider protocol + Ticket model
│       ├── asana.py        # Asana REST wrapper
│       ├── monday.py       # Monday.com GraphQL wrapper
│       └── github.py       # GitHub Issues REST/GraphQL wrapper
│
├── brain/
│   ├── agent.py            # Claude Agent SDK setup + tools
│   ├── router.py           # ticket → session routing logic
│   ├── reviewer.py         # error loop diagnosis
│   └── prompt_builder.py   # builds structured ticket prompts
│
├── web/
│   ├── server.py           # FastAPI app
│   ├── websocket.py        # live session stream to browser
│   └── static/
│       └── index.html      # single-page cockpit UI
│
├── skills/
│   └── zoro-signal.md      # the CLAUDE.md skill injected per session
│
└── tests/
    ├── conftest.py
    ├── test_config.py
    ├── test_database.py
    ├── test_providers/
    │   ├── test_base.py
    │   ├── test_asana.py
    │   ├── test_monday.py
    │   └── test_github.py
    ├── test_session_manager.py
    ├── test_scheduler.py
    ├── test_router.py
    ├── test_reviewer.py
    ├── test_prompt_builder.py
    ├── test_agent.py
    └── test_web/
        ├── test_server.py
        └── test_websocket.py
```

## Documentation
- `docs/` - Technical documentation
- `_project_specs/` - Project specifications and todos
- `zoro-spec.md` - Full system specification

## Atomic Todos
All work is tracked in `_project_specs/todos/`:
- `active.md` - Current work
- `backlog.md` - Future work
- `completed.md` - Done (for reference)

Every todo must have validation criteria and test cases. We follow TDD strictly:
1. Write failing tests first
2. Implement minimum code to pass
3. Refactor

## Session Management

### State Tracking
Maintain session state in `_project_specs/session/`:
- `current-state.md` - Live session state (update every 15-20 tool calls)
- `decisions.md` - Key architectural/implementation decisions (append-only)
- `code-landmarks.md` - Important code locations for quick reference
- `archive/` - Past session summaries

### Resuming Work
When starting a new session:
1. Read `_project_specs/session/current-state.md`
2. Check `_project_specs/todos/active.md`
3. Review recent entries in `decisions.md` if context needed
4. Continue from "Next Steps" in current-state.md

## Project-Specific Patterns

### Provider Abstraction
All ticket providers implement the `TicketProvider` protocol defined in `core/providers/base.py`. Never call provider-specific APIs directly from brain/ or web/ — always go through the protocol.

### Signal Convention
Sessions signal readiness with the exact string `READY FOR NEW TASKS` on its own line. This is the primary IPC mechanism between Zoro and Claude Code sessions.

### Error Loop Heuristics
- Same error string >= 3 times in last 100 lines
- Session busy > 30 min with no ticket comment posted
- No file changes in repo > 20 min while busy
- Max 2 re-approach attempts per ticket, then escalate

### Config Hot Reload
`access.txt` is re-read on every poll cycle. No restart needed to add/modify sessions or providers.

### Testing Conventions
- All tests use pytest + pytest-asyncio
- Mock external APIs (iTerm2, Asana, Monday, GitHub, Anthropic) — never hit real services in tests
- Use `aiosqlite` with in-memory databases for DB tests
- Fixtures in `conftest.py` for common test data (sample tickets, sessions, config)
