"""The session list survives a session added while it is read (HCA, the Herdr poll)."""

from __future__ import annotations

from pathlib import Path

import pytest

from agent_canvas.hub.registry import SessionRegistry
from agent_canvas.hub.state import HubState

pytestmark = pytest.mark.unit


def test_hca_01_a_session_added_while_the_list_is_read_breaks_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The Herdr poll reads the list in a worker thread while the hub's loop adds
    # sessions. Instead of hoping for that interleaving, the first session read
    # adds another one, as the other thread would at that moment.
    registry = SessionRegistry(tmp_path / "state", HubState(1, "k", lambda: 0.0))
    project = tmp_path / "project"
    project.mkdir()
    for sid in ("a", "b"):
        registry.ensure(sid, str(project), "claude")
    read = registry._meta
    added = []

    def meta_adding_once(session_id: str):  # noqa: ANN202
        if not added:
            added.append("c")
            registry.ensure("c", str(project), "claude")
        return read(session_id)

    monkeypatch.setattr(registry, "_meta", meta_adding_once)
    ids = [t["id"] for t in registry.tabs()]
    assert added and {"a", "b"} <= set(ids)
