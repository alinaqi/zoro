# Active Todos

All todos follow TDD: write failing test -> implement -> pass -> refactor.

---

## Phase 1: Foundation (no external dependencies)

### TODO-001: Project scaffolding — pyproject.toml + conftest
- **Status:** pending
- **Priority:** P0
- **Description:** Create `pyproject.toml` with project metadata, dependencies, dev dependencies (pytest, pytest-asyncio, pytest-cov, ruff, mypy), and a `tests/conftest.py` with shared fixtures.
- **Tests:**
  - `pip install -e ".[dev]"` succeeds
  - `pytest --collect-only` discovers test modules
  - `ruff check .` passes on empty project
- **Validation:** All dev tooling runs without errors.

---

### TODO-002: Config parser — `core/config.py`
- **Status:** pending
- **Priority:** P0
- **Description:** Parse `access.txt` (INI-style) into typed dataclasses: `ZoroConfig`, `SessionConfig`, `ProviderConfig`, `BrainConfig`. Support `[session:X]`, `[provider:X]`, `[zoro]`, `[brain]` sections. Handle hot reload (re-parse on call). BrainConfig supports runtime overrides (in-memory, not persisted).
- **Tests (`tests/test_config.py`):**
  - Parse a valid access.txt with 2 sessions, 2 providers, zoro, and brain sections
  - Parse session with `provider = asana` and `project_ids = 12345,67890` (list splitting)
  - Parse session with `provider = github` and `project_ids = org/repo`
  - Parse `[brain]` section with model, system_prompt, routing_rules, comment_style
  - Multi-line values (routing_rules, session_instructions) parsed correctly
  - Missing `[brain]` section uses sensible defaults (model=claude-sonnet-4-6, comment_style=concise)
  - `brain_config.set_runtime("comment_style", "detailed")` overrides without persisting
  - `brain_config.get("comment_style")` returns runtime override if set, else file value
  - Missing required field raises `ConfigError`
  - Missing `[zoro]` section raises `ConfigError`
  - Unknown provider name raises `ConfigError`
  - Hot reload: modify file, re-parse, get updated values (runtime overrides preserved)
  - Empty file raises `ConfigError`
  - Session referencing unconfigured provider raises `ConfigError`
  - Invalid `review_style` value raises `ConfigError`
  - Invalid `comment_style` value raises `ConfigError`
- **Validation:** All tests pass. Config object has typed access to all fields including brain config.

---

### TODO-003: Database layer — `core/database.py`
- **Status:** pending
- **Priority:** P0
- **Description:** Async SQLite wrapper using aiosqlite. Create tables on init (sessions, tickets, events, memory). CRUD operations for each table. All operations are async.
- **Tests (`tests/test_database.py`):**
  - `init_db()` creates all 4 tables in a fresh in-memory DB
  - `upsert_session()` inserts new session, updates existing
  - `upsert_ticket()` inserts new ticket, updates existing
  - `get_ticket(gid)` returns ticket or None
  - `get_tickets_by_status("queued")` returns only matching tickets
  - `get_tickets_by_session("shopify")` returns only matching tickets
  - `log_event()` inserts event with auto-timestamp
  - `get_events(ticket_gid)` returns events ordered by created_at
  - `set_memory(session, key, value)` upserts key-value pair
  - `get_memory(session)` returns dict of all key-value pairs for session
  - `get_session(name)` returns session or None
  - `get_all_sessions()` returns all sessions
  - `increment_ticket_attempt(gid)` bumps attempt_count by 1
  - Concurrent writes don't corrupt data (run 10 parallel upserts)
- **Validation:** All tests pass against in-memory SQLite.

---

### TODO-004: Ticket provider protocol — `core/providers/base.py`
- **Status:** pending
- **Priority:** P0
- **Description:** Define `TicketProvider` Protocol class and data models: `Ticket`, `TicketDetail`, `TicketComment`, `TicketCategory` (mine/watched/waiting). Define `ProviderFactory` that instantiates the right provider from config.
- **Tests (`tests/test_providers/test_base.py`):**
  - `Ticket` dataclass has required fields: id, name, category, project_id, assignee, url
  - `TicketDetail` extends Ticket with: description, comments list, metadata dict
  - `TicketComment` has: author, text, created_at, is_bot
  - `TicketCategory` enum has: MINE, WATCHED, WAITING
  - A mock class implementing `TicketProvider` protocol passes `isinstance` check via runtime_checkable
  - `ProviderFactory.create("asana", config)` returns AsanaProvider instance
  - `ProviderFactory.create("monday", config)` returns MondayProvider instance
  - `ProviderFactory.create("github", config)` returns GitHubProvider instance
  - `ProviderFactory.create("unknown", config)` raises `ValueError`
