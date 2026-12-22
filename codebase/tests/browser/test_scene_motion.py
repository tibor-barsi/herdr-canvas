"""Moving the joints of a mechanism in canvas-scene (SCN-19)."""

# ruff: noqa: E501  (long JavaScript snippets)

from __future__ import annotations

import os
from pathlib import Path

import pytest

from .scene_fixtures import box_stl
from .support import block
from .test_scene_block import run, scene_page, set_value, shadow, wait_scene

pytestmark = pytest.mark.browser

# A two-link arm in the XY plane: shoulder at the origin, elbow at x = 100, tip at x = 180.
ARM = {
    "upper.stl": box_stl((0, -5, 0), (100, 10, 10)),
    "fore.stl": box_stl((100, -5, 0), (80, 10, 10)),
}
ARM_PARTS = [{"src": "upper.stl"}, {"src": "fore.stl"}]


def turn(name: str, parts: list[str], x: float = 0, **more) -> dict:  # noqa: ANN003
    return {"name": name, "type": "rotate", "parts": parts, "axis": [0, 0, 2],
            "origin": [x, 0, 0], "min": -180, "max": 180, **more}  # fmt: skip


JOINTS = [turn("shoulder", ["upper", "fore"]), turn("elbow", ["fore"], 100)]


def tip(owner) -> list[float]:  # noqa: ANN001
    """Where the forearm's far end (180, 0, 5) is now."""
    return run(
        owner,
        "return new el.THREE.Vector3(180, 0, 5).applyMatrix4(el.parts[1].object.matrixWorld)"
        ".toArray().map((v) => Math.round(v * 1000) / 1000);",
    )


def values(owner) -> dict:  # noqa: ANN001
    return run(owner, "return el.feature('motion').capture().joints;")


def slider(owner, name: str):  # noqa: ANN001, ANN201
    return shadow(owner, f"input[aria-label='Joint {name}']")


def open_panel(owner) -> None:  # noqa: ANN001
    shadow(owner, "[data-scene-tool=motion]").click()


def play(owner):  # noqa: ANN001, ANN201
    return shadow(owner, "[data-panel=motion] .motion-play")


def test_scn_19_a_later_joint_is_carried_by_the_earlier_one(owner, make) -> None:  # noqa: ANN001
    make(scene_page(ARM_PARTS, full=True, joints=JOINTS), files=ARM)
    wait_scene(owner)
    open_panel(owner)
    assert tip(owner) == [180, 0, 5]
    set_value(slider(owner, "shoulder"), "90")
    assert tip(owner) == [0, 180, 5]
    # The elbow is now at (0, 100); 90 degrees more points the forearm along -x.
    set_value(slider(owner, "elbow"), "90")
    assert tip(owner) == [-80, 100, 5]
    assert tip(owner) != [
        100,
        80,
        5,
    ]  # the elbow turned at its unmoved place would miss
    assert "90 °" in shadow(owner, "[data-panel=motion]").inner_text()


def test_scn_19_slides_and_coupled_joints_follow(owner, make) -> None:  # noqa: ANN001
    joints = [
        {"name": "travel", "type": "slide", "parts": ["upper"], "axis": [0, 3, 0],
         "min": -60, "max": 60, "value": 100},
        {"name": "belt", "type": "slide", "parts": ["fore"], "axis": [0, 0, 1],
         "with": {"joint": "travel", "ratio": -0.5}},
    ]  # fmt: skip
    make(scene_page(ARM_PARTS, full=True, units="mm", joints=joints), files=ARM)
    wait_scene(owner)
    open_panel(owner)
    assert values(owner) == {"travel": 60}  # clamped into the range
    assert tip(owner) == [180, 0, -25]
    assert slider(owner, "belt").count() == 0
    set_value(slider(owner, "travel"), "38")
    assert tip(owner) == [180, 0, -14]
    text = shadow(owner, "[data-panel=motion]").inner_text()
    assert "38 mm" in text and "-19 mm" in text
    assert run(owner, "return el.parts[0].box.min.toArray();") == [0, 33, 0]


def test_scn_19_play_sweeps_and_stops_on_drag_and_when_hidden(owner, make) -> None:  # noqa: ANN001
    make(scene_page(ARM_PARTS, full=True, joints=JOINTS), files=ARM)
    wait_scene(owner)
    open_panel(owner)
    owner.page.wait_for_timeout(200)
    assert values(owner)["shoulder"] == 0  # never plays by itself
    run(
        owner,
        "window.__lists = 0; const update = el.list.update.bind(el.list);"
        " el.list.update = (g) => { window.__lists += 1; update(g); };",
    )
    play(owner).click()
    owner.page.wait_for_timeout(600)
    moving = values(owner)["shoulder"]
    # From the middle of the range, a quarter turn of the 4 s sine reaches the end.
    assert 30 < moving <= 180
    assert values(owner)["elbow"] == 0
    assert play(owner).inner_text() == "Stop"
    assert owner.frame.evaluate("window.__lists") == 0
    set_value(slider(owner, "elbow"), "10")
    assert play(owner).inner_text() == "Play"
    held = values(owner)
    owner.page.wait_for_timeout(200)
    assert values(owner) == held
    play(owner).click()
    owner.page.wait_for_timeout(100)
    owner.frame.evaluate(
        "document.dispatchEvent(new CustomEvent('agentcanvas:hidden'))"
    )
    held = values(owner)
    owner.page.wait_for_timeout(200)
    assert values(owner) == held and play(owner).inner_text() == "Play"


