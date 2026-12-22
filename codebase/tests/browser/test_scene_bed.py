"""The print bed of ``canvas-scene`` (SCN-21)."""

# ruff: noqa: E501  (long JavaScript snippets)

from __future__ import annotations

import os
from pathlib import Path

import pytest

from .scene_fixtures import box_stl
from .support import until
from .test_scene_block import run, scene_page, shadow, wait_scene

pytestmark = pytest.mark.browser

FILES = {
    "block.stl": box_stl((10, 10, 0), (40, 30, 10)),
    "bracket.stl": box_stl((190, 10, 0), (30, 20, 10)),
    "tower.stl": box_stl((80, 80, 0), (10, 10, 60)),
    "plate.3mf": b"PK\x03\x04 a plate made for the test",
}
PARTS = [{"src": "block.stl"}, {"src": "bracket.stl"}, {"src": "tower.stl"}]
BED = {"size": [200, 150], "height": 50, "name": "Printer A", "file": "plate.3mf"}


def page(bed: dict = BED, parts: list = PARTS, **config: object) -> str:
    return scene_page(parts, full=True, **{"units": "mm", "bed": bed, **config})


def note(owner) -> str:  # noqa: ANN001
    return shadow(owner, ".bed-note").inner_text()


def extent(owner, name: str) -> list:  # noqa: ANN001
    """The corners of the box around one piece of the drawn bed."""
    return run(
        owner,
        "const o = el.feature('bed').group.getObjectByName(arg);"
        " const b = new el.THREE.Box3().setFromObject(o);"
        " return [b.min.toArray(), b.max.toArray()].map((v) => v.map((n) => Math.round(n * 10) / 10 + 0));",
        name,
    )


def positions(owner, name: str, axis: int) -> list:  # noqa: ANN001
    """The distinct coordinates of the grid lines that run across ``axis``."""
    return run(
        owner,
        "const p = el.feature('bed').group.getObjectByName(arg[0]).geometry.attributes.position;"
        " const out = new Set(); for (let i = 0; i < p.count; i += 2)"
        " if (p.getComponent(i, arg[1]) === p.getComponent(i + 1, arg[1])) out.add(p.getComponent(i, arg[1]));"
        " return [...out].sort((a, b) => a - b);",
        [name, axis],
    )


def test_scn_21_the_bed_replaces_the_floor_grid(owner, make) -> None:  # noqa: ANN001
    make(page(), files=FILES)
    wait_scene(owner)
    assert extent(owner, "plate")[0][:2] == [0, 0]
    assert extent(owner, "plate")[1] == [200, 150, -0.2]
    assert extent(owner, "space")[1] == [200, 150, 50]
    assert positions(owner, "major", 0) == [50, 100, 150]
    minor = positions(owner, "minor", 0)
    assert minor[:5] == [10, 20, 30, 40, 60] and minor[-1] == 190
    assert positions(owner, "major", 1) == [50, 100]
    assert run(owner, "return el.feature('look').grid.visible;") is False
    assert extent(owner, "label")[1][1] <= 0  # in front of the front edge


def test_scn_21_parts_beyond_the_bed_or_height_are_named(owner, make) -> None:  # noqa: ANN001
    make(page(), files=FILES)
    wait_scene(owner)
    assert note(owner) == "outside the bed: bracket, tower"
    assert run(owner, "return el.feature('bed').outlines.children.length;") == 2
    shadow(owner, "[aria-label='Show bracket']").click()
    assert note(owner) == "outside the bed: tower"


def test_scn_21_a_wide_and_high_enough_bed_has_no_note(owner, make) -> None:  # noqa: ANN001
    make(page({"size": [220, 150], "height": 60}), files=FILES)
    wait_scene(owner)
    assert shadow(owner, ".bed-note").is_hidden()
    assert shadow(owner, "[data-scene-tool='bed.file']").is_hidden()


def test_scn_21_a_centred_origin(owner, make) -> None:  # noqa: ANN001
    make(page({"size": [200, 150], "origin": "centre"}), files=FILES)
    wait_scene(owner)
    assert extent(owner, "plate")[0][:2] == [-100, -75]
    assert extent(owner, "plate")[1][:2] == [100, 75]
    assert note(owner) == "outside the bed: bracket, tower"