- **Validation:** Protocol is runtime-checkable. Factory resolves all three providers.

---

## Phase 2: Ticket Providers

### TODO-005: Asana provider — `core/providers/asana.py`
- **Status:** pending
- **Priority:** P1
- **Description:** Implement `TicketProvider` for Asana using httpx. Poll tasks from configured project GIDs. Categorize as mine/watched/waiting based on assignee and followers. Post comments via stories API.
- **Tests (`tests/test_providers/test_asana.py`):**
  - `poll()` returns tickets categorized correctly (mock API responses)
  - Task assigned to me -> category = MINE
  - Task where I'm follower, not assignee -> category = WATCHED
  - Task with no assignee -> category = WAITING
  - `read_ticket(gid)` returns full TicketDetail with description + comments
  - `post_comment(gid, message)` sends POST to stories endpoint
  - `get_assignee(gid)` returns assignee user GID or None
  - Handles API rate limiting (429 response) with retry
  - Handles invalid token (401) with clear error
  - Handles task not found (404) gracefully
- **Validation:** All tests pass with mocked httpx responses.

---

### TODO-006: Monday.com provider — `core/providers/monday.py`
- **Status:** pending
- **Priority:** P1
- **Description:** Implement `TicketProvider` for Monday.com using GraphQL API via httpx. Map items, person columns, updates to Zoro's model.
- **Tests (`tests/test_providers/test_monday.py`):**
  - `poll()` returns tickets from configured board IDs
  - Item with person column = me -> MINE
  - Item where I'm subscriber -> WATCHED
  - Item with empty person column -> WAITING
  - `read_ticket(id)` returns TicketDetail with updates as comments
  - `post_comment(id, message)` creates an update on the item
  - `get_assignee(id)` returns person column user ID or None
  - Handles API errors (400, 401, 500) gracefully
  - Handles complexity limit exceeded with backoff
- **Validation:** All tests pass with mocked GraphQL responses.

---

### TODO-007: GitHub Issues provider — `core/providers/github.py`
- **Status:** pending
- **Priority:** P1
- **Description:** Implement `TicketProvider` for GitHub Issues using REST API via httpx. Map issues, assignees, mentions to Zoro's model. Repo format: `owner/repo`.
- **Tests (`tests/test_providers/test_github.py`):**
  - `poll()` returns open issues from configured repos
  - Issue assigned to me -> MINE
  - Issue where I'm subscribed/mentioned -> WATCHED
  - Issue with no assignee -> WAITING
  - `read_ticket(id)` returns TicketDetail with issue body + comments
  - `post_comment(id, message)` posts to issue comments endpoint
  - `get_assignee(id)` returns assignee login or None
  - Handles rate limiting (403 with X-RateLimit headers) with retry
  - Handles repo not found (404) gracefully
  - Supports `gh auth token` as auth method
- **Validation:** All tests pass with mocked httpx responses.

---

## Phase 3: Session Management (iTerm2)

