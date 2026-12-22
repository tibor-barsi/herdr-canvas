"""The exploded view of canvas-scene (SCN-14)."""

# ruff: noqa: E501  (long JavaScript snippets)

from __future__ import annotations

import os
from pathlib import Path

import pytest

from .scene_fixtures import box_stl, two_solid_step
from .support import block
from .test_scene_block import info, run, scene_page, set_value, shadow, wait_scene

pytestmark = pytest.mark.browser

# Two 10-cubes: the model spans x 0..40, its centre is x = 20, their centres x = 5 and 35.
PAIR = {"a.stl": box_stl((0, 0, 0)), "b.stl": box_stl((30, 0, 0))}
PARTS = [{"src": "a.stl"}, {"src": "b.stl"}]


def corners(owner) -> list[list[float]]:  # noqa: ANN001
    """The lower corner of every part's box."""
    return run(
        owner,
        "return el.parts.map((p) => p.box.min.toArray().map((v) => Math.round(v * 100) / 100));",
    )


def open_panel(owner):  # noqa: ANN001, ANN201
    shadow(owner, "[data-scene-tool=explode]").click()
    return shadow(owner, "[aria-label='Explode amount']")


def test_scn_14_the_slider_moves_parts_away_from_the_centre(owner, make) -> None:  # noqa: ANN001
    make(scene_page(PARTS, full=True), files=PAIR)
    wait_scene(owner)
    assert shadow(owner, "[data-panel=explode]").is_hidden()
    slider = open_panel(owner)
    camera = run(owner, "return el.camera.position.toArray();")
    set_value(slider, "100")
    assert corners(owner) == [[-15, 0, 0], [45, 0, 0]]
    assert shadow(owner, "[data-panel=explode]").inner_text().strip().endswith("100 %")
    set_value(slider, "50")
    assert corners(owner) == [[-7.5, 0, 0], [37.5, 0, 0]]
    assert run(owner, "return el.camera.position.toArray();") == camera
    shadow(owner, "canvas").focus()
    owner.page.keyboard.press("z")  # fit, only when asked
    assert run(owner, "return el.camera.position.toArray();") != camera
    set_value(slider, "0")
    assert corners(owner) == [[0, 0, 0], [30, 0, 0]]
    shadow(owner, "[data-scene-tool=explode]").click()
    assert shadow(owner, "[data-panel=explode]").is_hidden()


def test_scn_14_the_keys_step_by_ten_percent_and_stop_at_the_ends(owner, make) -> None:  # noqa: ANN001
    make(scene_page(PARTS, full=True), files=PAIR)
    wait_scene(owner)
    shadow(owner, "canvas").focus()
    press = owner.page.keyboard.press
    press("U")
    assert run(owner, "return el.feature('explode').capture();") == {"explode": 0}
    for _ in range(3):
        press("u")
    assert run(owner, "return el.feature('explode').capture();") == {"explode": 0.3}
    assert corners(owner)[0] == [-4.5, 0, 0]
    press("U")
    assert corners(owner)[0] == [-3, 0, 0]
    for _ in range(12):
        press("u")
    assert run(owner, "return el.feature('explode').capture();") == {"explode": 1}


def test_scn_14_concentric_parts_are_spread_along_the_up_axis(owner, make) -> None:  # noqa: ANN001
    files = {
        "pin.stl": box_stl((0, 0, 0)),
        "plate.stl": box_stl((-5, -5, 4), (20, 20, 2)),
    }
    make(scene_page([{"src": "pin.stl"}, {"src": "plate.stl"}], full=True), files=files)
    wait_scene(owner)
    set_value(open_panel(owner), "100")
    # Spacing is 1.5 times the taller part (10): -7.5 and +7.5 along z, x and y stay.
    assert corners(owner) == [[0, 0, -7.5], [-5, -5, 11.5]]


