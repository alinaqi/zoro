# ZORO — System Specification v1.0
*The Claude Code King. One brain. Many swords.*

---

## 1. Vision

Zoro is an always-on autonomous engineering manager that runs as an iTerm2 Python extension. It monitors Asana, routes work to the correct Claude Code session, supervises execution, detects failure loops, and surfaces a single web cockpit for human oversight. Each Claude Code session is a self-contained executioner that follows the claude-bootstrap pipeline. Zoro is the orchestrator above them all — built on the Claude Agent SDK.

---

## 2. System Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                        ZORO PROCESS                          │
│                  (iTerm2 Python Extension)                    │
│                                                              │
│  ┌──────────────┐  ┌───────────────┐  ┌──────────────────┐  │
│  │ Asana Poller │  │ Claude Agent  │  │   Web Cockpit    │  │
│  │  (mine /     │  │   (SDK brain) │  │  localhost:7070  │  │
│  │  watched /   │  │               │  │                  │  │
│  │  waiting)    │  │  routes work  │  │  your interface  │  │
│  └──────┬───────┘  └───────┬───────┘  └────────┬─────────┘  │
│         └──────────────────┼────────────────────┘            │
│                            │                                  │
│              ┌─────────────▼────────────┐                    │
│              │      SQLite (zoro.db)    │                    │
│              │  tickets · sessions ·   │                    │
│              │  events · memory        │                    │
│              └─────────────────────────┘                    │
└────────────────────────┬────────────────────────────────────┘
                         │  iTerm2 Python API
          ┌──────────────┼──────────────┐
          ▼              ▼              ▼
    ┌──────────┐  ┌──────────┐  ┌──────────┐
    │  iTerm   │  │  iTerm   │  │  iTerm   │
    │  Tab 1   │  │  Tab 2   │  │  Tab 3   │
    │ shopify  │  │ zenloop  │  │ zenhive  │
    │  claude  │  │  claude  │  │  claude  │
    │   code   │  │   code   │  │   code   │
    │(own mem) │  │(own mem) │  │(own mem) │
    └──────────┘  └──────────┘  └──────────┘
```

---

## 3. Configuration — `access.txt`

Located at `~/zoro/access.txt`. Zoro reads this on startup and on every poll cycle (hot reload). Format is structured sections:

```
[session:shopify]
iterm_tab_name = shopify
repo_path = ~/projects/shopify
provider = asana
project_ids = 12345678,98765432
description = Shopify storefront and backend

[session:zenloop]
iterm_tab_name = zenloop
repo_path = ~/projects/zenloop
provider = monday
project_ids = 11111111
description = NPS survey platform, React frontend + Django backend

[session:zenhive]
iterm_tab_name = zenhive
repo_path = ~/projects/zenhive
provider = github
project_ids = org/zenhive
description = Community platform

# ── Ticket Providers ──────────────────────────────
# Configure one or more. Only providers referenced by sessions need to be set up.

[provider:asana]
personal_access_token = <your_asana_pat>
my_user_gid = <your_asana_user_gid>
workspace_gid = <your_workspace_gid>

[provider:monday]
api_token = <your_monday_api_token>
my_user_id = <your_monday_user_id>

[provider:github]
token = <your_github_pat>
username = <your_github_username>

# ── General ───────────────────────────────────────

[zoro]
anthropic_api_key = <your_anthropic_key>
web_port = 7070
poll_interval_seconds = 120

# ── Brain Configuration ───────────────────────────
# Customize how Zoro thinks, routes, and communicates.

[brain]
model = claude-sonnet-4-6
max_tokens = 4096

# System prompt prepended to all brain invocations.
# Use this to set Zoro's personality, domain knowledge, or constraints.
system_prompt = You are Zoro, an autonomous engineering manager. You are direct, precise, and ship-focused. You never waste tokens on pleasantries. When reviewing errors, you think like a senior engineer. When posting to tickets, you are professional and concise.

# Routing rules — override or supplement automatic project-ID matching.
# Format: condition -> action (one per line)
# These are evaluated by the brain as natural language instructions.
routing_rules =
  If a ticket mentions "urgent" or "hotfix", prioritize it above the queue.
  If a ticket is labeled "design-only", skip it and post a comment explaining why.
  Never auto-pick-up tickets tagged "needs-discussion".

# Error loop review style
review_style = technical
# Options: technical (stack traces, code-level), high-level (summary for PMs), balanced

# Comment style for ticket updates
comment_style = concise
# Options: concise (1-3 sentences), detailed (full analysis), bullet (bullet points only)

# Whether Zoro should explain its reasoning in ticket comments
show_reasoning = false

# Custom instructions appended to every ticket prompt sent to Claude Code sessions
session_instructions =
  Always run the existing test suite before writing new tests.
  Prefer small, focused PRs over large ones.
