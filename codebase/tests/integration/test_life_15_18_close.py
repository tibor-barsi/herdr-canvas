"""Closing pages and cards, and the hints that ask agents to close (LIFE-15..18, #12).

A closed page leaves its card like an archived one, but the purge never deletes it.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import httpx
import pytest

from agent_canvas.hooks import format_events
from agent_canvas.hub import clock
from agent_canvas.hub import purge as purge_module
from agent_canvas.hub.lifetime import DAY_SECONDS, due_reminders

pytestmark = pytest.mark.integration

ALL = ["one.html", "two.html", "three.html"]


def show(hub, name: str, sid: str = "a"):  # noqa: ANN001, ANN201
    return httpx.post(
        f"{hub.base_url}/api/sessions/{sid}/show",
        json={"name": name, "audit": False},
        headers=hub.key_headers,
        timeout=30,
    )


def start(hub, sid: str) -> Path:  # noqa: ANN001
    answer = httpx.post(
        f"{hub.base_url}/api/sessions/{sid}/path",
        json={"project": str(hub.project_dir), "agent": "t"},
        headers=hub.key_headers,
    )
    return Path(answer.json()["folder"])


@pytest.fixture
def folder(hub) -> Path:  # noqa: ANN001
    """Session ``a`` with the pages one, two and three, shown in that order."""
    place = start(hub, "a")
    for name in ALL:
        (place / name).write_text(f"<title>{name}</title><p>{name}</p>")
        show(hub, name)
    return place


@pytest.fixture
def owner(hub) -> httpx.Client:  # noqa: ANN001
    """The owner's window: the cookie and the shell origin."""
    client = httpx.Client(base_url=hub.base_url, headers={"Origin": hub.base_url})
    client.get(hub.login_url(), follow_redirects=False)
    return client


def act(hub, action: str, name: str, sid: str = "a"):  # noqa: ANN001, ANN201
    return httpx.post(
        f"{hub.base_url}/api/sessions/{sid}/pages",
        json={"action": action, "name": name},
        headers=hub.key_headers,
    )


def meta(folder: Path) -> dict:
    return json.loads((folder / "session.json").read_text())


def tab(hub, sid: str = "a") -> dict | None:  # noqa: ANN001
    tabs = hub.on_loop(lambda: hub.app.state.services.registry.tabs())
    return next((t for t in tabs if t["id"] == sid), None)


def listing(hub, archived: bool = False) -> list[dict]:  # noqa: ANN001
    answer = httpx.get(
        f"{hub.base_url}/api/sessions/a/pages",
        params={"archived": "1"} if archived else {},
        headers=hub.key_headers,
    )
    return answer.json()["pages"]


