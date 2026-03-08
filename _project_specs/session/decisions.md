# Architectural Decisions

## 2026-03-06: Multi-provider ticket support
- Zoro supports Asana, Monday.com, and GitHub Issues via a unified TicketProvider protocol
- Each provider lives in `core/providers/` and implements the same contract
- Sessions declare their provider in `access.txt`

## 2026-03-06: TDD approach
- All features built test-first
- Mock all external APIs in tests (iTerm2, ticket providers, Anthropic)
- In-memory SQLite for database tests
