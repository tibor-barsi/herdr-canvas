"""Pages of another machine's pool are taken into this canvas's pool (POOL-12).

Two canvases ("laptop", "desktop") work on one project folder, as after a folder
sync: each has its own pool beside the other's. Everything is made with the
hub's own registry, comment, answer and page-history code.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest

from agent_canvas.drafts import draft_name_for, session_tag
from agent_canvas.hub import clock, comments
from agent_canvas.hub.answers import AnswerStore
from agent_canvas.hub.registry import RegistryError, SessionRegistry, pool_id
from agent_canvas.hub.state import HubState
from agent_canvas.hub.take_in import LOG_NAME, take_in
from agent_canvas.hub.watcher import PageHistory

pytestmark = pytest.mark.unit

ASK = (
    '<canvas-ask data-canvas-id="q1"><script type="application/json">'
    '{"question": "Keep it?", "options": ["keep", "change"]}</script></canvas-ask>'
)
V1 = f"<title>Dash</title><p>one</p>{ASK}"
V2 = f"<title>Dash</title><p>two</p>{ASK}"
V3 = f"<title>Dash</title><p>three</p>{ASK}"


class Machine:
    """One canvas with its own state folder and pool on the shared project."""

    def __init__(self, root: Path, project: Path, key: str) -> None:
        state_dir = root / f"state-{key}"
        state_dir.mkdir()
        self.registry = SessionRegistry(state_dir, HubState(1, key, lambda: 0.0))
        self.registry.load()
        self.project = project

    @property
    def pool(self) -> Path:
        return self.registry.pool_folder(str(self.project))

    @property
    def pool_id(self) -> str:
        return pool_id(self.registry.pool_tag, str(self.project))

    def publish(self, sid: str, name: str, html: str, at: int) -> None:
        """Publish a draft as session ``sid``, recorded as changed at ``at``."""
        self.registry.ensure(sid, str(self.project), "claude")
        self.registry.pool_session(str(self.project))
        (self.pool / draft_name_for(name, session_tag(sid))).write_text(html)
        self.registry.show(sid, name, None, None, publish=True)
        self.ingest(name)
        document = json.loads((self.pool / "session.json").read_text())
        document["page_meta"][name]["updated_by"]["time"] = clock.iso(at)
        (self.pool / "session.json").write_text(json.dumps(document))

    def ingest(self, name: str) -> None:
        """Save the page as a version, as the running hub's watcher does."""
        PageHistory(self.pool).save(name, (self.pool / name).read_bytes())

    def take_in(self) -> dict[str, Any]:
        done = take_in(self.registry, str(self.project))
        for name in done["pages"]:
            self.ingest(name)
        return done

    def entry(self, name: str) -> dict[str, Any]:
        meta = self.registry.get(self.pool_id)
        assert meta is not None
        return meta.page_meta[name]

    def versions(self, name: str) -> list[str]:
        history = PageHistory(self.pool)
        numbers = [n for n, _ in history.versions(name)]
        return [(history.read(name, n) or b"").decode() for n in numbers]

    def answers(self) -> AnswerStore:
        return AnswerStore(lambda sid: self.pool, lambda sid: ["dash.html"], print)


