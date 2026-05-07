"""E2E harness: spin up uvicorn (8000) + vite preview (4173), drive Chromium.

The harness is module-scoped so the heavy startup happens once per test
module, not per test. Each test gets its own page (function-scoped) so
state doesn't leak.

Set `SDG_SKILL_E2E_PROD=1` to skip booting servers and reuse processes
already running on those ports.
"""
from __future__ import annotations

import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
UI_DIR = REPO_ROOT / "ui"
BACKEND_PORT = 8000
UI_PORT = 4173
BASE_URL = f"http://127.0.0.1:{UI_PORT}"


def _port_open(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        try:
            s.connect((host, port))
            return True
        except OSError:
            return False


def _wait_for(url: str, timeout: float = 20.0) -> None:
    deadline = time.monotonic() + timeout
    last: Exception | None = None
    while time.monotonic() < deadline:
        try:
            r = httpx.get(url, timeout=1.0)
            if r.status_code < 500:
                return
        except Exception as exc:  # noqa: BLE001
            last = exc
        time.sleep(0.3)
    raise RuntimeError(f"timed out waiting for {url} (last={last})")


@pytest.fixture(scope="session")
def backend_proc():
    if os.environ.get("SDG_SKILL_E2E_PROD") == "1":
        yield None
        return
    if _port_open("127.0.0.1", BACKEND_PORT):
        # Already running — assume someone wants us to reuse it.
        yield None
        return
    env = os.environ.copy()
    env["PYTHONPATH"] = str(REPO_ROOT / "backend") + ":" + env.get("PYTHONPATH", "")
    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "sdg_skill_authoring.api:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(BACKEND_PORT),
            "--log-level",
            "warning",
        ],
        cwd=str(REPO_ROOT),
        env=env,
    )
    try:
        _wait_for(f"http://127.0.0.1:{BACKEND_PORT}/health")
        yield proc
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


@pytest.fixture(scope="session")
def ui_proc(backend_proc):
    """Build UI once, then serve via `vite preview`."""
    if os.environ.get("SDG_SKILL_E2E_PROD") == "1":
        yield None
        return
    if _port_open("127.0.0.1", UI_PORT):
        yield None
        return
    pnpm = shutil.which("pnpm") or shutil.which("npm")
    if pnpm is None:
        pytest.skip("pnpm/npm not on PATH")
    # Ensure dist/ is up-to-date.
    subprocess.run([pnpm, "build"], cwd=str(UI_DIR), check=True)
    proc = subprocess.Popen(
        [pnpm, "preview"],
        cwd=str(UI_DIR),
    )
    try:
        _wait_for(BASE_URL, timeout=30.0)
        yield proc
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


@pytest.fixture(scope="session")
def base_url(ui_proc) -> str:
    return BASE_URL


@pytest.fixture
def page(playwright, base_url):
    browser = playwright.chromium.launch()
    context = browser.new_context(base_url=base_url)
    p = context.new_page()
    # Capture console.error so tests fail loudly on regressions.
    errors: list[str] = []
    p.on("pageerror", lambda exc: errors.append(str(exc)))
    p.on(
        "console",
        lambda msg: errors.append(f"console.{msg.type}: {msg.text}")
        if msg.type in {"error"}
        else None,
    )
    p._sdg_console_errors = errors  # type: ignore[attr-defined]
    yield p
    context.close()
    browser.close()


@pytest.fixture(scope="session")
def schema_path() -> Path:
    return REPO_ROOT / "examples" / "delta-astra" / "schema.sql"
