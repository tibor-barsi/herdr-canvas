"""No test hub runs the owner's herdr-app or hc (the stubs of ``no_real_herdr``)."""

from __future__ import annotations

import os
import socket
import stat
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest
from tests.conftest import kill_hubs

pytestmark = pytest.mark.integration

POLLS = 2.5  # seconds: two Herdr polls (HERDR_POLL_SECONDS = 1)


@pytest.fixture
def recorders(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Put a recording herdr-app and hc where the real ones are: behind the stubs."""
    bin_dir = tmp_path / "real-bin"
    bin_dir.mkdir()
    log = tmp_path / "herdr-calls.txt"
    for name in ("herdr-app", "hc"):
        program = bin_dir / name
        program.write_text(f'#!/bin/sh\necho "{name} $*" >> "{log}"\necho "{{}}"\n')
        program.chmod(program.stat().st_mode | stat.S_IXUSR)
    parts = os.environ["PATH"].split(os.pathsep)
    stubs = (i + 1 for i, p in enumerate(parts) if "no-herdr-app-bin" in Path(p).name)
    parts.insert(next(stubs, 0), str(bin_dir))
    monkeypatch.setenv("PATH", os.pathsep.join(parts))
    return log


def test_tst_a_test_hub_runs_no_herdr_app_or_hc(recorders, hub) -> None:  # noqa: ANN001
    time.sleep(POLLS)
    assert not recorders.exists(), recorders.read_text()
    assert hub.app.state.services.herdr_app.last["available"] is False


def test_tst_a_hub_started_through_the_cli_runs_no_herdr_app_or_hc(
    recorders, tmp_path: Path
) -> None:  # noqa: ANN001
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    state = tmp_path / "state"
    env = {
        **os.environ,
        "AGENT_CANVAS_STATE_DIR": str(state),
        "AGENT_CANVAS_CONFIG_DIR": str(tmp_path / "config"),
        "AGENT_CANVAS_PORT": str(port),
    }
    hub = subprocess.Popen(
        [sys.executable, "-m", "agent_canvas.cli", "hub"],
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        deadline = time.monotonic() + 15
        while True:  # the hub answers: it runs and polls
            try:
                httpx.get(f"http://127.0.0.1:{port}/", timeout=1)
                break
            except httpx.HTTPError:
                assert time.monotonic() < deadline, "the hub did not start"
                time.sleep(0.1)
        time.sleep(POLLS)
    finally:
        hub.kill()
        hub.wait(timeout=10)
        kill_hubs(state)
    assert not recorders.exists(), recorders.read_text()