def hashes(folder: Path) -> dict[str, str]:
    return {
        str(p.relative_to(folder)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(folder.rglob("*"))
        if p.is_file() and p.name != "session.json"
    }


def shifted(monkeypatch, days: float) -> None:  # noqa: ANN001
    monkeypatch.setenv(clock.TEST_MODE, "1")
    monkeypatch.setenv(clock.TEST_CLOCK_OFFSET, str(days * DAY_SECONDS))


# ---- LIFE-15: a closed page ----


def test_life_15_close_keeps_the_files_and_the_purge_never_deletes_it(
    hub,  # noqa: ANN001
    folder: Path,
    monkeypatch,  # noqa: ANN001
) -> None:
    monkeypatch.setattr(purge_module, "VERSION_DAYS", 10_000)
    before = hashes(folder)
    answer = act(hub, "close", "one.html")
    assert answer.status_code == 200, answer.text
    assert answer.json() == {"session": "a", "page": "one.html", "closed": True}
    act(hub, "archive", "two.html")  # the control: an archived page is purged
    assert hashes(folder) == before
    shifted(monkeypatch, 400)
    services = hub.app.state.services
    removed = hub.on_loop(lambda: purge_module.purge(services.registry))
    assert [r.split("/")[-1] for r in removed] == ["two.html"]
    assert (folder / "one.html").is_file()
    assert "one.html" in meta(folder)["pages"]
    assert meta(folder)["page_meta"]["one.html"]["closed"] is True


def test_life_15_a_closed_page_leaves_its_card_and_is_listed_with_the_archived(
    hub,
    folder: Path,  # noqa: ANN001
) -> None:
    act(hub, "close", "three.html")
    assert tab(hub)["pages"] == ["one.html", "two.html"]
    assert tab(hub)["active_page"] == "two.html"
    assert [p["name"] for p in listing(hub)] == ["one.html", "two.html"]
    row = next(p for p in listing(hub, archived=True) if p["name"] == "three.html")
    assert row["closed"] is True and row["archived"]
    assert "closed" not in listing(hub)[0]


def test_life_15_restore_show_and_a_new_version_reopen_a_closed_page(
    hub,
    folder: Path,  # noqa: ANN001
) -> None:
    act(hub, "close", "one.html")
    assert act(hub, "restore", "one.html").status_code == 200
    assert "one.html" in tab(hub)["pages"]
    assert "closed" not in meta(folder)["page_meta"]["one.html"]
    act(hub, "close", "one.html")
    assert show(hub, "one.html").status_code == 200
    assert tab(hub)["active_page"] == "one.html"
    act(hub, "close", "one.html")
    (folder / "one.html").write_text("<p>new version</p>")
    hub.wait_for(lambda: meta(folder)["page_meta"]["one.html"]["archived"] is None)
    assert "closed" not in meta(folder)["page_meta"]["one.html"]
    assert "one.html" in tab(hub)["pages"]


def test_life_15_a_closed_page_is_never_named_in_a_reminder() -> None:
    entry = {
        "kind": "single-use", "counted_from": clock.iso(0), "extended": None,
        "answered": None, "reminded": None, "archived": None,
    }  # fmt: skip
    assert due_reminders([("p.html", entry, 0.0)], 10 * DAY_SECONDS)  # the control
    closed = {**entry, "archived": clock.iso(DAY_SECONDS), "closed": True}
    assert due_reminders([("p.html", closed, 0.0)], 10 * DAY_SECONDS) == []


def test_life_15_pinned_refuses_and_the_owner_closes_a_starred_page(
    hub,
    folder: Path,
    owner: httpx.Client,  # noqa: ANN001
) -> None:
    act(hub, "pin", "one.html")
    assert act(hub, "close", "one.html").json()["error"] == "failed"
    star = {"session": "a", "page": "two.html", "star": True}
    assert owner.post("/api/home/pages", json=star).status_code == 200
    assert act(hub, "close", "two.html").json()["error"] == "failed"  # agent: no
    closed = owner.post(
        "/api/home/pages", json={"session": "a", "page": "two.html", "close": True}
    )
    assert closed.status_code == 200, closed.text
    assert tab(hub)["pages"] == ["one.html", "three.html"]


# ---- LIFE-16: a closed card ----


def test_life_16_closing_a_card_closes_its_pages_hides_it_and_a_show_brings_it_back(
    hub,
    folder: Path,
    owner: httpx.Client,  # noqa: ANN001
) -> None:
    act(hub, "pin", "one.html")
    assert (
        httpx.post(
            f"{hub.base_url}/api/sessions/a/close", headers=hub.key_headers
        ).status_code
        == 403
    )  # the owner's window only
    answer = owner.post("/api/sessions/a/close", json={})
    assert answer.status_code == 200, answer.text
    assert answer.json() == {"session": "a", "closed": ["two.html", "three.html"]}
    assert tab(hub) is None
    assert meta(folder)["page_meta"]["two.html"]["closed"] is True
    (folder / "four.html").write_text("<p>four</p>")
    assert show(hub, "four.html").status_code == 200
    assert tab(hub)["pages"] == ["one.html", "four.html"]


def test_life_16_a_pool_card_keeps_the_pages_of_a_visible_member_and_stays_watched(
    hub,
    folder: Path,
    owner: httpx.Client,  # noqa: ANN001
) -> None:
    start(hub, "b")
    show(hub, "two.html", sid="b")
    httpx.post(f"{hub.base_url}/api/sessions/a/end", headers=hub.key_headers)
    pool = hub.on_loop(lambda: hub.app.state.services.registry.pool_of("a"))
    assert tab(hub, pool) is not None
    answer = owner.post(f"/api/sessions/{pool}/close", json={}).json()
    assert answer["closed"] == ["one.html", "three.html"]  # two.html is b's
    assert tab(hub, pool) is None
    assert tab(hub, "b")["pages"] == ["two.html"]
    (folder / "two.html").write_text("<p>two again</p>")  # the hidden pool is watched
    version = folder / "history" / "pages" / "two.0002.html"
    hub.wait_for(lambda: version.exists())


# ---- LIFE-18: the agent is told to close ----


def card(item_id: str, question: str) -> str:
    config = json.dumps({"question": question, "options": ["yes", "no"]})
    return (
        f'<canvas-ask data-canvas-id="{item_id}">'
        f'<script type="application/json">{config}</script></canvas-ask>'
    )


def test_life_18_the_answer_that_leaves_no_open_question_says_close_once(
    cli,
    hub,
    owner: httpx.Client,  # noqa: ANN001
) -> None:
    started = cli("session", "start").json
    sid, place = started["session"], Path(started["folder"])
    (place / "q.html").write_text(card("q1", "Left?") + card("q2", "Right?"))
    assert cli("show", "q.html", "--session", sid).code == 0

    def answer(item: str) -> None:
        body = {"page": "q.html", "id": item, "value": {"answer": ["yes"]}}
        reply = owner.post(f"/api/sessions/{sid}/answers/answer", json=body)
        assert reply.status_code == 200, reply.text

    answer("q1")
    answer("q2")
    answer("q2")  # already answered: no second hint
    events = cli("pending", "--session", sid).json["events"]
    hint = (
        "page q.html has no open questions left; if it was single-use, close it: "
        "agent-canvas page close q.html"
    )
    assert [e.get("hint") for e in events] == [None, hint, None]
    assert f"   {hint}" in format_events(events).splitlines()


def test_life_18_session_end_lists_the_pages_still_open(cli, hub) -> None:  # noqa: ANN001
    started = cli("session", "start").json
    sid, place = started["session"], Path(started["folder"])
    for name in ("x.html", "y.html"):
        (place / name).write_text("<p>x</p>")
        assert cli("show", name, "--session", sid).code == 0
    assert cli("page", "close", "x.html", "--session", sid).json["closed"] is True
    ended = cli("session", "end", "--session", sid).json
    assert ended["open_pages"] == ["y.html"]
    assert ended["hint"] == (
        "still open: y.html; close each single-use page you are done with: "
        "agent-canvas page close NAME"
    )
    listed = cli("page", "list", "--archived", "--session", sid).json["pages"]
    assert {p["name"]: p.get("closed", False) for p in listed} == {
        "x.html": True, "y.html": False,
    }  # fmt: skip
    assert cli("page", "restore", "x.html", "--session", sid).code == 0
    names = [p["name"] for p in cli("page", "list", "--session", sid).json["pages"]]
    assert names == ["x.html", "y.html"]