```

---

## 4. Core Components

### 4.1 Ticket Poller (Multi-Provider)

Zoro supports multiple ticket providers through a unified provider interface. Each provider implements the same contract: poll for tickets, categorize them, post comments, and read ticket context.

**Supported providers:**

| Provider | API | Config Section |
|---|---|---|
| **Asana** | Asana REST API | `[provider:asana]` |
| **Monday.com** | Monday GraphQL API | `[provider:monday]` |
| **GitHub Issues** | GitHub REST / GraphQL API | `[provider:github]` |

Each provider maps its native concepts to Zoro's universal model:

| Zoro Concept | Asana | Monday.com | GitHub Issues |
|---|---|---|---|
| Ticket | Task | Item | Issue |
| Assigned to me | Assignee = me | Person column = me | Assignee = me |
| Follower / Watched | I'm a follower | I'm a subscriber | I'm mentioned / subscribed |
| Unassigned / Waiting | No assignee | Person column empty | No assignee |
| Comment | Story (comment type) | Update | Issue comment |
| Project / Board | Project GID | Board ID | Repository (owner/repo) |
| Status | Custom field or section | Status column | Open / Closed + Labels |

Runs every `poll_interval_seconds`. Fetches three ticket categories:

| Category | Definition | Zoro Action |
|---|---|---|
| **Mine** | Assigned to me | Full execution: analyze → code → PR |
| **Watched** | I am a follower, not assignee | Monitor, post analysis comments |
| **Waiting** | No assignee | Post availability comment, await PM assignment |

Routing logic:
1. Match ticket's project/board/repo → `access.txt` session mapping
2. If no match → Zoro posts comment: "I can't route this ticket. No session mapped to project `{project_name}`."
3. Ambiguous match (ticket in 2 projects) → assign to first match, note it in comment

**Provider interface contract:**

```python
class TicketProvider(Protocol):
    async def poll(self) -> list[Ticket]:
        """Fetch all relevant tickets (mine, watched, waiting)."""

    async def read_ticket(self, ticket_id: str) -> TicketDetail:
        """Full ticket with description, comments, metadata."""

    async def post_comment(self, ticket_id: str, message: str) -> None:
        """Post a comment/update to the ticket."""

    async def get_assignee(self, ticket_id: str) -> str | None:
        """Return the current assignee's user ID, or None."""
```

Each provider lives in its own module (`core/providers/asana.py`, `core/providers/monday.py`, `core/providers/github.py`) and is loaded based on `access.txt` config.

### 4.2 Session Manager (iTerm2 API)

Manages the lifecycle of Claude Code sessions via the iTerm2 Python API.

**Session Discovery:**
- On startup, scans all open iTerm tabs
- Matches tab titles to `access.txt` `iterm_tab_name` values
- Records session state: `active | idle | busy | error_loop | unreachable`

**Ready Signal Detection:**
Zoro watches each session's output stream for the exact string:
```
READY FOR NEW TASKS
```
When detected → session state → `idle` → Zoro dequeues next ticket for that session.

**Sending a Ticket to a Session:**
Zoro sends a structured prompt via iTerm2 keystrokes:
```
In a sub-agent, work on the following Asana ticket:

TICKET: {ticket_name}
GID: {ticket_gid}
URL: {ticket_permalink}
PRIORITY: {priority}

DESCRIPTION:
{ticket_notes}

CONTEXT:
{recent_comments_summary}