def test_scn_14_the_file_says_how_far_each_part_goes(owner, make) -> None:  # noqa: ANN001
    parts = [{"src": "a.stl", "explode": [0, 0, 80]}, {"src": "b.stl"}]
    make(scene_page(parts, full=True), files=PAIR)
    wait_scene(owner)
    set_value(open_panel(owner), "50")
    assert corners(owner) == [[0, 0, 40], [30, 0, 0]]


def test_scn_14_a_split_file_takes_one_displacement_per_part_name(owner, make) -> None:  # noqa: ANN001
    step = two_solid_step().replace("'left'", "'bolt 1'").replace("'right'", "'nut'")
    parts = [{"src": "two.step", "split": True, "explode": {"bolt": [0, 0, 20]}}]
    make(scene_page(parts, full=True), files={"two.step": step})
    wait_scene(owner)
    assert list(info(owner)) == ["bolt 1", "nut"]
    before = corners(owner)
    set_value(open_panel(owner), "100")
    after = corners(owner)
    assert after[0][2] == before[0][2] + 20  # "bolt" matches "bolt 1"
    assert after[1] == before[1]


def test_scn_14_one_part_has_no_explode_button(owner, make) -> None:  # noqa: ANN001
    make(scene_page([{"src": "a.stl"}], full=True), files=PAIR)
    wait_scene(owner)
    assert shadow(owner, "[data-scene-tool=explode]").is_hidden()


def test_scn_14_the_amount_survives_a_page_update_and_a_view(owner, make) -> None:  # noqa: ANN001
    made = make(scene_page(PARTS, full=True), files=PAIR)
    wait_scene(owner)
    set_value(open_panel(owner), "40")
    made.rewrite(scene_page(PARTS, full=True, units="mm"))
    owner.frame.wait_for_function(
        "() => document.querySelector('canvas-scene').shadowRoot"
        "?.querySelector('.size-note').textContent.includes('mm')"
    )
    assert corners(owner)[0] == [-6, 0, 0]
    assert shadow(owner, "[data-panel=explode]").is_visible()
    run(owner, "el.feature('explode').restore({explode: 1});")
    assert corners(owner)[0] == [-15, 0, 0]
    run(owner, "el.feature('explode').restore({});")
    assert corners(owner)[0] == [0, 0, 0]


def test_scn_14_a_bad_explode_entry_is_a_config_problem(owner, make) -> None:  # noqa: ANN001
    bad = block(
        "canvas-scene", "scene", {"parts": [{"src": "a.stl", "explode": [1, 2]}]}
    )
    make(bad, files=PAIR)
    error = shadow(owner, ".block-error")
    error.wait_for()
    assert '"explode" must be [x, y, z]' in error.inner_text()


def test_scn_14_the_floor_stays_under_the_exploded_parts(owner, make) -> None:  # noqa: ANN001
    files = {"a.stl": box_stl((0, 0, 0)), "b.stl": box_stl((0, 0, 30))}
    make(scene_page(PARTS, full=True), files=files)
    wait_scene(owner)
    set_value(open_panel(owner), "100")
    assert corners(owner)[0] == [0, 0, -15]
    floor = run(owner, "return el.feature('look').grid.position.z;")
    assert -17 < floor <= -15


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_scn_14_picture(owner, make, scheme) -> None:  # noqa: ANN001
    owner.page.emulate_media(color_scheme=scheme)
    owner.page.set_viewport_size({"width": 1129, "height": 792})
    files = {
        "base.stl": box_stl((0, 0, 0), (60, 40, 6)),
        "post.stl": box_stl((10, 10, 6), (10, 10, 20)),
        "lid.stl": box_stl((0, 0, 26), (60, 40, 4)),
    }
    make(
        scene_page([{"src": name} for name in files], full=True, units="mm"),
        files=files,
    )
    wait_scene(owner)
    set_value(open_panel(owner), "60")
    shadow(owner, "canvas").focus()
    owner.page.keyboard.press("z")
    assert shadow(owner, "[data-panel=explode]").is_visible()
    if folder := os.environ.get("SCENE_PNG_DIR"):
        owner.page.screenshot(path=str(Path(folder) / f"explode-{scheme}.png"))
