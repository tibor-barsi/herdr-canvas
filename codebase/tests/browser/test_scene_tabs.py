"""Prepared views of the 3D view as tabs (SCN-12)."""

# ruff: noqa: E501  (long JavaScript snippets)

from __future__ import annotations

import os
from pathlib import Path

import pytest

from .scene_fixtures import two_solid_step
from .test_scene_block import (
    direction,
    info,
    run,
    scene_page,
    shadow,
    wait_scene,
)
from .test_scene_full import FILES, PARTS, rect

pytestmark = pytest.mark.browser

VIEWS = [
    {"name": "Plate", "from": [0, -1, 0], "hide": ["post"]},
    {
        "name": "Post",
        "from": [1, 0, 0],
        "target": [15, 15, 25],
        "distance": 100,
        "see_through": ["base"],
        "section": {"axis": "x", "value": 15, "flip": True},
        "perspective": False,
        "labels": False,
        "explode": 0.4,
    },
    {"name": "All", "from": [0, 0, 1]},
]


def settled(owner) -> None:  # noqa: ANN001
    owner.frame.wait_for_function(
        "() => !document.querySelector('canvas-scene').feature('tabs').moving"
    )


def tab(owner, name: str):  # noqa: ANN001, ANN201
    return shadow(owner, ".view-tabs button").filter(has_text=name)


def active(owner) -> list[str]:  # noqa: ANN001
    return shadow(owner, ".view-tabs button[aria-pressed=true]").all_inner_texts()


def pose(owner) -> list[float]:  # noqa: ANN001
    return run(
        owner,
        "return [...el.camera.position.toArray(), ...el.controls.target.toArray()].map((v) => Math.round(v * 100) / 100);",
    )


def open_tabs(owner, make, views=VIEWS, **config):  # noqa: ANN001, ANN003, ANN201
    made = make(scene_page(PARTS, full=True, views=views, **config), files=FILES)
    wait_scene(owner)
    settled(owner)
    return made


def test_scn_12_the_first_view_is_applied_when_the_page_opens(owner, make) -> None:  # noqa: ANN001
    open_tabs(owner, make)
    assert shadow(owner, ".view-tabs button").all_inner_texts() == [
        "Plate",
        "Post",
        "All",
    ]
    assert active(owner) == ["Plate"]
    assert not info(owner)["post"]["visible"] and info(owner)["base"]["visible"]
    # Without a target the visible parts are fitted: the middle of the 60 x 40 x 10 plate.
    assert pose(owner)[3:] == [30, 20, 5]
    assert direction(owner) == pytest.approx([0, -1, 0])


def test_scn_12_a_click_applies_the_whole_view(owner, make) -> None:  # noqa: ANN001
    open_tabs(owner, make)
    run(
        owner, "el.feature('explode').restore = (saved) => { window.__saved = saved; };"
    )
    tab(owner, "Post").click()
    settled(owner)
    assert active(owner) == ["Post"]
    assert info(owner)["post"]["visible"] and info(owner)["base"]["opacity"] < 0.5
    assert pose(owner) == [115, 15, 25, 15, 15, 25]
    assert run(owner, "return el.state.section;") == {
        "axis": "x",
        "value": 15,
        "flip": True,
    }
    assert run(owner, "return el.camera.isOrthographicCamera === true;")
    assert not run(owner, "return el.feature('labels').on;")
    assert owner.frame.evaluate("window.__saved.explode") == 0.4
    tab(owner, "All").click()
    settled(owner)
    assert info(owner)["base"]["opacity"] == 1 and info(owner)["post"]["visible"]
    assert run(owner, "return el.state.section.axis;") is None
    assert owner.frame.evaluate("window.__saved.explode") == 0
    assert direction(owner) == pytest.approx([0, 0, 1], abs=0.002)


def test_scn_12_the_keys_step_through_the_views(owner, make) -> None:  # noqa: ANN001
    open_tabs(owner, make)
    shadow(owner, "canvas").focus()
    for key, expected in ((">", "Post"), (">", "All"), (">", "Plate"), ("<", "All")):
        owner.page.keyboard.press(key)
        settled(owner)
        assert active(owner) == [expected]


def test_scn_12_the_camera_moves_there_and_jumps_with_reduced_motion(
    owner, make
) -> None:  # noqa: ANN001
    open_tabs(owner, make)
    click_and_read = "el.shadowRoot.querySelectorAll('.view-tabs button')[arg].click(); return el.camera.position.x;"
    assert run(owner, click_and_read, 1) != pytest.approx(115)  # still on its way
    settled(owner)
    assert pose(owner)[0] == 115
    tab(owner, "All").click()
    settled(owner)
    owner.page.emulate_media(reduced_motion="reduce")
    assert run(owner, click_and_read, 1) == pytest.approx(115)


@pytest.mark.parametrize("change", ["camera", "part", "section"])
def test_scn_12_the_owners_change_takes_the_highlight_away(owner, make, change) -> None:  # noqa: ANN001
    open_tabs(owner, make)
    if change == "camera":
        shadow(owner, "canvas").focus()
        owner.page.keyboard.press("ArrowLeft")
    elif change == "part":
        shadow(owner, "[aria-label='Show post']").click()
    else:
        shadow(owner, "[aria-label='Section plane X']").click()
    assert active(owner) == []