def tree_hash(root: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(root.rglob("*")):
        if path.name == LOG_NAME:  # what was dealt with; not page data
            continue
        digest.update(path.relative_to(root).as_posix().encode() + b"\0")
        if path.is_file():
            digest.update(path.read_bytes())
    return digest.hexdigest()


@pytest.fixture
def machines(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[Machine, Machine]:
    home = tmp_path / "home"
    project = home / "proj"
    (project / ".git").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    project = project.resolve()
    return Machine(tmp_path, project, "laptop"), Machine(tmp_path, project, "desktop")


def comment(machine: Machine, text: str, card: str = "s-lap") -> dict[str, Any]:
    fields = {"kind": "text", "text": text, "anchor": {}, "page_version": 1}
    return comments.create(machine.pool, "dash.html", fields, card)


def test_pool_12_a_new_page_comes_with_its_record_versions_comments_and_answers(
    machines: tuple[Machine, Machine],
) -> None:
    laptop, desktop = machines
    laptop.publish("s-lap", "dash.html", V1, at=1_000)
    laptop.publish("s-lap", "dash.html", V2, at=2_000)
    (laptop.pool / "data").mkdir()
    (laptop.pool / "data" / "numbers.json").write_text("[1, 2]")
    laptop.publish("s-lap", "plot.html", "<p>data/numbers.json</p>", at=2_500)
    comment(laptop, "from the laptop")
    store = laptop.answers()
    store.record(
        "s", "dash.html", store.item_of("s", "dash.html", "q1"),
        state="answered", value="keep", event="evt_1", time=clock.iso(2_100),
    )  # fmt: skip
    before = tree_hash(laptop.pool)
    assert laptop.pool != desktop.pool

    done = desktop.take_in()

    assert sorted(done["pages"]) == ["dash.html", "plot.html"]
    assert (desktop.pool / "dash.html").read_text() == V2
    assert (desktop.pool / "data" / "numbers.json").read_text() == "[1, 2]"
    assert desktop.versions("dash.html") == [V1, V2]
    entry = desktop.entry("dash.html")
    assert entry["updated_by"]["session"] == "s-lap"
    assert entry["updated_by"]["from"] == laptop.pool.name
    assert entry["updated_by"]["time"] == clock.iso(2_000)
    assert entry["digest"] == hashlib.sha256(V2.encode()).hexdigest()
    listed = comments.load(desktop.pool, "dash.html")["comments"]
    assert [c["text"] for c in listed] == ["from the laptop"]
    assert desktop.answers().entries("s", "dash.html")["q1"]["value"] == "keep"
    assert tree_hash(laptop.pool) == before  # the other pool is only read
    # A new session on this machine lists the page and may change it once read.
    desktop.registry.ensure("s-new", str(desktop.project), "claude")
    assert "dash.html" in [p["name"] for p in desktop.registry.page_list("s-new")]
    (desktop.pool / draft_name_for("dash.html", session_tag("s-new"))).write_text(V3)
    with pytest.raises(RegistryError, match="which you have not read"):
        desktop.registry.show("s-new", "dash.html", None, None, publish=True)
    desktop.registry.show("s-new", "dash.html", None, None, publish=True)
    assert (desktop.pool / "dash.html").read_text() == V3


def test_pool_12_a_moved_session_goes_on_with_its_page_at_once(
    machines: tuple[Machine, Machine],
) -> None:
    laptop, desktop = machines
    laptop.publish("s-moved", "dash.html", V1, at=1_000)
    desktop.registry.ensure("s-moved", str(desktop.project), "claude")
    desktop.take_in()
    tab = desktop.registry.tab_of(desktop.registry._require("s-moved"))
    assert tab["pages"] == ["dash.html"]  # it touched the page: it is in its card
    (desktop.pool / draft_name_for("dash.html", session_tag("s-moved"))).write_text(V2)
    desktop.registry.show("s-moved", "dash.html", None, None, publish=True)
    assert (desktop.pool / "dash.html").read_text() == V2


def test_pool_12_a_newer_copy_replaces_ours_and_ours_stays_a_saved_version(
    machines: tuple[Machine, Machine],
) -> None:
    laptop, desktop = machines
    laptop.publish("s-lap", "dash.html", V1, at=1_000)
    desktop.take_in()
    desktop.registry.ensure("s-tur", str(desktop.project), "claude")
    desktop.registry.show("s-tur", "dash.html", None, None)  # it read version one
    laptop.publish("s-lap", "dash.html", V2, at=2_000)

    done = desktop.take_in()

    assert done["pages"] == ["dash.html"]
    assert (desktop.pool / "dash.html").read_text() == V2
    assert desktop.versions("dash.html") == [V1, V2]
    assert desktop.entry("dash.html")["updated_by"]["time"] == clock.iso(2_000)
    (desktop.pool / draft_name_for("dash.html", session_tag("s-tur"))).write_text(V3)
    with pytest.raises(RegistryError) as refused:
        desktop.registry.show("s-tur", "dash.html", None, None, publish=True)
    assert "was changed after you last read it" in str(refused.value)
    assert "on another machine" in str(refused.value)
    # Back on the laptop the desktop copy is the same page: nothing happens.
    before = tree_hash(laptop.pool)
    assert laptop.take_in()["pages"] == []
    assert tree_hash(laptop.pool) == before


def test_pool_12_changed_on_both_sides_the_newer_is_shown_and_the_other_is_kept(
    machines: tuple[Machine, Machine],
) -> None:
    laptop, desktop = machines
    laptop.publish("s-lap", "dash.html", V1, at=1_000)
    desktop.take_in()
    desktop.registry.ensure("s-tur", str(desktop.project), "claude")
    desktop.registry.show("s-tur", "dash.html", None, None)
    laptop.publish("s-lap", "dash.html", V2, at=2_000)
    desktop.publish("s-tur", "dash.html", V3, at=3_000)

    assert desktop.take_in()["pages"] == []  # ours is newer: it stays the page
    assert (desktop.pool / "dash.html").read_text() == V3
    assert desktop.versions("dash.html") == [V1, V3, V2, V3]  # newest saved = shown
    assert desktop.entry("dash.html")["updated_by"]["session"] == "s-tur"
    assert laptop.take_in()["pages"] == ["dash.html"]  # theirs is newer: taken
    assert (laptop.pool / "dash.html").read_text() == V3
    assert laptop.versions("dash.html") == [V1, V2, V3]
    # Both sides are settled: another round writes nothing anywhere.
    desktop.take_in()
    hashes = tree_hash(laptop.pool), tree_hash(desktop.pool)
    assert desktop.take_in() == {"pages": [], "feedback": []}
    assert laptop.take_in() == {"pages": [], "feedback": []}
    assert (tree_hash(laptop.pool), tree_hash(desktop.pool)) == hashes


def test_pool_12_an_old_copy_of_our_own_page_changes_nothing(
    machines: tuple[Machine, Machine],
) -> None:
    laptop, desktop = machines
    laptop.publish("s-lap", "dash.html", V1, at=1_000)
    desktop.take_in()
    laptop.publish("s-lap", "dash.html", V2, at=2_000)  # desktop still holds V1
    before = tree_hash(laptop.pool)
    assert laptop.take_in() == {"pages": [], "feedback": []}
    assert laptop.versions("dash.html") == [V1, V2]
    log = json.loads((laptop.pool / LOG_NAME).read_text())
    assert log["pages"] == {
        f"{desktop.pool.name}/dash.html": hashlib.sha256(V1.encode()).hexdigest()
    }
    assert tree_hash(laptop.pool) == before  # only the log was written


def test_pool_12_comments_and_answers_made_elsewhere_reach_a_page_we_hold(
    machines: tuple[Machine, Machine],
) -> None:
    laptop, desktop = machines
    laptop.publish("s-lap", "dash.html", V1, at=1_000)
    first = comment(laptop, "first")
    desktop.take_in()
    # On the laptop: a second comment and an answer; on desktop: a reply to the first.
    second = comment(laptop, "second")
    store = laptop.answers()
    store.record(
        "s", "dash.html", store.item_of("s", "dash.html", "q1"),
        state="answered", value="change", event="evt_2", time=clock.iso(3_000),
    )  # fmt: skip
    own = comment(desktop, "made on desktop", card="s-tur")
    comments.edit(desktop.pool, "dash.html", first["n"], "first, edited on desktop")

    done = desktop.take_in()

    assert done == {"pages": [], "feedback": ["dash.html"]}
    listed = comments.load(desktop.pool, "dash.html")["comments"]
    assert [(c["n"], c["text"]) for c in listed] == [
        (1, "first, edited on desktop"), (2, "made on desktop"), (3, "second"),
    ]  # fmt: skip
    assert listed[2]["id"] == second["id"]
    # our later state of a shared comment stayed
    assert desktop.answers().entries("s", "dash.html")["q1"]["value"] == "change"
    # The reply made on desktop reaches the laptop; its own comments stay as they are.
    assert laptop.take_in() == {"pages": [], "feedback": ["dash.html"]}
    back = comments.load(laptop.pool, "dash.html")["comments"]
    assert [(c["n"], c["text"]) for c in back] == [
        (1, "first, edited on desktop"), (2, "second"), (3, "made on desktop"),
    ]  # fmt: skip
    assert back[2]["id"] == own["id"]
    # A comment deleted here does not come back from the other pool.
    comments.delete(desktop.pool, "dash.html", 3)
    comment(laptop, "third")
    assert desktop.take_in() == {"pages": [], "feedback": ["dash.html"]}
    kept = comments.load(desktop.pool, "dash.html")["comments"]
    assert [c["text"] for c in kept][1:] == ["made on desktop", "third"]


def test_pool_12_what_cannot_be_read_or_trusted_is_left_alone(
    machines: tuple[Machine, Machine], tmp_path: Path
) -> None:
    laptop, desktop = machines
    laptop.publish("s-lap", "dash.html", V1, at=1_000)
    canvas = laptop.pool.parent
    (canvas / "pool-00000000").mkdir()
    (canvas / "pool-00000000" / "session.json").write_text("{ not json")
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "session.json").write_text(json.dumps({"pages": ["x.html"]}))
    (outside / "x.html").write_text("<p>x</p>")
    (canvas / "pool-11111111").symlink_to(outside, target_is_directory=True)
    (laptop.pool / "dash.s-lap.draft.html").write_text("<p>draft</p>")

    done = desktop.take_in()

    assert done["pages"] == ["dash.html"]
    assert sorted(p.name for p in desktop.pool.glob("*.html")) == ["dash.html"]
    # A canvas that follows another one's pools takes nothing in.
    desktop.registry.follow_file = tmp_path / "followed" / "sessions.json"
    laptop.publish("s-lap", "more.html", "<p>more</p>", at=2_000)
    assert take_in(desktop.registry, str(desktop.project)) == {
        "pages": [],
        "feedback": [],
    }


def test_pool_12_a_project_without_other_pools_gets_no_pool_made(
    machines: tuple[Machine, Machine],
) -> None:
    laptop, desktop = machines
    assert desktop.take_in() == {"pages": [], "feedback": []}
    assert not desktop.pool.exists() and not laptop.pool.exists()
