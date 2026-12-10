"""An agent's show brings its page to the session's card after the owner clicked another page tab."""

# ruff: noqa: E501
from __future__ import annotations

import copy

import pytest

from agent_canvas.hub.machines import Machine
from agent_canvas.hub.serve import inject_helper

from .support import call
from .test_hcw_01_herdr_window import pane
from .test_hcw_02_machine_window import Remote

pytestmark = pytest.mark.browser

SHOWN = (
    "(id) => document.querySelector(`.hv-card[data-session='${id}'] .hv-pt.on`)?.title"
)
FRAME = "() => document.querySelector('#frame')?.getAttribute('src') || ''"


def two_pages(owner, tmp_path):  # noqa: ANN001, ANN201
    """A session in a focused Herdr card with first.html and second.html, second shown last."""
    while not owner.hub.state.shells:
        owner.page.wait_for_timeout(25)
    directory = tmp_path / "proj"
    directory.mkdir()
    body = {"project": str(directory), "agent": "claude", "title": "proj"}
    sid = call(owner, "POST", "/api/sessions", json=body)["session"]
    folder = owner.hub.state.session_of(owner.hub.pool_of(sid)).folder
    for name in ("first", "second"):
        (folder / f"{name}.html").write_text(f"<p id='text'>{name}</p>")
        call(
            owner,
            "POST",
            f"/api/sessions/{sid}/show",
            json={"project": str(directory), "name": f"{name}.html"},
        )
    herdr = {
        "available": True,
        "focus": {"space": "sp1", "tab": "tb1", "pane": "pt1"},
        "spaces": [
            {
                "id": "sp1",
                "name": "lab",
                "color": "#22a99a",
                "active": True,
                "tabs": [
                    {
                        "id": "tb1",
                        "name": "rig",
                        "active": True,
                        "panes": [pane("t1", sid, True)],
                    }
                ],
            }
        ],
        "other": [],
    }
    app = owner.hub.app.state.services.herdr_app
    app.snapshot = lambda: copy.deepcopy(herdr)
    app.focus = lambda *_: True
    return sid, directory, folder


def click_first_then_show_second(owner, sid: str, directory) -> None:  # noqa: ANN001
    """The owner clicks the first page's tab; the agent shows the hub's active page again."""
    page = owner.page
    page.wait_for_function("(id) => activeId === id", arg=sid)
    page.wait_for_function(SHOWN + " === 'second.html'", arg=sid)
    page.locator(f".hv-card[data-session='{sid}'] .hv-pt[title='first.html']").click()
    page.wait_for_function(FRAME + ".endsWith('/first.html')")
    call(
        owner,
        "POST",
        f"/api/sessions/{sid}/show",
        json={"project": str(directory), "name": "second.html"},
    )
    page.wait_for_function(SHOWN + " === 'second.html'", arg=sid, timeout=5000)
    page.wait_for_function(FRAME + ".endsWith('/second.html')", timeout=5000)


def test_show_click_01_a_show_after_a_page_click_brings_its_page_local(
    owner, tmp_path
) -> None:  # noqa: ANN001
    """A local session: the page comes back, a rewrite shown at once with it."""
    sid, directory, folder = two_pages(owner, tmp_path)
    (folder / "second.html").write_text("<p id='text'>second again</p>")
    click_first_then_show_second(owner, sid, directory)
    owner.page.frame_locator("#frame").locator(
        "#text", has_text="second again"
    ).wait_for(timeout=5000)


def test_show_click_02_a_show_after_a_page_click_brings_its_page_remote(
    owner, tmp_path
) -> None:  # noqa: ANN001
    """A session of a linked machine: its card loads the page from that machine's origin."""
    remote = Remote(
        {
            n: inject_helper(f"<p>{n}</p>".encode())
            for n in ("first.html", "second.html")
        }
    )
    owner.context.route(
        f"http://localhost:{remote.port}/**", lambda route: route.continue_()
    )
    sid, directory, _ = two_pages(owner, tmp_path)
    state = owner.hub.state
    tabs, one = state.tabs_provider, state.tab_provider

    def mark(tab: dict) -> dict:
        return (
            {**tab, "machine": "devbox", "base": remote.base}
            if tab["id"] == sid
            else tab
        )

    state.tabs_provider = lambda: [mark(t) for t in tabs()]
    state.tab_provider = lambda s: mark(one(s))
    owner.hub.app.state.services.machines.machines["devbox"] = Machine(
        "devbox", "devbox", True, state="online"
    )
    state.channel.broadcast(state.tabs_message())
    owner.page.wait_for_function(
        "(src) => document.querySelector('#frame')?.getAttribute('src') === src",
        arg=remote.base + "second.html",
    )
    try:
        click_first_then_show_second(owner, sid, directory)
        assert owner.page.evaluate(FRAME) == remote.base + "second.html"
    finally:
        remote.server.shutdown()