### TODO-008: Session state machine — `core/session_manager.py`
- **Status:** pending
- **Priority:** P0
- **Description:** Define `SessionState` enum (idle, busy, error_loop, unreachable) and `ZoroSession` dataclass. Implement state transitions with validation (e.g., can't go from unreachable to busy directly). Track current_ticket_gid, last_ready_at.
- **Tests (`tests/test_session_manager.py`):**
  - Session starts in UNKNOWN state after discovery
  - Transition idle -> busy sets current_ticket_gid
  - Transition busy -> idle clears current_ticket_gid, sets last_ready_at
  - Transition busy -> error_loop preserves current_ticket_gid
  - Transition error_loop -> idle (re-approach succeeded)
  - Transition error_loop -> busy (re-approach, new angle)
  - Invalid transition raises `InvalidTransitionError`
  - `is_available()` returns True only when idle
  - Session discovery matches tab names from config
  - Unmatched tabs are ignored (not tracked)
- **Validation:** State machine enforces valid transitions. All tests pass.

---

### TODO-009: iTerm2 manager — `core/iterm_manager.py`
- **Status:** pending
- **Priority:** P0
- **Description:** Wrapper around iTerm2 Python API. Discover tabs, match to config, read screen output (streamer + scrollback), send text. Maintain rolling 500-line buffer per session.
- **Tests (`tests/test_iterm_manager.py`):**
  - `discover()` matches tabs by name to config sessions (mock iTerm2 app)
  - `discover()` ignores tabs not in config
  - `read_buffer(name)` returns last N lines from rolling buffer
  - `send_text(name, message)` calls `async_send_text` with message + newline
  - Buffer does not exceed 500 lines (insert 600, get 500)
  - `READY FOR NEW TASKS` in screen output triggers callback
  - Stream watcher creates one async task per session
  - Handles session disconnect gracefully (tab closed)
- **Validation:** All tests pass with mocked iTerm2 API objects.

---

## Phase 4: Brain (Claude Agent SDK)

### TODO-010: Prompt builder — `brain/prompt_builder.py`
- **Status:** pending
- **Priority:** P1
- **Description:** Build structured ticket prompts for Claude Code sessions. Format ticket name, GID, URL, priority, description, recent comments, and instructions into the template from spec section 4.2.
- **Tests (`tests/test_prompt_builder.py`):**
  - Builds prompt with all fields populated
  - Handles missing optional fields (no priority, no comments)
  - Includes dispute context when provided
  - Includes re-approach context when provided
  - Output contains `READY FOR NEW TASKS` instruction
  - Output contains claude-bootstrap pipeline instruction
  - Truncates very long descriptions (> 5000 chars) with note
  - Formats multiple comments with author + timestamp
- **Validation:** All tests pass. Prompts match expected template.

---

### TODO-011: Router — `brain/router.py`
- **Status:** pending
- **Priority:** P1
- **Description:** Route tickets to sessions. Match ticket's project/board/repo ID to session config. Handle ambiguous matches (ticket in multiple projects), unroutable tickets.
- **Tests (`tests/test_router.py`):**
  - Ticket with project_id matching one session -> routes to that session
  - Ticket with project_id matching no session -> returns unroutable result
  - Ticket matching two sessions -> routes to first match with note
  - Multiple tickets for same session -> queued in order
  - Ticket already in_progress for session -> not re-queued
  - Routes correctly across different providers (asana ticket to asana session)
  - Ticket from provider X cannot route to session configured for provider Y
- **Validation:** All tests pass. Routing is deterministic.

---

### TODO-012: Error loop reviewer — `brain/reviewer.py`
- **Status:** pending
- **Priority:** P1
- **Description:** Analyze session buffers for error loops. Implement three heuristics: repeated error strings, stale busy state, no file changes. On detection, use Claude Agent SDK to diagnose and decide re-approach vs escalate. Enforce max 2 re-approach attempts.
- **Tests (`tests/test_reviewer.py`):**
  - Same error 3x in last 100 lines -> detected as error loop
  - Same error 2x -> not detected (below threshold)
  - Session busy > 30 min with no comment -> detected
  - Session busy 20 min with recent comment -> not detected
  - No file changes > 20 min while busy -> detected
  - First detection -> re-approach attempt 1
  - Second detection on same ticket -> re-approach attempt 2
  - Third detection -> escalate (no more re-approaches)
  - Escalation posts comment + flags in web cockpit
  - Re-approach sends corrective prompt to session
- **Validation:** All tests pass. Heuristics trigger correctly.

---

### TODO-013: Agent setup — `brain/agent.py`
- **Status:** pending
- **Priority:** P1
- **Description:** Initialize Claude Agent SDK with Zoro's tools: read_session_buffer, send_to_session, post_ticket_comment, read_ticket, read_access_txt, update_zoro_memory, get_zoro_memory, get_brain_config, set_brain_config. Use `[brain]` config for model selection, system_prompt, and max_tokens. Support cockpit command parsing.
- **Tests (`tests/test_agent.py`):**
  - Agent initializes with all 9 tools registered
  - Agent uses model from brain config (not hardcoded)
  - Agent uses system_prompt from brain config
  - Agent uses max_tokens from brain config
  - `read_session_buffer` tool returns buffer content from session manager
  - `send_to_session` tool calls iterm_manager.send_text
  - `post_ticket_comment` tool calls the correct provider's post_comment
  - `read_ticket` tool calls the correct provider's read_ticket
  - `read_access_txt` tool returns current config (API keys redacted)
  - `update_zoro_memory` tool writes to database
  - `get_zoro_memory` tool reads from database
  - `get_brain_config` tool returns current brain config
  - `set_brain_config` tool updates runtime config
  - Agent handles tool errors gracefully (returns error message, doesn't crash)
  - Cockpit command "status" returns session states via brain
  - Cockpit command "send shopify hello" calls send_to_session
  - Cockpit command "route 12345 to zenhive" triggers reroute
  - Cockpit command "brain set comment_style detailed" updates runtime config
  - Natural language "what's shopify working on?" is interpreted correctly
  - routing_rules from brain config are included in routing context
  - comment_style from brain config affects how ticket comments are formatted
  - review_style from brain config affects error diagnosis output
- **Validation:** All tests pass with mocked dependencies.

---

## Phase 5: Scheduler & Orchestration

### TODO-014: Scheduler — `core/scheduler.py`
- **Status:** pending
- **Priority:** P0
- **Description:** Main poll loop. On each cycle: reload config, poll all providers, route new tickets, dequeue tickets to idle sessions, run error loop checks, run review nudge checks. Manage the ticket queue in SQLite.
- **Tests (`tests/test_scheduler.py`):**
  - Poll cycle discovers new tickets and inserts into DB
  - New ticket for idle session -> immediately dispatched
  - New ticket for busy session -> queued
  - Session becomes idle -> next queued ticket dispatched
  - Duplicate ticket (same GID) not re-inserted
  - Updated ticket (same GID, new comments) triggers re-read
  - Error loop check runs on each cycle
  - Review nudge check runs on each cycle
  - Config hot reload picks up new session added to access.txt
  - Poll interval respected (no tight loop)
- **Validation:** All tests pass. Full cycle works end-to-end with mocks.

---

### TODO-015: Dispute handler
- **Status:** pending
- **Priority:** P2
- **Description:** Detect human comments on completed tickets that suggest work is incomplete. Read ticket thread + session buffer. Use Claude brain to decide: re-queue or clarify. Max 2 attempts then escalate.
- **Tests:**
  - Human comment after completion -> triggers dispute flow
  - Bot comment after completion -> ignored
  - Brain says "real gap" -> ticket re-queued with dispute context
  - Brain says "misunderstanding" -> clarification comment posted
  - Second dispute on same ticket -> escalate
  - Dispute context prepended to re-queued ticket prompt
- **Validation:** All tests pass.

---

### TODO-016: Review nudge system
- **Status:** pending
- **Priority:** P2
- **Description:** On each poll, scan done tickets. If no human review after nudge_threshold (24h default), post nudge comment tagging reviewer. Second nudge at escalate_threshold (48h). Third -> flag as overdue, stop nudging.
- **Tests:**
  - Done ticket with no human response after 24h -> first nudge posted
  - Done ticket with human response -> no nudge
  - First nudge already sent, 48h passed -> second nudge (more urgent)
  - Two nudges sent -> flag as REVIEW OVERDUE, no more nudges
  - Nudge tags correct person (reviewer field, then creator, then followers)
  - PR merged on GitHub counts as reviewed
  - Task marked complete by human counts as reviewed
  - Configurable thresholds from access.txt
- **Validation:** All tests pass.

---

## Phase 6: Web Cockpit

### TODO-017: FastAPI server — `web/server.py`
- **Status:** pending
- **Priority:** P1
- **Description:** FastAPI app serving the cockpit. REST endpoints for data + command endpoints that delegate to Zoro's brain. POST /chat handles both natural language and structured commands. Serve static index.html. CORS for local dev.
- **Tests (`tests/test_web/test_server.py`):**
  - GET /sessions returns all sessions with state
  - GET /tickets returns all tickets with status
  - GET /tickets?status=queued filters correctly
  - GET /events?ticket_gid=X returns events for ticket
  - POST /chat with message returns Zoro brain response
  - POST /chat with command "status" returns formatted session states
  - POST /chat with command "send shopify fix the bug" dispatches to session
  - POST /chat with command "brain set comment_style detailed" updates config
  - POST /chat with command "config show" returns redacted config
  - POST /sessions/{name}/send sends message to session
  - POST /sessions/{name}/pause stops dispatching to session
  - POST /sessions/{name}/resume re-enables dispatching
  - POST /tickets/{gid}/reroute moves ticket to different session
  - POST /tickets/{gid}/skip removes ticket from queue
  - POST /tickets/{gid}/retry re-queues a failed ticket
  - POST /tickets/{gid}/escalate manually escalates
  - POST /tickets/{gid}/nudge triggers review nudge
  - POST /tickets/{gid}/kill cancels in-progress ticket
  - POST /sessions/{name}/force-idle sets session to idle
  - POST /config/reload forces config hot-reload
  - GET /brain/config returns current brain config
  - PUT /brain/config updates brain config at runtime
  - GET / serves index.html
  - Invalid session name returns 404
  - Invalid ticket GID returns 404
- **Validation:** All tests pass using FastAPI TestClient.

---

### TODO-018: WebSocket streaming — `web/websocket.py`
- **Status:** pending
- **Priority:** P1
- **Description:** WebSocket endpoint that streams live session output to the cockpit. Client subscribes to a session name, receives lines as they appear. Broadcast mechanism from session watcher.
- **Tests (`tests/test_web/test_websocket.py`):**
  - Client connects and subscribes to session -> receives output
  - Multiple clients can subscribe to same session
  - Client switches session -> stops old stream, starts new
  - Disconnected client is cleaned up
  - Broadcast sends to all subscribed clients
  - Large buffer doesn't block WebSocket
- **Validation:** All tests pass.

---

### TODO-019: Cockpit UI — `web/static/index.html`
- **Status:** pending
- **Priority:** P2
- **Description:** Single-page HTML/CSS/JS cockpit. Left sidebar: session list with states, ticket queue count. Main area: live session output stream or ticket detail. Bottom: chat input for talking to Zoro. Toast notifications.
- **Tests:**
  - Sessions list renders with correct states (manual/visual)
  - Clicking session switches output stream
  - Chat input sends message and displays response
  - Toast appears on ticket completion / error loop / PR created
  - Queue count updates in real time
  - Manual override buttons work (re-route, skip, force-idle, send message)
- **Validation:** UI renders correctly, WebSocket streams live data.

---

## Phase 7: Entry Point & Integration

### TODO-020: Main entry point — `zoro.py`
- **Status:** pending
- **Priority:** P0
- **Description:** iTerm2 long-running daemon entry point. Startup sequence: parse config, init DB, discover sessions, inject CLAUDE.md sections, start poller + watchers + web server via asyncio.gather. Register status bar component.
- **Tests:**
  - Startup sequence executes in correct order (mock all components)
  - CLAUDE.md injection appends Zoro section if not present
  - CLAUDE.md injection skips if Zoro section already present
  - Status bar component registered with correct format
  - All concurrent tasks started (poller, watchers, web server)
  - Graceful shutdown on iTerm2 disconnect
- **Validation:** Full integration test with all mocked externals.

---

### TODO-021: Installation script — `install.sh`
- **Status:** pending
- **Priority:** P1
- **Description:** One-command installer as specified in spec section 13. Detect prerequisites, check iTerm2 API, create directories, set up Full Environment script, interactive config, validate installation. Also create `uninstall.sh`.
- **Tests:**
  - Script detects missing Python and offers install
  - Script detects missing iTerm2 and aborts
  - Script creates correct directory structure
  - Script generates valid access.txt from prompts
  - Script validates API keys before writing config
  - `--update` mode preserves existing access.txt
  - `uninstall.sh` removes AutoLaunch folder and Zoro CLAUDE.md sections
- **Validation:** Fresh install on clean system produces working setup.

---

## Phase 8: End-to-End

### TODO-022: Integration tests
- **Status:** pending
- **Priority:** P1
- **Description:** End-to-end tests that exercise the full flow: ticket appears -> routed -> dispatched to session -> session completes -> ticket marked done. Use mocked externals but real SQLite + real scheduler logic.
- **Tests:**
  - Full normal flow: poll -> route -> dispatch -> READY signal -> done
  - Error loop flow: poll -> dispatch -> error detected -> re-approach -> done
  - Dispute flow: done -> human comment -> re-queue -> done
  - Nudge flow: done -> 24h silence -> nudge posted
  - Multi-provider: asana ticket + github ticket routed to different sessions simultaneously
  - Queue ordering: 3 tickets for busy session, dispatched FIFO on idle
- **Validation:** All integration tests pass.