def test_scn_21_up_y_puts_the_bed_under_y_0(owner, make) -> None:  # noqa: ANN001
    files = {
        "a.stl": box_stl((10, 0, -40), (20, 10, 30)),
        "b.stl": box_stl((10, 0, 10)),
    }
    parts = [{"src": "a.stl"}, {"src": "b.stl"}]
    make(page({"size": [200, 150]}, parts, up="y"), files=files)
    wait_scene(owner)
    assert extent(owner, "plate") == [[0, -0.2, -150], [200, -0.2, 0]]
    assert note(owner) == "outside the bed: b"  # in front of the front edge


def test_scn_21_the_switch_by_menu_and_key_survives_a_rewrite(owner, make) -> None:  # noqa: ANN001
    made = make(page(), files=FILES)
    wait_scene(owner)
    shadow(owner, "[data-menu=Look]").click()
    switch = shadow(owner, "[data-scene-tool='bed']")
    assert switch.get_attribute("aria-pressed") == "true"
    switch.click()
    off = (
        "const b = el.feature('bed'); return [b.group.visible, el.feature('look').grid.visible,"
        " el.shadowRoot.querySelector('.bed-note').hidden];"
    )
    assert run(owner, off) == [False, True, True]
    made.rewrite(page(height=500))
    owner.frame.wait_for_function(
        "() => document.querySelector('canvas-scene').config.height === 500"
    )
    assert run(owner, off) == [False, True, True]
    shadow(owner, "canvas").focus()
    owner.page.keyboard.press("P")
    assert run(owner, off) == [True, False, False]


@pytest.mark.parametrize("by", ["mouse", "key"])
def test_scn_21_the_plate_file_downloads_under_its_name(owner, make, by) -> None:  # noqa: ANN001
    make(page(), files=FILES)
    wait_scene(owner)
    button = shadow(owner, "[data-scene-tool='bed.file']")
    assert button.inner_text() == "Download plate"
    with owner.page.expect_download(timeout=10000) as caught:
        if by == "mouse":
            button.click()
        else:
            button.focus()
            owner.page.keyboard.press("Enter")
    assert caught.value.suggested_filename == "plate.3mf"
    assert Path(caught.value.path()).read_bytes() == FILES["plate.3mf"]


def test_scn_21_a_page_script_cannot_start_the_download(owner, make) -> None:  # noqa: ANN001
    seen = []
    make(page(), files=FILES)
    wait_scene(owner)
    owner.page.on("download", lambda d: seen.append(d))
    owner.frame.evaluate(
        "() => { window.agentCanvas.downloadFile('plate.3mf');"
        " parent.postMessage({type: 'download', path: 'plate.3mf'}, '*'); }"
    )
    owner.page.wait_for_timeout(800)
    assert seen == []


def test_scn_21_a_plate_file_that_is_not_there_is_named(owner, make) -> None:  # noqa: ANN001
    make(page({"size": [200, 150], "file": "gone.3mf"}), files=FILES)
    wait_scene(owner)
    until(owner.page, lambda: "gone.3mf is not in the page folder" in note(owner))
    assert shadow(owner, "[data-scene-tool='bed.file']").is_hidden()


@pytest.mark.parametrize(
    ("config", "problem"),
    [
        ({"units": "m"}, '"units" to be "mm"'),
        ({"bed": {"size": [200]}}, "size"),
        ({"bed": {"size": [200, 150], "file": "../plate.3mf"}}, ".3mf"),
        ({"bed": {"size": [200, 150], "file": "plate.stl"}}, ".3mf"),
        ({"bed": {"size": [200, 150], "origin": "middle"}}, "origin"),
        ({"bed": {"size": [200, 150], "height": -1}}, "height"),
    ],
)
def test_scn_21_a_bad_bed_is_named(owner, make, config, problem) -> None:  # noqa: ANN001
    make(page(**config), files=FILES)
    box = owner.frame.locator("canvas-scene .block-error")
    box.wait_for()
    assert problem in box.inner_text()


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_scn_21_picture_of_the_bed(owner, make, scheme) -> None:  # noqa: ANN001
    owner.page.set_viewport_size({"width": 1129, "height": 792})
    owner.page.emulate_media(color_scheme=scheme)
    make(page(), files=FILES)
    wait_scene(owner)
    run(owner, "el.fitVisible(); el.zoom(0.8);")
    if folder := os.environ.get("SCENE_PNG_DIR"):
        owner.page.screenshot(path=str(Path(folder) / f"bed-{scheme}.png"))
