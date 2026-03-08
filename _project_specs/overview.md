# Zoro — Project Overview

See `../zoro-spec.md` for the full system specification.

## Summary
Zoro is an autonomous engineering manager running as an iTerm2 Python extension. It polls ticket providers (Asana, Monday.com, GitHub Issues), routes work to Claude Code sessions in iTerm2 tabs, supervises execution, detects error loops, handles disputes, nudges for reviews, and provides a web cockpit for human oversight.

## Core Principles
- TDD strictly: tests first, then implementation
- Provider-agnostic: all ticket sources go through the TicketProvider protocol
- Claude Code sessions are self-contained — Zoro orchestrates, not executes
- Signal-based IPC: `READY FOR NEW TASKS` is the handshake
- Config-driven: `access.txt` is the single source of truth, hot-reloaded
- Max 2 re-approach attempts on error loops, then escalate to humans
