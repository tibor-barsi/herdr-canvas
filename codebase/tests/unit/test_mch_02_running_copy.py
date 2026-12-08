"""A session copied to several machines is listed once: from where it runs."""

from __future__ import annotations

from typing import Any

import pytest

from agent_canvas.hub.machines import Machine, Machines

pytestmark = pytest.mark.unit

SHARED = "s-shared"


class _NoLocal:
    """A hub state that holds no session of its own."""

    def session_of(self, session_id: Any) -> Any:
        raise KeyError(session_id)


def _view(machine: str | None) -> dict[str, Any]:
    pane = {"pane": "p1", "session": SHARED}
    return {"spaces": [{"machine": machine, "tabs": [{"panes": [pane]}]}]}


def _machines(view: dict[str, Any]) -> Machines:
    machines = Machines(_NoLocal(), lambda: view)  # type: ignore[arg-type]
    for name, state in (("old", "ended"), ("new", "active")):
        machines.machines[name] = Machine(
            name, name, True, sessions=[{"id": SHARED, "state": state}]
        )
    return machines


def test_mch_02_only_the_machine_running_the_session_lists_it() -> None:
    machines = _machines(_view("new"))
    assert [t["state"] for t in machines.tabs()] == ["active"]
    assert machines.owner_of(SHARED).name == "new"


def test_mch_02_with_no_pane_running_it_every_copy_is_listed() -> None:
    machines = _machines({"spaces": []})
    assert [t["state"] for t in machines.tabs()] == ["ended", "active"]
