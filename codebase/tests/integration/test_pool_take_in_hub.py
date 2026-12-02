"""The take-in of another machine's pool through the hub and the commands (POOL-12).

The other machine is a second registry with its own state folder and key, working
on the same project folder, as after a folder sync.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from tests.conftest import HubHandle
from tests.integration.test_mch_01_machine_link import Window
from tests.integration.test_pool_migrate_hub import owner_get, pool_folder, settled
from tests.unit.test_pool_take_in import V1, V2, V3, Machine, comment

pytestmark = pytest.mark.integration


@pytest.fixture
def repo(home: Path) -> Path:
    """The project the ``cli`` fixture runs in, a git repository."""
    path = home / "proj"
    path.mkdir(exist_ok=True)
    (path / ".git").mkdir()
    return path


def test_pool_12_hub_start_and_page_list_take_in_and_a_stale_publish_is_refused(
    hub: HubHandle,
    repo: Path,
    cli,
    tmp_path: Path,  # noqa: ANN001
) -> None:
    found = cli("session", "path", "--session", "s-one", cwd=repo)
    assert found.code == 0, found.err
    tag = found.json["tag"]
    other = Machine(tmp_path, repo.resolve(), "other-machine")

    def made_elsewhere() -> None:
        other.publish("s-far", "dash.html", V1, at=1_000)
        comment(other, "made on the other machine", card="s-far")

    hub.restart(between=made_elsewhere)
    settled(hub)
    pool = pool_folder(hub, repo)
    assert pool != other.pool
    assert (pool / "dash.html").read_text() == V1  # taken in at start
    window = Window(hub)
    listed = owner_get(window, hub, "/api/sessions/s-one/comments?page=dash.html")
    assert [c["text"] for c in listed["comments"]] == ["made on the other machine"]
    shown = cli("show", "dash", "--session", "s-one", cwd=repo)  # s-one reads it
    assert shown.code == 0, shown.err

    # The hub is running when the next sync brings a newer copy.
    other.publish("s-far", "dash.html", V2, at=2_000_000_000)
    pages = cli("page", "list", "--session", "s-one", cwd=repo)
    assert pages.code == 0, pages.err
    assert [p["name"] for p in pages.json["pages"]] == ["dash.html"]
    assert (pool / "dash.html").read_text() == V2

    def versions() -> list[int]:
        answer = owner_get(window, hub, "/api/sessions/s-one/versions?page=dash.html")
        return [v["version"] for v in answer["versions"]]

    hub.wait_for(lambda: versions() == [1, 2], timeout=10)  # the watcher saw it
    (pool / f"dash.{tag}.draft.html").write_text(V3)
    refused = cli("show", "dash", "--publish", "--session", "s-one", cwd=repo)
    assert refused.code != 0
    assert "was changed after you last read it" in refused.err
    assert "on another machine" in refused.err
    assert (pool / "dash.html").read_text() == V2
    again = cli("show", "dash", "--publish", "--session", "s-one", cwd=repo)
    assert again.code == 0, again.err
    assert (pool / "dash.html").read_text() == V3
    window.socket.close()


def test_pool_12_a_session_new_to_the_machine_finds_the_page_on_its_first_command(
    hub: HubHandle,
    repo: Path,
    cli,
    tmp_path: Path,  # noqa: ANN001
) -> None:
    other = Machine(tmp_path, repo.resolve(), "other-machine")
    other.publish("s-far", "dash.html", V1, at=1_000)
    found = cli("session", "path", "--session", "s-new", cwd=repo)
    assert found.code == 0, found.err
    assert (Path(found.json["folder"]) / "dash.html").read_text() == V1
    pages = cli("page", "list", "--session", "s-new", cwd=repo)
    assert [p["name"] for p in pages.json["pages"]] == ["dash.html"]
