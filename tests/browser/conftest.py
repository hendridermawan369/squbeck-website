"""Shared fixtures for the in-browser tests: a live server on a free port and Chromium from Playwright."""
import os
import socket
import threading
import time

import pytest

sync_api = pytest.importorskip("playwright.sync_api")


@pytest.fixture(scope="session")
def base_url():
    import uvicorn

    from backend.database import Base, SessionLocal, engine
    from backend.main import app
    from backend.tenancy import ensure_organizations, reset_cache
    Base.metadata.create_all(engine)
    reset_cache()
    with SessionLocal() as db:
        ensure_organizations(db)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    t = threading.Thread(target=server.run, daemon=True)
    t.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.1)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    t.join(timeout=10)


@pytest.fixture(scope="session")
def browser():
    pw = sync_api.sync_playwright().start()
    try:
        b = pw.chromium.launch()
    except Exception as e:  # noqa: BLE001
        pw.stop()
        if os.environ.get("REQUIRE_BROWSER") == "1":
            raise
        pytest.skip(f"Chromium is not installed here: {str(e).splitlines()[0]}")
    yield b
    b.close()
    pw.stop()


