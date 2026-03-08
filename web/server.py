from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from core.database import ZoroDB
from core.session_manager import SessionState, ZoroSessionManager


class SendMessageRequest(BaseModel):
    message: str


class ChatRequest(BaseModel):
    message: str


STATIC_DIR = Path(__file__).parent / "static"


async def _answer_from_state(
    msg: str,
    sessions: list[Any],
    tickets: list[dict[str, Any]],
) -> str:
    """Answer cockpit questions from current state."""
    # Match session name in message
    matched_session = None
    for s in sessions:
        if s.name in msg:
            matched_session = s
            break

    # "status" / "what's going on" / overview
    if any(w in msg for w in ["status", "overview", "what's going on", "whats going on", "summary"]):
        lines = []
        for s in sessions:
            session_tickets = [t for t in tickets if t["session_name"] == s.name and t["status"] == "in_progress"]
            queued = [t for t in tickets if t["session_name"] == s.name and t["status"] == "queued"]
            if session_tickets:
                lines.append(f"**{s.name}**: {s.state.value} — working on: {session_tickets[0]['name']}")
            else:
                lines.append(f"**{s.name}**: {s.state.value}")
            if queued:
                lines.append(f"  └ {len(queued)} queued")
        return "\n".join(lines)

    # "what is X working on" / "X status"
    if matched_session and any(w in msg for w in ["working on", "doing", "status", "current"]):
        s = matched_session
        in_progress = [t for t in tickets if t["session_name"] == s.name and t["status"] == "in_progress"]
        queued = [t for t in tickets if t["session_name"] == s.name and t["status"] == "queued"]
        if in_progress:
            t = in_progress[0]
            resp = f"**{s.name}** is {s.state.value}, working on: {t['name']} ({t['gid']})"
            if queued:
                resp += f"\n{len(queued)} tickets queued behind it."
            return resp
        elif queued:
            return f"**{s.name}** is {s.state.value} with {len(queued)} tickets queued. Next up: {queued[0]['name']}"
        else:
            return f"**{s.name}** is {s.state.value}. No tickets assigned."

    # "queue" / "what's queued"
    if any(w in msg for w in ["queue", "queued", "pending", "waiting"]):
        queued = [t for t in tickets if t["status"] == "queued"]
        if not queued:
            return "Queue is empty. All sessions are clear."
        lines = [f"**{len(queued)} tickets queued:**"]
        for t in queued[:15]:
            lines.append(f"  • {t['name']} → {t['session_name']}")
        if len(queued) > 15:
            lines.append(f"  ... and {len(queued) - 15} more")
        return "\n".join(lines)

    # "done" / "completed"
    if any(w in msg for w in ["done", "completed", "finished"]):
        done = [t for t in tickets if t["status"] == "done"]
        if not done:
            return "No completed tickets yet."
        lines = [f"**{len(done)} completed:**"]
        for t in done[:10]:
            lines.append(f"  ✓ {t['name']}")
        return "\n".join(lines)

    # Session name mentioned but no specific question
    if matched_session:
        s = matched_session
        in_progress = [t for t in tickets if t["session_name"] == s.name and t["status"] == "in_progress"]
        queued = [t for t in tickets if t["session_name"] == s.name and t["status"] == "queued"]
        parts = [f"**{s.name}**: {s.state.value}"]
        if in_progress:
            parts.append(f"Current: {in_progress[0]['name']}")
        if queued:
            parts.append(f"Queued: {len(queued)}")
        return " | ".join(parts)

    # Fallback
    total_queued = len([t for t in tickets if t["status"] == "queued"])
    total_active = len([t for t in tickets if t["status"] == "in_progress"])
    idle_count = len([s for s in sessions if s.state.value == "idle"])
    return (
        f"I'm managing {len(sessions)} sessions ({idle_count} idle), "
        f"{total_active} in-progress, {total_queued} queued. "
        f"Ask me about a specific session or say 'status' for overview."
    )


