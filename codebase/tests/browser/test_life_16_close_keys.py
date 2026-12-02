"""Ctrl+W, Ctrl+Shift+W, Ctrl+Shift+T and "Close all" in the Herdr window (LIFE-16, #12)."""

# ruff: noqa: E501

from __future__ import annotations

import pytest

from .support import call
from .test_keys_navigation import World, in_frame

pytestmark = pytest.mark.browser

TABS_A = "(id) => [...document.querySelectorAll(`.hv-card[data-session='${id}'] .hv-pt`)].map((e) => e.title)"
OTHER_ROW = '.hv-row[title="Not in Herdr"]'


@pytest.fixture
def world(owner, tmp_path):  # noqa: ANN001, ANN201
    found = World(owner, tmp_path)
    a = found.ids["a"]
    folder = owner.hub.state.session_of(owner.hub.pool_of(a)).folder
    (folder / "second.html").write_text("<p>second</p>")
    body = {"project": str(folder.parent), "name": "second.html"}
    call(owner, "POST", f"/api/sessions/{a}/show", json=body)
    found.page.wait_for_function(f"({TABS_A})('{a}').length === 2", arg=None)
    return found


def tabs_of(world, name: str = "a") -> list[str]:  # noqa: ANN001
    return world.page.evaluate(TABS_A, world.ids[name])


def until(world, test: str, arg=None) -> None:  # noqa: ANN001
    world.page.wait_for_function(test, arg=arg, timeout=5000)


def test_life_16_ctrl_w_closes_the_page_in_view_and_ctrl_shift_t_reopens_it(
    world,
) -> None:  # noqa: ANN001
    a = world.ids["a"]
    shown = world.page.evaluate(
        "() => document.querySelector('.hv-card.focus .hv-pt.on').title"
    )
    world.page.evaluate(
        "() => window.addEventListener('keydown', (e) => { window.cancelled = e.defaultPrevented; })"
    )
    world.press("Control+w")
    until(world, f"() => ({TABS_A})('{a}').length === 1")
    assert shown not in tabs_of(world)
    assert world.page.evaluate("window.cancelled") is True  # the window stays open
    world.press("Control+Shift+T")
    until(world, f"() => ({TABS_A})('{a}').length === 2")
    # From inside the page frame.
    in_frame(world)
    world.press("Control+w")
    until(world, f"() => ({TABS_A})('{a}').length === 1")
    world.page.locator(".hv-reopen").click()  # the mouse route of Ctrl+Shift+T
    until(world, f"() => ({TABS_A})('{a}').length === 2")


def test_life_16_a_pinned_page_is_not_closed_and_the_owner_is_told(world) -> None:  # noqa: ANN001
    world.press("Alt+p")
    until(
        world,
        "() => document.querySelector('.hv-card.focus .hv-pt.on .hv-pin') !== null",
    )
    world.press("Control+w")
    until(
        world, "() => document.getElementById('copied').classList.contains('visible')"
    )
    assert "pinned" in world.page.locator("#copied").inner_text()
    assert len(tabs_of(world)) == 2


def test_life_16_ctrl_shift_w_empties_a_herdr_card_which_keeps_its_slot(world) -> None:  # noqa: ANN001
    a = world.ids["a"]
    in_frame(world)
    world.press("Control+Shift+W")
    until(world, f"() => ({TABS_A})('{a}').length === 0")
    assert world.page.locator(f'.hv-card[data-session="{a}"]').count() == 1
    world.press("Control+Shift+T")
    until(world, f"() => ({TABS_A})('{a}').length === 2")
    # The mouse routes: the page tab's and the card header's close marks.
    world.page.locator(f'.hv-card[data-session="{a}"] .hv-pt .hv-x').first.click()
    until(world, f"() => ({TABS_A})('{a}').length === 1")
    world.page.locator(f'.hv-card[data-session="{a}"] .hv-chead .hv-x').click()
    until(world, f"() => ({TABS_A})('{a}').length === 0")


def test_life_16_close_all_empties_not_in_herdr_and_ctrl_shift_t_brings_it_back(
    world,
) -> None:  # noqa: ANN001
    a = world.ids["a"]
    assert world.page.locator(OTHER_ROW).count() == 1
    world.page.locator(f"{OTHER_ROW} .hv-x").click()
    until(world, f"() => document.querySelector('{OTHER_ROW}') === null")
    assert len(tabs_of(world)) == 2  # the Herdr cards keep their pages
    world.press("Control+Shift+T")
    until(world, f"() => document.querySelector('{OTHER_ROW}') !== null")
    in_frame(world)
    world.press("Control+Alt+w")  # the key of "Close all"
    until(world, f"() => document.querySelector('{OTHER_ROW}') === null")
    assert world.page.locator(f'.hv-card[data-session="{a}"]').count() == 1


def test_life_16_the_close_keys_are_listed_in_the_overview(world) -> None:  # noqa: ANN001
    world.press("?")
    for action, key in (("page.close", "Ctrl+w"), ("card.close", "Ctrl+W"),
                        ("other.close", "Ctrl+Alt+w"), ("closed.reopen", "Ctrl+T")):  # fmt: skip
        row = world.page.locator(f'#key-help dt[data-action="{action}"]')
        assert row.inner_text() == key