INSTRUCTIONS:
- Follow the claude-bootstrap pipeline: Spec → Tests → Fail → Implement → Pass → Review → Security → PR
- Post a ticket comment at every pipeline stage transition
- When complete, post a final ticket comment with PR URL
- End your session output with exactly: READY FOR NEW TASKS
- If you are blocked at any point, post your specific question to Asana and still end with: READY FOR NEW TASKS
```

**Output Streaming:**
Zoro maintains a rolling 500-line buffer per session. This buffer is used by:
- Ready signal detection
- Error loop detection
- The web cockpit live view
- Zoro's reviewer brain when invoked

### 4.3 Claude Agent SDK Brain

Zoro's own intelligence. Fully configurable via `[brain]` section in `access.txt`.

**Used for:**

1. **Ticket routing decisions** — when mapping is ambiguous, applies `routing_rules`
2. **Error loop review** — reads session buffer, diagnoses with `review_style`, re-prompts
3. **Dispute resolution** — PM said "not done"; Zoro reads context and decides to re-trigger or escalate
4. **Web cockpit chat + commands** — you talking directly to Zoro or issuing commands
5. **Ticket comments** — formatted per `comment_style`, with optional `show_reasoning`

**Configuration (all from `[brain]` in access.txt):**

| Setting | Default | Purpose |
|---|---|---|
| `model` | `claude-sonnet-4-6` | Which Claude model Zoro's brain uses |
| `max_tokens` | `4096` | Max response tokens per brain invocation |
| `system_prompt` | (built-in) | Personality and behavioral instructions |
| `routing_rules` | (none) | Natural language rules evaluated during routing |
| `review_style` | `balanced` | How error diagnoses are written: technical / high-level / balanced |
| `comment_style` | `concise` | How ticket comments are formatted: concise / detailed / bullet |
| `show_reasoning` | `false` | Include Zoro's reasoning chain in ticket comments |
| `session_instructions` | (none) | Extra instructions appended to every ticket prompt |

All brain config can be changed at runtime via the cockpit (`brain set <key> <value>`) without restarting Zoro. Runtime changes are not persisted — edit `access.txt` for permanent changes.

**Zoro's agent tools:**
- `read_session_buffer(session_name)` — last N lines of iTerm output
- `send_to_session(session_name, message)` — inject message into iTerm tab
- `post_ticket_comment(ticket_id, message)` — post to ticket (any provider)
- `read_ticket(ticket_id)` — full ticket with comments (any provider)
- `read_access_txt()` — current config (keys redacted)
- `update_zoro_memory(session_name, key, value)` — write to SQLite
- `get_zoro_memory(session_name)` — read session state from SQLite
- `get_brain_config()` — current brain configuration
- `set_brain_config(key, value)` — update brain config at runtime

### 4.4 Error Loop Detector

Runs passively on each session buffer on every poll cycle.

**Detection heuristics:**
- Same error string appears ≥ 3 times in last 100 lines
- Session has been in `busy` state for > 30 minutes with no Asana comment posted
- No new file changes in repo for > 20 minutes while session is busy

**On detection:**
1. Session state → `error_loop`
2. Zoro's Claude brain reads the full buffer
3. Brain determines: re-approach (new angle prompt) or escalate
4. If re-approach → sends corrective sub-agent instruction to session
5. If escalate → posts blocking question to Asana ticket + notifies web cockpit
6. Logs full diagnosis to SQLite `events` table

**Re-approach limit:** max 2 re-approach attempts per ticket. After that, always escalate.

### 4.5 Dispute Handler

Triggered when:
- Asana ticket has a new human comment after Claude Code marked it done
- Comment is not from Zoro/bot and suggests work is incomplete

**Flow:**
1. Zoro reads full ticket thread + session buffer for that ticket
2. Claude brain analyzes: is this a legitimate gap or a misunderstanding?
3. If legitimate gap → re-queue ticket to same session with dispute context prepended
4. If misunderstanding → Zoro posts a clarifying comment to Asana
5. Re-queue is counted as attempt 2. After 2 failed attempts → escalate to human with full analysis

### 4.6 Web Cockpit (localhost:7070)

Single-page app, served by Zoro's built-in FastAPI server.

**Layout:**
```
┌─────────────────────────────────────────────────────┐
│  🗡️ ZORO                              [live • 14:32] │
├──────────────┬──────────────────────────────────────┤
│  SESSIONS    │  COCKPIT                              │
│              │                                       │
│  ● shopify   │  [session output stream / chat]       │
│    idle      │                                       │
│              │                                       │
│  ◉ zenloop   │                                       │
│    busy      │                                       │
│    ticket #X │                                       │
│              │                                       │
│  ⚠ zenhive   │                                       │
│    error_loop│                                       │
│              ├───────────────────────────────────────┤
│  QUEUE       │  > type here to talk to Zoro...       │
│  3 pending   └───────────────────────────────────────┘
└──────────────┘
```

**Features:**
- Click any session → see its live output stream
- Click any queued ticket → see its full ticket context
- Chat input → talks to Zoro's Claude brain (full agent with all tools)
- Manual overrides: re-route ticket, skip ticket, force-idle a session, send direct message to session
- Toast notifications: ticket completed, error loop detected, PR created, dispute triggered

**Cockpit Commands:**

The chat input is not just for conversation — it accepts direct commands. Users can type natural language or structured commands. Zoro's brain interprets both.

| Command | What it does |
|---|---|
| `send <session> <message>` | Inject a message directly into a Claude Code session |
| `status` | Show all sessions, their states, current tickets, and queue depth |
| `queue` | Show the full ticket queue with priorities |
| `route <ticket_gid> to <session>` | Manually route/reroute a ticket to a specific session |
| `skip <ticket_gid>` | Remove a ticket from the queue (won't be picked up) |
| `pause <session>` | Stop dispatching new tickets to a session (current work continues) |
| `resume <session>` | Re-enable dispatching to a paused session |
| `force-idle <session>` | Reset a stuck session to idle (use with caution) |
| `retry <ticket_gid>` | Re-queue a failed/escalated ticket for another attempt |
| `escalate <ticket_gid>` | Manually escalate a ticket (posts to ticket + flags in cockpit) |
| `config reload` | Force hot-reload of access.txt without waiting for next poll |
| `config show` | Display current running configuration (keys redacted) |
| `brain set <key> <value>` | Update a brain config value at runtime (not persisted to file) |
| `events <ticket_gid>` | Show full event audit trail for a ticket |
| `buffer <session>` | Show the last 100 lines of a session's output buffer |
| `nudge <ticket_gid>` | Manually trigger a review nudge for a completed ticket |
| `kill <ticket_gid>` | Cancel an in-progress ticket (sends interrupt, marks as cancelled) |

Natural language also works — Zoro's brain parses intent:
- "What's shopify working on?" → reads session state + current ticket
- "Why did zenloop fail?" → reads error loop events + buffer, gives diagnosis
- "Move ticket 12345 to zenhive" → reroutes
- "Stop sending work to shopify for now" → pauses session
- "Show me everything that happened with ticket 99999" → full event timeline
- "Change the comment style to detailed" → runtime brain config update

---

## 5. SQLite Schema (`~/zoro/zoro.db`)

```sql
-- known sessions from access.txt
CREATE TABLE sessions (
    name          TEXT PRIMARY KEY,
    iterm_tab     TEXT,
    repo_path     TEXT,
    state         TEXT,   -- idle|busy|error_loop|unreachable
    current_ticket_gid TEXT,
    last_ready_at TIMESTAMP,
    updated_at    TIMESTAMP
);

