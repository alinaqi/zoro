# Code Landmarks

## Spec
- `zoro-spec.md` — Full system specification (sections 1-14)

## Entry Point
- `zoro.py` — iTerm2 extension main (to be created)

## Core
- `core/config.py` — access.txt parser
- `core/database.py` — SQLite operations
- `core/providers/base.py` — TicketProvider protocol
- `core/session_manager.py` — session state machine
- `core/scheduler.py` — poll loop + queue

## Brain
- `brain/agent.py` — Claude Agent SDK + tools
- `brain/router.py` — ticket routing
- `brain/reviewer.py` — error loop diagnosis

## Web
- `web/server.py` — FastAPI cockpit
- `web/static/index.html` — cockpit UI
