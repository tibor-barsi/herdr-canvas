"""A bare page name, a missing page and a wait with nothing to wait for (ANS-04, ANS-05)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

pytestmark = pytest.mark.integration

ASK = {"question": "Keep it?", "options": ["keep", "change"]}


def card(item_id: str, **more) -> str:  # noqa: ANN003
    body = json.dumps({**ASK, **more})
    return (
        f'<canvas-ask data-canvas-id="{item_id}">'
        f'<script type="application/json">{body}</script></canvas-ask>'
    )


@pytest.fixture
def shown(cli, hub) -> dict:  # noqa: ANN001
    started = cli("session", "start").json
    folder = Path(started["folder"])
    (folder / "plan.html").write_text(
        "<title>Plan</title>" + card("q1") + card("q2", default="keep")
    )
    (folder / "done.html").write_text(
        "<title>Done</title>" + card("d1", default="keep")
    )
    for name in ("plan", "done"):
        assert cli("show", name, "--session", started["session"]).code == 0
    return {"id": started["session"], "cli": cli}


def run(shown: dict, *args: str):  # noqa: ANN201
    return shown["cli"](*args, "--session", shown["id"])


def test_ans_04_a_bare_page_name_gets_html_added(shown) -> None:  # noqa: ANN001
    bare, full = (
        run(shown, "answers", "--page", "plan"),
        run(shown, "answers", "--page", "plan.html"),
    )
    assert bare.code == full.code == 0
    assert bare.json == full.json
    assert [i["id"] for i in bare.json["items"]] == ["q1", "q2"]


def test_ans_04_a_page_that_does_not_exist_is_an_error(shown) -> None:  # noqa: ANN001
    result = run(shown, "answers", "--page", "nope")
    assert result.code == 1 and "No page 'nope.html'" in result.json["message"]


def test_ans_05_a_wait_with_nothing_to_wait_for_is_an_error(shown) -> None:  # noqa: ANN001
    result = run(shown, "answers", "--wait", "--page", "done", "--timeout", "5")
    assert result.code == 1 and "Nothing waits" in result.json["message"]


def test_ans_05_a_wait_on_a_bare_page_name_waits_for_its_items(shown) -> None:  # noqa: ANN001
    result = run(shown, "answers", "--wait", "--page", "plan", "--timeout", "1")
    assert result.code == 6 and result.json["status"] == "timeout"
    assert [i["id"] for i in result.json["items"]] == ["q1"]


def test_page_commands_and_comment_list_take_a_bare_name(shown) -> None:  # noqa: ANN001
    for args in (
        ("page", "kind", "plan", "long-term"),
        ("page", "extend", "plan"),
        ("page", "pin", "plan"),
        ("page", "unpin", "plan"),
        ("comment", "list", "plan"),
        ("page", "close", "plan"),
    ):
        result = run(shown, *args)
        assert result.code == 0, (args, result.out)