-- all tickets Zoro has seen
CREATE TABLE tickets (
    gid           TEXT PRIMARY KEY,
    name          TEXT,
    category      TEXT,   -- mine|watched|waiting
    session_name  TEXT,
    status        TEXT,   -- queued|in_progress|done|escalated|disputed
    attempt_count INTEGER DEFAULT 0,
    pr_url        TEXT,
    first_seen_at TIMESTAMP,
    last_updated  TIMESTAMP
);

-- full audit trail
CREATE TABLE events (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    ticket_gid    TEXT,
    session_name  TEXT,
    event_type    TEXT,   -- routed|started|comment_posted|error_loop|re_approach|escalated|dispute|done
    payload       TEXT,   -- JSON blob
    created_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Zoro's working memory per session (key-value)
CREATE TABLE memory (
    session_name  TEXT,
    key           TEXT,
    value         TEXT,
    updated_at    TIMESTAMP,
    PRIMARY KEY (session_name, key)
);
```

---

## 6. CLAUDE.md Zoro Extension

Zoro injects this block into each project's `CLAUDE.md` on startup (appended if not already present):

```markdown
## Zoro Integration

You are operating under Zoro, an autonomous engineering manager.

**Required conventions:**
- When you have completed all work and are ready for a new task, output exactly:
  `READY FOR NEW TASKS`
  on its own line.
- Post a ticket comment at each pipeline stage using the project's MCP or CLI tool available in this project.
- If you are blocked and cannot proceed, post your specific question as a ticket comment, then output `READY FOR NEW TASKS`.
- Do not wait for human input inside a session — always surface blocks to Asana and signal ready.
```

---

## 7. Ticket Processing Flows

### 7.1 Normal Flow (Mine tickets)

```
Asana poll detects new/updated ticket assigned to me
    │
    ▼
Route to session (match project → access.txt)
    │
    ▼
Is session idle? (last output = "READY FOR NEW TASKS")
    ├─ NO → enqueue ticket in SQLite, wait for READY signal
    └─ YES
         │
         ▼
      Send structured ticket prompt to iTerm session
         │
         ▼
      Claude Code executes claude-bootstrap pipeline:
      Spec → Tests → Fail → Implement → Pass → Review → Security → PR
         │
         ▼
      Posts Asana comment at each stage
         │
         ▼
      PR created → posts to Asana
         │
         ▼
      Outputs: READY FOR NEW TASKS
         │
         ▼
      Zoro updates ticket status → done
      Zoro dequeues next ticket for session
```

### 7.2 Watched Ticket Flow

```
Ticket where I am follower, not assignee
    │
    ▼
Zoro's brain reads full ticket context
    │
    ▼
Posts analysis comment to Asana:
  "Zoro analysis: [summary of what needs doing,
   risk flags, suggestions for assignee]"
    │
    ▼
Monitors for updates. If assignee gets stuck
and mentions me → re-analyze and post updated comment
```

### 7.3 Waiting Ticket Flow

```
Ticket with no assignee
    │
    ▼
Zoro posts to Asana:
  "This ticket has no assignee. I can pick this up
   for [session_name] if assigned to me."
    │
    ▼
No action until PM assigns to Zoro's user
    │
    ▼