def test_scn_19_every_control_works_by_key(owner, make) -> None:  # noqa: ANN001
    make(scene_page(ARM_PARTS, full=True, joints=JOINTS), files=ARM)
    wait_scene(owner)
    shadow(owner, "canvas").focus()
    press = owner.page.keyboard.press
    press(")")  # 5 % of 360 degrees
    assert values(owner) == {"shoulder": 18, "elbow": 0}
    press("N")
    press("(")
    assert values(owner) == {"shoulder": 18, "elbow": -18}
    press("p")
    owner.page.wait_for_timeout(300)
    press("p")
    held = values(owner)
    assert held["elbow"] != -18 and held["shoulder"] == 18
    owner.page.wait_for_timeout(200)
    assert values(owner) == held


def test_scn_19_the_values_survive_a_page_update_and_a_view(owner, make) -> None:  # noqa: ANN001
    made = make(scene_page(ARM_PARTS, full=True, joints=JOINTS), files=ARM)
    wait_scene(owner)
    open_panel(owner)
    set_value(slider(owner, "shoulder"), "90")
    made.rewrite(scene_page(ARM_PARTS, full=True, units="mm", joints=JOINTS))
    owner.frame.wait_for_function(
        "() => document.querySelector('canvas-scene').shadowRoot"
        "?.querySelector('.size-note').textContent.includes('mm')"
    )
    assert tip(owner) == [0, 180, 5]
    assert slider(owner, "shoulder").is_visible()
    run(owner, "el.feature('motion').restore({joints: {elbow: 90}});")
    assert tip(owner) == [100, 80, 5] and values(owner) == {"shoulder": 0, "elbow": 90}
    run(owner, "el.feature('motion').restore({});")
    assert tip(owner) == [180, 0, 5]


def test_scn_19_one_panel_is_open_at_a_time_and_no_joints_no_button(
    owner, make
) -> None:  # noqa: ANN001
    made = make(scene_page(ARM_PARTS, full=True, joints=JOINTS), files=ARM)
    wait_scene(owner)
    open_panel(owner)
    shadow(owner, "[data-scene-tool=explode]").click()
    assert shadow(owner, "[data-panel=motion]").is_hidden()
    assert shadow(owner, "[data-panel=explode]").is_visible()
    open_panel(owner)
    assert shadow(owner, "[data-panel=explode]").is_hidden()
    made.rewrite(scene_page(ARM_PARTS, full=True))
    shadow(owner, "[data-scene-tool=motion]").wait_for(state="hidden")
    assert shadow(owner, "[data-panel=motion]").is_hidden()


BAD = {
    "range": ([turn("a", ["upper"], min=5, max=5)], '"min" must be below "max"'),
    "axis": ([turn("a", ["upper"], axis=[0, 0, 0])], '"axis" must not be zero'),
    "with": ([turn("a", ["upper"], **{"with": {"joint": "b", "ratio": 1}})], 'unknown joint "b"'),
    "loop": (
        [turn("a", ["upper"], **{"with": {"joint": "b", "ratio": 1}}),
         turn("b", ["fore"], **{"with": {"joint": "a", "ratio": 1}})],
        "follow each other",
    ),
}  # fmt: skip


def test_scn_19_a_bad_joint_is_a_config_problem(owner, make) -> None:  # noqa: ANN001
    html = "".join(
        block("canvas-scene", name, {"parts": ARM_PARTS, "joints": joints})
        for name, (joints, _) in BAD.items()
    )
    make(html, files=ARM)
    owner.frame.wait_for_function(
        "n => [...document.querySelectorAll('canvas-scene')].filter((e) => "
        "e.shadowRoot?.querySelector('.block-error')).length === n",
        arg=len(BAD),
    )
    texts = owner.frame.evaluate(
        "[...document.querySelectorAll('canvas-scene')].map((e) => "
        "e.shadowRoot.querySelector('.block-error').textContent)"
    )
    for text, (_, expected) in zip(texts, BAD.values(), strict=True):
        assert expected in text, (expected, text)


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_scn_19_picture(owner, make, scheme) -> None:  # noqa: ANN001
    owner.page.emulate_media(color_scheme=scheme)
    owner.page.set_viewport_size({"width": 1129, "height": 792})
    joints = [*JOINTS, {"name": "gear", "type": "rotate", "parts": ["upper"], "axis": [1, 0, 0],
                        "with": {"joint": "elbow", "ratio": 2}}]  # fmt: skip
    make(scene_page(ARM_PARTS, full=True, units="mm", joints=joints), files=ARM)
    wait_scene(owner)
    open_panel(owner)
    set_value(slider(owner, "shoulder"), "35")
    set_value(slider(owner, "elbow"), "60")
    if folder := os.environ.get("SCENE_PNG_DIR"):
        owner.page.screenshot(path=str(Path(folder) / f"motion-{scheme}.png"))
