"""``look --full`` on a draft is as tall as the page in either renderer (LOOK-05).

A window that runs an older build than the hub ignored ``full``; that case is
tested without a browser in ``test_shell_update.py``. This guards the current
build of both renderers.
"""

from __future__ import annotations

import pytest

from helpers import own_draft

from .support import block
from .test_look_window import decoded, headless, look  # noqa: F401

pytestmark = pytest.mark.browser
# ruff: noqa: F811


def ask_page(count: int) -> str:
    asks = "".join(
        block("canvas-ask", f"q{n}", {
            "question": f"Question {n}?", "context": "Some context. " * 20,
            "options": ["a", "b", "c"], "recommended": "a", "default": "a",
        })
        for n in range(count)
    )  # fmt: skip
    return (
        '<!doctype html><title>t</title>'
        '<link rel="stylesheet" href="/static/kit/kit.css">'
        f'<body><div class="page">{asks}</div></body>'
    )


@pytest.mark.parametrize("renderer", ["window", "headless"])
def test_look_05_full_on_a_draft_is_as_tall_as_the_page(
    owner, make, headless, renderer
) -> None:  # noqa: ANN001
    owner.page.set_viewport_size({"width": 1280, "height": 792})
    made = make("<p>published</p>")
    (made.folder / own_draft(made.sid)).write_text(ask_page(14))
    body = {"draft": True, "full": True}
    if renderer == "headless":
        body.update(scheme="dark", width=1160, height=792)
    result = look(owner, made.sid, **body)
    found = [f for f in result["audit"]["findings"] if f["rule"] == "page-height"]
    assert result["source"] == renderer
    assert len(found) == 1 and found[0]["bbox"]["h"] > 3000
    assert result["height"] >= found[0]["bbox"]["h"] - 5, (result["height"], found)
    decoded(result)