On next poll → now in "Mine" category → normal flow
```

### 7.4 Error Loop Flow

```
Heuristic triggers on session buffer
    │
    ▼
Zoro brain reads buffer + ticket context
    │
    ▼
Attempt 1: send re-approach prompt with diagnosis
    │
    ├─ Resolves → normal completion flow
    │
    └─ Still looping after 20 min
           │
           ▼
        Attempt 2: different angle
           │
           ├─ Resolves → normal completion flow
           │
           └─ Still stuck
                  │
                  ▼
               Post blocking question to Asana
               Flag in web cockpit
               ticket status → escalated
```

### 7.5 Review Nudge Flow

```
On every poll cycle, Zoro scans tickets with status = done
    │
    ▼
For each done ticket, check Asana story thread:
  - Was a PR / completion comment posted by Claude Code?
  - Has any human (non-Zoro) responded AFTER that comment?
    │
    ├─ YES (human responded) → no action needed
    │
    └─ NO (silence since completion)
           │
           ▼
        Has it been > nudge_threshold? (default: 24h)
           │
           ├─ NO → skip, check again next cycle
           │
           └─ YES
                  │
                  ▼
               Who should review?
               ├─ Ticket has explicit reviewer field → tag them
               ├─ Ticket creator is not me → tag creator
               └─ Fallback → tag all followers
                  │
                  ▼
               Post nudge comment to Asana:
               "👋 This ticket was completed on {date}.
                PR: {pr_url}
                No review has been recorded yet.
                @{reviewer} — could you review and
                confirm this is resolved or flag
                if anything is still open?"
                  │
                  ▼
               ticket status → pending_review
               Log nudge event in SQLite
                  │
                  ▼
               Has nudge been sent before?
               ├─ First nudge → wait another nudge_threshold
               ├─ Second nudge → escalate_threshold (default: 48h)
               │    Post second nudge, more urgent tone
               └─ Third nudge → flag in web cockpit
                    as "REVIEW OVERDUE", stop nudging
```

**Nudge thresholds** (configurable in `access.txt`):
```
[zoro]
nudge_threshold_hours = 24
escalate_threshold_hours = 48
max_nudges = 2
```

**What counts as a human review:**
- Any Asana comment posted by a human (non-Zoro account) after the completion comment
- Asana task marked complete by a human
- PR approved or merged on GitHub
- Ticket moved to a "Done" / "Reviewed" column in Asana board

**SQLite tracking:**
```sql
-- added to tickets table
nudge_count     INTEGER DEFAULT 0,
last_nudged_at  TIMESTAMP,
reviewed_at     TIMESTAMP,
reviewer_gid    TEXT
```

---

### 7.6 Dispute Flow

```
PM posts "not done" comment on completed ticket
    │
    ▼
Zoro reads: ticket thread + session buffer + PR diff
    │
    ▼
Brain decides: gap or misunderstanding?
    │
    ├─ Misunderstanding → post clarification comment
    │
    └─ Real gap
           │
           ▼
        Re-queue to same session
        Prepend: "DISPUTE CONTEXT: PM said [X].
                  Previous approach: [Y].
                  Address this specifically."
           │
           ├─ Resolves → done
           │
           └─ Fails again → escalate with full analysis
```

---

## 8. File Structure

```
~/zoro/
├── access.txt              # master config (sessions, keys)
├── zoro.db                 # SQLite state
├── zoro.py                 # main entry point (iTerm2 extension)
├── requirements.txt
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
└── skills/
    └── zoro-signal.md      # the CLAUDE.md skill injected per session
```

---

## 9. Startup Sequence

```
1. Parse access.txt → load sessions, keys
2. Connect to SQLite (create tables if not exist)
3. Discover open iTerm tabs → match to sessions
4. For each matched session:
   a. Check if CLAUDE.md exists in repo_path
   b. Inject Zoro section if not present
   c. Set session state based on last seen output
