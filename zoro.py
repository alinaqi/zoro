#!/usr/bin/env python3
"""
Zoro — iTerm2 Long-Running Daemon Entry Point

This is the script that runs inside iTerm2's Python API.
Place in ~/Library/Application Support/iTerm2/Scripts/AutoLaunch/ZoroAgent/
"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

# Add zoro root to path
ZORO_ROOT = Path(__file__).parent
sys.path.insert(0, str(ZORO_ROOT))

try:
    import iterm2
except ImportError:
    print("ERROR: iterm2 module not found. This script must run inside iTerm2's Python API.")
    print("Install: pip install iterm2 (in iTerm2's Full Environment virtualenv)")
    sys.exit(1)

from core.config import load_config
from core.database import ZoroDB
from core.iterm_manager import ITermManager
from core.scheduler import ZoroScheduler
from core.session_manager import SessionState, ZoroSessionManager
from brain.agent import ZoroAgent
from web.server import broadcast_to_session, create_app
from zoro_main import build_providers, build_session_maps, init_database, inject_all_claude_mds

ACCESS_TXT = Path.home() / "zoro" / "access.txt"
DB_PATH = Path.home() / "zoro" / "zoro.db"


async def main(connection: iterm2.Connection) -> None:
    app = await iterm2.async_get_app(connection)

    # 1. Parse config
    config = load_config(ACCESS_TXT)
    print(f"Zoro: Loaded config with {len(config.sessions)} sessions")

    # 2. Init database
    db = ZoroDB(str(DB_PATH))
    await init_database(db)

    # 3. Discover iTerm sessions by working directory
    repo_path_map = {name: s.repo_path for name, s in config.sessions.items()}
    iterm_mgr = ITermManager(repo_path_map=repo_path_map)
    await iterm_mgr.discover(app)
    print(f"Zoro: Discovered {len(iterm_mgr.sessions)} iTerm sessions: {list(iterm_mgr.sessions.keys())}")

    # 4. Build session manager
    session_mgr = ZoroSessionManager()
    for name in iterm_mgr.sessions:
        session = session_mgr.register(name)
        session.transition(SessionState.IDLE)

    # 5. Inject CLAUDE.md sections
    inject_all_claude_mds(config)

    # 6. Build providers
    providers = build_providers(config)

    # 7. Build scheduler
    project_map, provider_map = build_session_maps(config)
    scheduler = ZoroScheduler(
        db=db,
        session_mgr=session_mgr,
        providers=providers,
        session_project_map=project_map,
        session_providers=provider_map,
        iterm_mgr=iterm_mgr,
    )

    # 8. Build agent
    agent = ZoroAgent(
        db=db,
        session_mgr=session_mgr,
        iterm_mgr=iterm_mgr,
        providers=providers,
        config=config,
    )

    # 9. Build web app
    async def send_callback(name: str, message: str) -> None:
        await iterm_mgr.send_text(name, message)

    web_app = create_app(db=db, session_mgr=session_mgr, send_callback=send_callback)

    # 10. Start web server
    import uvicorn
    uvicorn_config = uvicorn.Config(
        web_app, host="0.0.0.0", port=config.web_port, log_level="warning"
    )
    web_server = uvicorn.Server(uvicorn_config)

    # 11. Poll loop
    async def poll_loop() -> None:
        while True:
            try:
                await scheduler.run_poll_cycle()
            except Exception as e:
                print(f"Zoro: Poll cycle error: {e}")
            await asyncio.sleep(config.poll_interval_seconds)

    # 12. Session watchers
    async def watch_session(name: str) -> None:
        session = iterm_mgr.sessions.get(name)
        if not session:
            return
        async with session.get_screen_streamer() as streamer:
            while True:
                contents = await streamer.async_get()
                if contents is None:
                    continue
                new_lines = [
                    contents.line(i).string
                    for i in range(contents.number_of_lines)
                ]
                # Update buffers
                iterm_mgr.append_buffer(name, new_lines)
                zoro_session = session_mgr.get(name)
                if zoro_session:
                    zoro_session.append_buffer(new_lines)

                # Check for ready signal
                if iterm_mgr.check_ready_signal(name):
                    iterm_mgr.clear_ready_signal(name)
                    await scheduler.on_session_ready(name)

                # Broadcast to web cockpit
                await broadcast_to_session(web_app, name, new_lines)

    async def watch_all() -> None:
        tasks = [
            asyncio.create_task(watch_session(name))
            for name in iterm_mgr.sessions
        ]
        if tasks:
            await asyncio.gather(*tasks)

    # 13. Register status bar component
    try:
        component = iterm2.StatusBarComponent(
            short_description="Zoro",
            detailed_description="Zoro session states",
            knobs=[],
            exemplar="Zoro: shopify:idle zenloop:busy",
            update_cadence=5,
            identifier="com.zoro.statusbar",
        )

        @iterm2.StatusBarRPC
        async def zoro_status(knobs: dict) -> str:
            states = session_mgr.get_all_states()
            parts = [f"{name}:{state.value}" for name, state in states.items()]
            return "Zoro: " + "  ".join(parts)

        await component.async_register(connection, zoro_status)
    except Exception as e:
        print(f"Zoro: Status bar registration failed (non-critical): {e}")

    print(f"Zoro is awake. {len(iterm_mgr.sessions)} sessions active. Cockpit: http://localhost:{config.web_port}")

    # 14. Run all concurrent tasks
    await asyncio.gather(
        poll_loop(),
        watch_all(),
        web_server.serve(),
    )


# iTerm2 long-running daemon entry point
iterm2.run_forever(main)