def create_app(
    db: ZoroDB,
    session_mgr: ZoroSessionManager,
    send_callback: Any | None = None,
) -> FastAPI:
    app = FastAPI(title="Zoro Cockpit")

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Store refs for WebSocket manager
    app.state.db = db
    app.state.session_mgr = session_mgr
    app.state.send_callback = send_callback
    app.state.ws_clients: dict[str, list[WebSocket]] = {}

    # --- Session endpoints ---

    @app.get("/api/sessions")
    async def get_sessions() -> list[dict[str, Any]]:
        return [s.to_dict() for s in session_mgr.get_all()]

    @app.post("/api/sessions/{name}/force-idle")
    async def force_idle(name: str) -> dict[str, str]:
        session = session_mgr.get(name)
        if not session:
            raise HTTPException(404, f"Session '{name}' not found")
        session.state = SessionState.IDLE
        session.current_ticket_gid = None
        session.busy_since = None
        return {"status": "ok", "session": name, "state": "idle"}

    @app.post("/api/sessions/{name}/pause")
    async def pause_session(name: str) -> dict[str, str]:
        session = session_mgr.get(name)
        if not session:
            raise HTTPException(404, f"Session '{name}' not found")
        session.transition(SessionState.PAUSED)
        return {"status": "ok", "session": name, "state": "paused"}

    @app.post("/api/sessions/{name}/resume")
    async def resume_session(name: str) -> dict[str, str]:
        session = session_mgr.get(name)
        if not session:
            raise HTTPException(404, f"Session '{name}' not found")
        session.transition(SessionState.IDLE)
        return {"status": "ok", "session": name, "state": "idle"}

    @app.post("/api/sessions/{name}/send")
    async def send_to_session(name: str, req: SendMessageRequest) -> dict[str, str]:
        session = session_mgr.get(name)
        if not session:
            raise HTTPException(404, f"Session '{name}' not found")
        if send_callback:
            await send_callback(name, req.message)
        return {"status": "ok", "session": name}

    @app.get("/api/sessions/{name}/buffer")
    async def get_buffer(name: str, n: int = Query(default=100)) -> dict[str, Any]:
        session = session_mgr.get(name)
        if not session:
            raise HTTPException(404, f"Session '{name}' not found")
        return {"session": name, "lines": session.get_buffer(n)}

    # --- Ticket endpoints ---

    @app.get("/api/tickets")
    async def get_tickets(status: str | None = None) -> list[dict[str, Any]]:
        if status:
            return await db.get_tickets_by_status(status)
        # Get all tickets - fetch by common statuses
        all_tickets: list[dict[str, Any]] = []
        for s in ["queued", "in_progress", "done", "escalated", "disputed", "pending_review", "cancelled"]:
            all_tickets.extend(await db.get_tickets_by_status(s))
        return all_tickets

    @app.get("/api/events")
    async def get_events(ticket_gid: str) -> list[dict[str, Any]]:
        return await db.get_events(ticket_gid)

    # --- Chat endpoint ---

    @app.post("/api/chat")
    async def chat(req: ChatRequest) -> dict[str, str]:
        msg = req.message.strip().lower()

        # Build context from DB state
        sessions = session_mgr.get_all()
        all_tickets: list[dict[str, Any]] = []
        for s in ["queued", "in_progress", "done"]:
            all_tickets.extend(await db.get_tickets_by_status(s))

        # Try to answer from state
        response = await _answer_from_state(msg, sessions, all_tickets)
        return {"response": response, "status": "ok"}

    # --- WebSocket for live streaming ---

    @app.websocket("/ws/{session_name}")
    async def ws_session_stream(websocket: WebSocket, session_name: str) -> None:
        session = session_mgr.get(session_name)
        if not session:
            await websocket.close(code=4004)
            return
        await websocket.accept()
        if session_name not in app.state.ws_clients:
            app.state.ws_clients[session_name] = []
        app.state.ws_clients[session_name].append(websocket)
        try:
            # Send current buffer as initial payload
            await websocket.send_json({
                "type": "buffer",
                "lines": session.get_buffer(100),
            })
            # Keep connection alive, wait for disconnect
            while True:
                try:
                    data = await asyncio.wait_for(websocket.receive_text(), timeout=30)
                except asyncio.TimeoutError:
                    # Send heartbeat
                    await websocket.send_json({"type": "heartbeat"})
        except WebSocketDisconnect:
            pass
        finally:
            clients = app.state.ws_clients.get(session_name, [])
            if websocket in clients:
                clients.remove(websocket)

    # --- Static UI ---

    @app.get("/", response_class=HTMLResponse)
    async def cockpit_ui() -> HTMLResponse:
        index_path = STATIC_DIR / "index.html"
        if index_path.exists():
            return HTMLResponse(index_path.read_text())
        return HTMLResponse("<h1>ZORO Cockpit</h1><p>index.html not found</p>")

    return app


async def broadcast_to_session(app: FastAPI, session_name: str, lines: list[str]) -> None:
    clients = app.state.ws_clients.get(session_name, [])
    dead: list[WebSocket] = []
    for ws in clients:
        try:
            await ws.send_json({"type": "output", "lines": lines})
        except Exception:
            dead.append(ws)
    for ws in dead:
        clients.remove(ws)