5. Start Asana poll loop (async)
6. Start session output stream listeners (one per session)
7. Start error loop detector (runs on each poll)
8. Start FastAPI web server on port 7070
9. Log: "🗡️ Zoro is awake. {N} sessions active."
```

---

## 10. Key Design Decisions

| Decision | Rationale |
|---|---|
| `READY FOR NEW TASKS` as signal | Clean, human-readable, Claude Code naturally produces it when prompted. No JSON parsing needed. |
| access.txt over env vars | Single source of truth for all project knowledge. Already your convention. |
| iTerm2 Python API over subprocess | Full stream access, bidirectional, no subprocess fragility |
| Claude Agent SDK for Zoro brain | Zoro needs to reason, not just route. Gives full tool-use capability |
| claude-bootstrap pipeline respected | Don't fight existing conventions. Zoro speaks the same language as each session |
| SQLite not JSON files | Concurrent reads/writes safe, queryable, auditable history |
| FastAPI + WebSocket cockpit | Real-time stream without complexity. One HTML file, no build step |
| Max 2 re-approach attempts | Prevents Zoro from burning tokens in infinite retry loops |

---

## 11. Out of Scope (v1.0)

- Spawning new iTerm sessions (Zoro discovers, does not create)
- Merging PRs (Zoro creates PR, human merges)
- Multi-workspace Asana / cross-account Monday.com
- Mobile cockpit
- Voice interface
- Billing / cost tracking per ticket

---

## 12. iTerm2 Extension — Implementation Detail

### 12.1 Prerequisites & Setup

**Enable the API in iTerm2 once:**
```
iTerm2 → Preferences → General → Magic → ✅ Enable Python API
```

**Script type: Long-Running Daemon with Full Environment**

Zoro must be created as a **Full Environment** script (not Basic) because it installs external dependencies (`anthropic`, `fastapi`, `httpx`, etc.) into its own isolated virtualenv. Basic scripts only have access to the built-in `iterm2` module.

**Installation path for auto-launch:**
```
~/Library/Application Support/iTerm2/Scripts/AutoLaunch/ZoroAgent/
├── ZoroAgent.py          ← entry point (must match folder name)
├── iterm2env/            ← auto-created virtualenv by iTerm2
└── setup.cfg             ← declares dependencies
```

Placing it in `AutoLaunch/` means Zoro starts automatically every time iTerm2 opens. It can also be started manually from the `Scripts` menu.

**Installing dependencies into the Full Environment virtualenv:**
```bash
~/Library/ApplicationSupport/iTerm2/Scripts/ZoroAgent/iterm2env/versions/*/bin/pip \
  install anthropic fastapi uvicorn httpx aiosqlite
```

---

### 12.2 Script Skeleton — Long-Running Daemon

```python
#!/usr/bin/env python3
import asyncio
import iterm2

# Zoro's own modules (relative to script dir)
from core.config import load_config
from core.session_manager import SessionManager
from core.scheduler import ZoroScheduler
from web.server import start_web_server

async def main(connection):
    app = await iterm2.async_get_app(connection)
    config = load_config()                          # reads access.txt

    # Discover sessions, match tabs, inject CLAUDE.md
    session_mgr = SessionManager(app, config)
    await session_mgr.discover()

    # Kick off all concurrent tasks
    scheduler = ZoroScheduler(connection, app, session_mgr, config)

    await asyncio.gather(
        scheduler.poll_asana_loop(),               # every N seconds
        scheduler.watch_all_sessions(),            # streams per session
        start_web_server(scheduler),               # FastAPI on port 7070
    )

# run_forever keeps the script alive as a daemon
iterm2.run_forever(main)
```

---

### 12.3 Session Discovery

```python
async def discover(self):
    """Match open iTerm2 tabs to access.txt session config."""
    for window in self.app.windows:
        for tab in window.tabs:
            session = tab.current_session
            tab_name = await session.async_get_variable("titleOverride") \
                       or tab.name
            # Match tab name to access.txt [session:X] iterm_tab_name
            if tab_name in self.config.sessions:
                cfg = self.config.sessions[tab_name]
                self.sessions[tab_name] = ZoroSession(
                    iterm_session=session,
                    config=cfg,
                    state=SessionState.UNKNOWN,
                )
```

**Tab name matching** uses `session.async_get_variable("titleOverride")` first (explicit title set by user), falling back to `tab.name`. This is why tab names in iTerm2 should match `iterm_tab_name` in `access.txt` exactly.

---

### 12.4 Reading Session Output — Screen Streamer

The `get_screen_streamer()` API streams **visible screen changes** in real time. Each `streamer.async_get()` blocks until something new is rendered and returns a `ScreenContents` snapshot.

```python
async def watch_session(self, name: str, zoro_session: ZoroSession):
    """Continuously read output from one Claude Code session."""
    session = zoro_session.iterm_session
    buffer = []  # rolling 500-line buffer stored in SQLite memory table

    async with session.get_screen_streamer() as streamer:
        while True:
            contents = await streamer.async_get()
            if contents is None:
                continue

            # Extract all visible lines
            new_lines = [
                contents.line(i).string
                for i in range(contents.number_of_lines)
            ]
            buffer.extend(new_lines)
            buffer = buffer[-500:]  # keep last 500 lines

            # Check for READY signal
            full_text = "\n".join(new_lines)
            if "READY FOR NEW TASKS" in full_text:
                await self.on_session_ready(name)

            # Check for error loop heuristics
            await self.error_detector.check(name, buffer)

            # Push to web cockpit via WebSocket
            await self.ws_broadcast(name, new_lines)
```

**Important limitation:** `get_screen_streamer()` only returns what's currently visible on screen (the terminal viewport). To read further back into scrollback history, use:

```python
async def read_scrollback(self, session, n_lines=200):
    """Read the last N lines including scrollback history."""
    line_info = await session.async_get_line_info()
    first = max(line_info.overflow, line_info.mutable_area_height - n_lines)
    lines = await session.async_get_contents(first, n_lines)
    return [line.string for line in lines]
```

---

### 12.5 Sending Text to a Session

```python
async def send_to_session(self, name: str, message: str):
    """Send a message to a Claude Code session as if typed by a user."""
    session = self.sessions[name].iterm_session

    # Claude Code expects a clean newline-terminated message.
    # Multi-line messages are sent as a single block — Claude Code
    # handles them as a full prompt when \n is appended.
    await session.async_send_text(message + "\n")
```

**Note:** `async_send_text()` injects text exactly as if the user typed it — no shell escaping needed. The `\n` at the end submits the prompt to Claude Code. For multi-line ticket prompts, the full text is sent as one call since Claude Code buffers input until the newline.

---

### 12.6 Running Multiple Stream Watchers Concurrently

Each session needs its own independent stream watcher running in parallel. The iTerm2 daemon pattern requires `asyncio.create_task()` for this — you cannot use multiple `async with` blocks sequentially since each has an infinite `while True` loop:

```python
async def watch_all_sessions(self):
    """Spawn one watcher task per discovered session."""
    tasks = []
    for name, zoro_session in self.sessions.items():
        task = asyncio.create_task(
            self.watch_session(name, zoro_session)
        )
        tasks.append(task)
    await asyncio.gather(*tasks)
```

---

### 12.7 PromptMonitor — Detecting Command Completion (Optional Enhancement)

For sessions with **iTerm2 Shell Integration** installed, `PromptMonitor` gives a precise signal when a shell command ends — more reliable than string matching:

```bash
# Shell integration install (run once per session user)
curl -L https://iterm2.com/shell_integration/install_shell_integration.sh | bash
```

```python
from iterm2 import PromptMonitor

async def wait_for_command_end(connection, session):
    modes = [PromptMonitor.Mode.COMMAND_END]
    async with PromptMonitor(connection, session.session_id, modes) as mon:
        event_type, _ = await mon.async_get()
        # event_type == COMMAND_END means shell returned to prompt
```

Zoro uses `PromptMonitor` as a secondary signal alongside `READY FOR NEW TASKS` string detection. If shell integration is not installed, string matching is the sole mechanism.

---

### 12.8 Status Bar Component (Cockpit at a Glance)

Zoro registers a live status bar component in iTerm2 — a small always-visible indicator showing each session's state without opening the web cockpit:

```python
component = iterm2.StatusBarComponent(
    short_description="Zoro",
    detailed_description="Zoro session states",
    knobs=[],
    exemplar="🗡️ shopify:idle zenloop:busy zenhive:idle",
    update_cadence=5,  # refresh every 5 seconds
    identifier="com.zoro.statusbar"
)

@iterm2.StatusBarRPC
async def zoro_status(knobs):
    states = self.session_manager.get_all_states()
    parts = [f"{name}:{state.value}" for name, state in states.items()]
    return "🗡️ " + "  ".join(parts)

await component.async_register(connection, zoro_status)
```

This shows `🗡️ shopify:idle  zenloop:busy  zenhive:error_loop` directly in the iTerm2 status bar across all windows.

---

### 12.9 Key iTerm2 API Reference Summary

| Need | API Call |
|---|---|
| Get all open sessions | `app.windows[i].tabs[j].current_session` |
| Read tab name | `tab.name` or `session.async_get_variable("titleOverride")` |
| Stream screen changes | `session.get_screen_streamer()` + `streamer.async_get()` |
| Read scrollback history | `session.async_get_line_info()` + `session.async_get_contents()` |
| Send text / prompt | `session.async_send_text(text + "\n")` |
| Detect shell command end | `iterm2.PromptMonitor` (requires shell integration) |
| Status bar widget | `iterm2.StatusBarComponent` + `@iterm2.StatusBarRPC` |
| Run multiple watchers | `asyncio.create_task()` + `asyncio.gather()` |
| Keep daemon alive | `iterm2.run_forever(main)` (not `run_until_complete`) |
| Auto-start on iTerm2 open | Place in `~/Library/.../Scripts/AutoLaunch/` |

---

## 13. Installation

Zoro ships with a single `install.sh` script that handles everything. The user runs one command and answers a few prompts.

### 13.1 Usage

```bash
curl -sL https://raw.githubusercontent.com/<org>/zoro/main/install.sh | bash
```

Or from a local clone:

```bash
git clone <repo> ~/zoro && cd ~/zoro && bash install.sh
```

### 13.2 What the Installer Does

```
1. Check prerequisites
   ├─ macOS?          → abort with message if not
   ├─ iTerm2 running? → abort: "Please open iTerm2 first"
   ├─ Python ≥ 3.10?  → detect via `python3 --version`
   │   └─ Missing?    → offer to install via Homebrew
   ├─ Homebrew?       → detect, offer install if missing
   └─ Claude Code?    → detect `claude` on PATH
       └─ Missing?    → offer `npm install -g @anthropic-ai/claude-code`

2. Check iTerm2 Python API enabled
   ├─ Read iTerm2 plist for API enable flag
   └─ If disabled → print exact steps to enable it and pause until user confirms

3. Create directory structure
   └─ ~/zoro/
       ├─ access.txt.template
       ├─ core/, brain/, web/, skills/
       └─ zoro.db (initialized with schema)

4. Set up iTerm2 Full Environment script
   ├─ Create ~/Library/Application Support/iTerm2/Scripts/AutoLaunch/ZoroAgent/
   ├─ Symlink ZoroAgent.py → ~/zoro/zoro.py
   ├─ Create setup.cfg declaring dependencies:
   │     anthropic, fastapi, uvicorn, httpx, aiosqlite
   └─ Trigger iTerm2 to create the virtualenv and install deps
       (Scripts → Manage → Install Runtime, or auto on next iTerm2 restart)

5. Interactive config — generate access.txt
   ├─ Prompt: "Paste your Anthropic API key:"
   ├─ Prompt: "Which ticket providers do you use? (asana / monday / github)"
   │   ├─ Asana selected:
   │   │   ├─ Prompt: "Paste your Asana Personal Access Token:"
   │   │   └─ Auto-detect: fetch workspace GID + user GID via Asana API
   │   ├─ Monday.com selected:
   │   │   ├─ Prompt: "Paste your Monday.com API token:"
   │   │   └─ Auto-detect: fetch user ID via Monday API
   │   └─ GitHub Issues selected:
   │       ├─ Prompt: "Paste your GitHub PAT (or use `gh auth token`):"
   │       └─ Auto-detect: fetch username via GitHub API
   ├─ Session discovery:
   │   ├─ Scan open iTerm2 tabs (via osascript / AppleScript fallback)
   │   ├─ For each tab → ask: "Map tab '{name}' to a project? (y/n)"
   │   │   └─ If yes → prompt for repo path (auto-suggest ~/projects/{name})
   │   │              → prompt for provider (asana / monday / github)
   │   │              → prompt for project/board/repo ID(s)
   │   └─ Or: "Add sessions manually later in ~/zoro/access.txt"
   └─ Write access.txt to ~/zoro/access.txt

6. Validate installation
   ├─ Import iterm2 module in the Full Environment virtualenv
   ├─ For each configured provider:
   │   ├─ Asana → verify API responds with provided token
   │   ├─ Monday.com → verify API responds with provided token
   │   └─ GitHub → verify API responds with provided PAT
   ├─ Verify Anthropic API key is valid (models.list call)
   ├─ Check each configured repo_path exists
   └─ Print summary:
       ✓ iTerm2 API enabled
       ✓ Python 3.12 detected
       ✓ Dependencies installed
       ✓ Providers: Asana (My Workspace), GitHub (myuser)
       ✓ Anthropic API key valid
       ✓ 3 sessions configured: shopify, zenloop, zenhive
       ✓ Zoro will auto-launch on next iTerm2 restart

       To start now: iTerm2 → Scripts → ZoroAgent
       Config: ~/zoro/access.txt
       Cockpit: http://localhost:7070
```

### 13.3 Uninstall

```bash
bash ~/zoro/uninstall.sh
```

- Removes `AutoLaunch/ZoroAgent/` symlink and folder
- Removes injected Zoro sections from all project `CLAUDE.md` files
- Optionally deletes `~/zoro/` entirely (prompts for confirmation)
- Does NOT touch iTerm2 settings, Asana, or any project repos

### 13.4 Update

```bash
cd ~/zoro && git pull && bash install.sh --update
```

`--update` mode:
- Skips interactive config (preserves existing `access.txt`)
- Re-installs dependencies into the iTerm2 virtualenv
- Runs DB migrations if schema changed (additive only, never drops data)
- Restarts Zoro if currently running

---

## 14. Success Criteria

- Zoro routes 100% of "mine" tickets to the correct session without human intervention
- Zero duplicate tickets sent to same session
- Error loops detected within 2 poll cycles of onset
- Web cockpit reflects true session state within 5 seconds
- All ticket actions traceable in `events` table
- Completed tickets without human review are nudged within 24h (configurable)
- A new Claude Code session can be added by editing `access.txt` only — no code changes