def test_scn_12_the_owners_changes_survive_a_page_update(owner, make) -> None:  # noqa: ANN001
    made = open_tabs(owner, make)
    tab(owner, "All").click()
    settled(owner)
    shadow(owner, "[aria-label='Show post']").click()
    shadow(owner, "canvas").focus()
    owner.page.keyboard.press("ArrowLeft")
    before = pose(owner)
    made.rewrite(scene_page(PARTS, full=True, views=VIEWS, units="mm"))
    owner.frame.wait_for_function(
        "() => document.querySelector('canvas-scene').shadowRoot"
        "?.querySelector('.size-note').textContent.includes('mm')"
    )
    settled(owner)
    assert pose(owner) == before and not info(owner)["post"]["visible"]
    assert active(owner) == []


def test_scn_12_an_unknown_name_is_ignored_when_a_split_file_could_supply_it(
    owner, make
) -> None:  # noqa: ANN001
    views = [{"name": "One", "hide": ["no such solid"]}]
    make(
        scene_page([{"src": "two.step", "split": True}], full=True, views=views),
        files={"two.step": two_solid_step()},
    )
    wait_scene(owner)
    assert [p["visible"] for p in info(owner).values()] == [True, True]
    assert active(owner) == ["One"]


def test_scn_12_a_split_part_named_in_the_first_view_is_hidden(owner, make) -> None:  # noqa: ANN001
    make(
        scene_page(
            [{"src": "two.step", "split": True}],
            full=True,
            views=[{"name": "One", "hide": ["left"]}],
        ),
        files={"two.step": two_solid_step()},
    )
    wait_scene(owner)
    assert not info(owner)["left"]["visible"] and info(owner)["right"]["visible"]
    assert active(owner) == ["One"]


@pytest.mark.parametrize("enlarged", [False, True])
def test_scn_12_many_tabs_stay_clear_of_the_view_bar(owner, make, enlarged) -> None:  # noqa: ANN001
    owner.page.set_viewport_size({"width": 1129, "height": 792})
    views = [{"name": f"Prepared view {i}"} for i in range(14)]
    labels = [{"text": f"label {i}", "at": [30, 0, 5]} for i in range(5)]
    make(scene_page(PARTS, full=not enlarged, views=views, labels=labels), files=FILES)
    wait_scene(owner)
    if enlarged:
        assert shadow(owner, ".view-tabs").is_hidden()
        shadow(owner, ".enlarge").click()

    def clear(other: str, a: dict) -> None:
        if shadow(owner, other).first.is_hidden():
            return
        b = rect(owner, other)
        assert (
            a["x"] + a["w"] <= b["x"]
            or b["x"] + b["w"] <= a["x"]
            or a["y"] + a["h"] <= b["y"]
            or b["y"] + b["h"] <= a["y"]
        ), (other, a, b)

    def check() -> None:
        tabs = rect(owner, ".view-tabs")
        for other in (".bar-view", ".scene-side", ".bar-use", ".enlarge"):
            clear(other, tabs)
        assert (
            tabs["x"] + tabs["w"] <= tabs["W"] and tabs["y"] + tabs["h"] < tabs["H"] / 2
        )
        for i in range(5):
            label = f".scene-label[data-label='{i}']"
            if shadow(owner, label).is_visible():
                for other in (".view-tabs", ".bar-view", ".scene-side", ".bar-use"):
                    clear(other, rect(owner, label))

    check()
    shadow(owner, "[aria-label='Section plane X']").click()
    check()
    for _ in range(2):  # folding and opening the list moves the view bar
        shadow(owner, ".fold-list").click()
        check()
    if folder := os.environ.get("SCENE_PNG_DIR"):
        owner.page.screenshot(path=str(Path(folder) / f"tabs-many-{int(enlarged)}.png"))


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_scn_12_a_picture_of_the_tabs(owner, make, scheme) -> None:  # noqa: ANN001
    owner.page.set_viewport_size({"width": 1129, "height": 792})
    owner.page.emulate_media(color_scheme=scheme)
    open_tabs(
        owner, make, views=VIEWS, labels=[{"text": "post top", "at": [15, 15, 40]}]
    )
    tab(owner, "All").click()
    settled(owner)
    assert rect(owner, ".view-tabs")["x"] == 12
    if folder := os.environ.get("SCENE_PNG_DIR"):
        owner.page.screenshot(path=str(Path(folder) / f"tabs-{scheme}.png"))


BAD = {
    "shape": ([1], "view 1: must be an object"),
    "no-name": ([{}], 'view 1: key "name" is required'),
    "twice": ([{"name": "a"}, {"name": "a"}], 'two views are called "a"'),
    "from": ([{"name": "a", "from": [0, 0, 0]}], '"from" must be'),
    "section": (
        [{"name": "a", "section": {"axis": "q", "value": 1}}],
        "one of x, y, z",
    ),
    "explode": ([{"name": "a", "explode": 2}], '"explode" must be between 0 and 1'),
    "part": ([{"name": "a", "hide": ["nut"]}], 'no part or group is called "nut"'),
}


@pytest.mark.parametrize("case", BAD)
def test_scn_12_a_bad_view_gives_one_clear_problem(owner, make, case) -> None:  # noqa: ANN001
    views, problem = BAD[case]
    make(scene_page(PARTS, views=views), files=FILES)
    error = shadow(owner, ".block-error")
    error.wait_for()
    assert problem in error.inner_text()
