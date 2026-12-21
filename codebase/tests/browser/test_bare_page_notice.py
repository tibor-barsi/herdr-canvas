"""A page opened outside the canvas window says its answers are not sent."""

from __future__ import annotations

import pytest

from .test_look_window import WHITE, decoded, look, near

pytestmark = pytest.mark.browser

NOTICE = "[data-agent-canvas-notice]"
PAGE = (
    "<!doctype html><html><head><title>t</title></head>"
    '<body style="margin:0;background:#ffffff"><p>hello</p></body></html>'
)


def bare(owner, made):  # noqa: ANN001, ANN201
    """Open the shown page by its address alone, with no canvas window around it."""
    page = owner.context.new_page()
    page.goto(made.shown["url"])
    page.wait_for_function("window.agentCanvas !== undefined")
    return page


def test_bare_01_a_page_outside_the_window_shows_a_notice(owner, make) -> None:  # noqa: ANN001
    page = bare(owner, make(PAGE))
    notice = page.locator(NOTICE)
    notice.wait_for()
    text = notice.inner_text().lower()
    assert "outside the canvas window" in text and "not sent" in text
    assert notice.bounding_box()["y"] < 5 and notice.is_visible()


def test_bare_01_the_notice_follows_dark_mode(owner, make) -> None:  # noqa: ANN001
    page = bare(owner, make(PAGE))
    page.locator(NOTICE).wait_for()
    light = page.locator(NOTICE).evaluate("e => getComputedStyle(e).backgroundColor")
    page.emulate_media(color_scheme="dark")
    dark = page.locator(NOTICE).evaluate("e => getComputedStyle(e).backgroundColor")
    assert light != dark


def test_bare_01_inside_the_window_there_is_no_notice(owner, make) -> None:  # noqa: ANN001
    make(PAGE)
    owner.page.wait_for_timeout(500)
    assert owner.frame.locator(NOTICE).count() == 0


def test_bare_01_a_look_picture_has_no_notice(owner, make) -> None:  # noqa: ANN001
    made = make(PAGE)
    owner.page.set_viewport_size({"width": 1280, "height": 800})
    result = look(owner, made.sid)
    assert result["source"] == "window", result
    assert near(decoded(result)[5][400], WHITE)
