#!/usr/bin/env python3
"""
Standalone launcher for the Zoro web cockpit.
Uses real config from ~/zoro/access.txt and polls real providers.

Usage: python run_cockpit.py
Then open: http://localhost:7070
"""
import asyncio
from pathlib import Path

import uvicorn

from core.config import load_config
from core.database import ZoroDB
from core.session_manager import SessionState, ZoroSessionManager
from core.scheduler import ZoroScheduler
from web.server import create_app
from zoro_main import build_providers, build_session_maps

ACCESS_TXT = Path.home() / "zoro" / "access.txt"


async def setup() -> None:
    config = load_config(ACCESS_TXT)

    db = ZoroDB(":memory:")
    await db.init()

    session_mgr = ZoroSessionManager()
    for name in config.sessions:
        s = session_mgr.register(name)
        s.transition(SessionState.IDLE)

    providers = build_providers(config)
    project_map, provider_map = build_session_maps(config)

    scheduler = ZoroScheduler(
        db=db,
        session_mgr=session_mgr,
        providers=providers,
        session_project_map=project_map,
        session_providers=provider_map,
        iterm_mgr=None,
    )

    # Do an initial poll to load real tickets
    print("  Polling providers...")
    try:
        await scheduler.run_poll_cycle()
    except Exception as e:
        print(f"  Poll error (non-fatal): {e}")

    in_progress = await db.get_tickets_by_status("in_progress")
    queued = await db.get_tickets_by_status("queued")
    print(f"  Loaded {len(in_progress)} in-progress, {len(queued)} queued tickets")

    app = create_app(db=db, session_mgr=session_mgr)

    # Background poll loop
    async def poll_loop() -> None:
        while True:
            await asyncio.sleep(config.poll_interval_seconds)
            try:
                await scheduler.run_poll_cycle()
            except Exception as e:
                print(f"  Poll error: {e}")

    print(f"\n  ZORO Cockpit running at: http://localhost:{config.web_port}\n")
    uv_config = uvicorn.Config(app, host="0.0.0.0", port=config.web_port, log_level="warning")
    server = uvicorn.Server(uv_config)
    await asyncio.gather(server.serve(), poll_loop())


if __name__ == "__main__":
    asyncio.run(setup())
