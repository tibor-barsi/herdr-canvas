"""The full 3D view: layout, enlarge button, look switches, see-through (SCN-09, SCN-10)."""

# ruff: noqa: E501  (long JavaScript snippets)

from __future__ import annotations

import os
from pathlib import Path

import pytest

from helpers import decode_png

from .scene_fixtures import box_stl, two_solid_step
from .support import call
from .test_scene_block import (
    direction,
    info,
    keep_picture,
    near,
    run,
    scene_page,
    shadow,
    wait_scene,
)

pytestmark = pytest.mark.browser

FILES = {
    "base.stl": box_stl((0, 0, 0), (60, 40, 10)),
    "post.stl": box_stl((10, 10, 10), (10, 10, 30)),
}
PARTS = [
    {"src": "base.stl", "group": "frame", "colour": "#4e8fc7"},
    {"src": "post.stl", "group": "frame", "colour": "#d9914a"},
]


def rect(owner, selector: str) -> dict:  # noqa: ANN001
    """The rectangle of an element of the scene, in the page's own pixels."""
    return shadow(owner, selector).first.evaluate(
        "(e) => { const r = e.getBoundingClientRect();"
        " return {x: r.x, y: r.y, w: r.width, h: r.height,"
        " W: innerWidth, H: innerHeight}; }"
    )


def fills_the_page(owner) -> bool:  # noqa: ANN001
    """True when the model's canvas covers the whole page frame."""
    r = rect(owner, "canvas")
    return abs(r["w"] - r["W"]) <= 1 and abs(r["h"] - r["H"]) <= 1


def visible_height(owner) -> float:  # noqa: ANN001
    """The model height that the view shows at the orbit target."""
    return run(
        owner,
        "const c = el.camera, d = c.position.distanceTo(el.controls.target);"
        " return c.isPerspectiveCamera ? 2 * d * Math.tan(c.fov * Math.PI / 360)"
        " : (c.top - c.bottom) / c.zoom;",
    )


@pytest.mark.parametrize("size", [(1129, 792), (1900, 1000)])
def test_scn_10_a_full_scene_fills_the_page_and_its_bars_do_not_overlap(
    owner, make, size
) -> None:  # noqa: ANN001
    owner.page.set_viewport_size({"width": size[0], "height": size[1]})
    make(scene_page(PARTS, full=True, units="mm"), files=FILES)
    wait_scene(owner)
    assert fills_the_page(owner)
    boxes = [rect(owner, s) for s in (".bar-view", ".scene-side", ".bar-use")]
    for box in boxes:
        assert box["x"] >= 0 and box["y"] >= 0
        assert box["x"] + box["w"] <= box["W"] and box["y"] + box["h"] <= box["H"]
    for i, a in enumerate(boxes):
        for b in boxes[i + 1 :]:
            apart = (
                a["x"] + a["w"] <= b["x"] or b["x"] + b["w"] <= a["x"]
                or a["y"] + a["h"] <= b["y"] or b["y"] + b["h"] <= a["y"]
            )  # fmt: skip
            assert apart, (a, b)
    assert shadow(owner, ".enlarge").is_hidden()  # it cannot get any larger
    if folder := os.environ.get("SCENE_PNG_DIR"):  # set by hand to view the pictures
        owner.page.screenshot(path=str(Path(folder) / f"full-{size[0]}.png"))


def test_scn_10_a_small_scene_enlarges_and_goes_back(owner, make) -> None:  # noqa: ANN001
    make("<h1>Part</h1>" + scene_page(PARTS, height=300), files=FILES)
    wait_scene(owner)
    assert not fills_the_page(owner)
    assert shadow(owner, "[data-menu=Look]").is_hidden()
    owner.page.set_viewport_size({"width": 1129, "height": 792})
    shadow(owner, ".enlarge").click()
    assert fills_the_page(owner)
    assert shadow(owner, "[data-menu=Look]").is_visible()
    back, bar = rect(owner, ".enlarge"), rect(owner, ".bar-view")
    assert back["x"] + back["w"] <= bar["x"]  # the way back is never covered
    shadow(owner, ".enlarge").click()
    assert rect(owner, ".viewer")["h"] == pytest.approx(300, abs=3)
    assert shadow(owner, "[data-menu=Look]").is_hidden()


def test_scn_10_the_parts_list_folds_away_in_the_full_view(owner, make) -> None:  # noqa: ANN001
    make(scene_page(PARTS, full=True), files=FILES)
    wait_scene(owner)
    wide = rect(owner, ".scene-side")
    shadow(owner, ".fold-list").click()
    folded = rect(owner, ".scene-side")
    assert folded["w"] < wide["w"] and folded["h"] < 60
    assert shadow(owner, ".part-row").first.is_hidden()
    shadow(owner, ".fold-list").click()
    assert shadow(owner, ".part-row").first.is_visible()


def test_scn_09_edges_and_grid_are_on_in_the_full_view_and_switch_off(
    owner, make
) -> None:  # noqa: ANN001
    make(scene_page(PARTS, full=True), files=FILES)
    wait_scene(owner)
    state = (
        "const look = el.features[0]; const lines = [...look.edges.values()].flat();"
        " return [lines.length, lines.filter((l) => l.visible).length, look.grid.visible];"
    )
    assert run(owner, state) == [2, 2, True]
    shadow(owner, "[data-menu=Look]").click()
    shadow(owner, "[data-scene-tool='look.edges']").click()
    shadow(owner, "[data-scene-tool='look.grid']").click()
    assert run(owner, state) == [2, 0, False]
    # A box has twelve edges; the triangle diagonals are not drawn.
    edges = "return [...el.features[0].edges.values()][0][0].geometry.attributes.position.count / 2;"
    assert run(owner, edges) == 12


def test_scn_09_the_view_without_perspective_keeps_direction_and_size(
    owner, make
) -> None:  # noqa: ANN001
    make(scene_page(PARTS, full=True), files=FILES)
    wait_scene(owner)
    before = visible_height(owner)
    shadow(owner, "[data-menu=Look]").click()
    toggle = shadow(owner, "[data-scene-tool='look.perspective']")
    toggle.click()
    assert toggle.get_attribute("aria-pressed") == "false"
    assert run(owner, "return el.camera.isOrthographicCamera === true;")
    assert visible_height(owner) == pytest.approx(before, rel=0.01)
    # Without perspective a near and a far edge of the same length look equally long.
    lengths = run(
        owner,
        "el.setView('front'); const p = (x, y, z) => new el.THREE.Vector3(x, y, z).project(el.camera).x;"
        " return [p(60, 0, 0) - p(0, 0, 0), p(60, 40, 0) - p(0, 40, 0)];",
    )
    assert lengths[0] == pytest.approx(lengths[1], rel=1e-6)
    toggle.click()
    assert run(owner, "return el.camera.isPerspectiveCamera === true;")


def test_scn_02_see_through_works_for_a_part_and_for_a_group(owner, make) -> None:  # noqa: ANN001
    make(scene_page(PARTS), files=FILES)
    wait_scene(owner)
    shadow(owner, "[aria-label='See-through: post']").click()
    assert info(owner)["post"]["opacity"] < 0.5 and info(owner)["base"]["opacity"] == 1
    group = shadow(owner, "[aria-label='See-through: group frame']")
    group.click()
    assert all(p["opacity"] < 0.5 for p in info(owner).values())
    assert group.get_attribute("aria-pressed") == "true"
    group.click()
    assert all(p["opacity"] == 1 for p in info(owner).values())


def test_scn_10_look_and_section_survive_a_page_update(owner, make) -> None:  # noqa: ANN001
    made = make(scene_page(PARTS, full=True), files=FILES)
    wait_scene(owner)
    shadow(owner, "[data-menu=Look]").click()
    shadow(owner, "[data-scene-tool='look.perspective']").click()
    shadow(owner, "[aria-label='Section plane X']").click()
    made.rewrite(scene_page(PARTS, full=True, units="mm"))
    owner.frame.wait_for_function(
        "() => document.querySelector('canvas-scene').shadowRoot"
        "?.querySelector('.size-note').textContent.includes('mm')"
    )
    assert run(
        owner,
        "return [el.camera.isOrthographicCamera === true, el.state.section.axis];",
    ) == [True, "x"]


def test_scn_10_fit_keeps_the_model_clear_of_the_open_parts_list(owner, make) -> None:  # noqa: ANN001
    files = {"beam.stl": box_stl((0, 0, 0), (400, 20, 20))}
    make(scene_page([{"src": "beam.stl"}], full=True), files=files)
    wait_scene(owner)
    right_edge = (
        "el.setView('front'); const p = new el.THREE.Vector3(400, 0, 0).project(el.camera);"
        " return (p.x + 1) / 2 * innerWidth;"
    )
    assert run(owner, right_edge) < rect(owner, ".scene-side")["x"]
    open_edge = run(owner, right_edge)
    shadow(owner, ".fold-list").click()
    assert run(owner, right_edge) > open_edge  # the folded list leaves more room


def test_scn_02_parts_without_a_colour_are_drawn_in_the_colour_of_the_list(
    owner, make
) -> None:  # noqa: ANN001
    make(scene_page([{"src": "base.stl"}, {"src": "post.stl"}]), files=FILES)
    wait_scene(owner)
    drawn = run(
        owner, "return el.parts.map((p) => '#' + p.materials[0].color.getHexString());"
    )
    assert drawn == [info(owner)[name]["colour"] for name in ("base", "post")]
    assert drawn[0] != drawn[1]


# ---- keys (SCN-11) ------------------------------------------------------------------


def camera_side(owner) -> list[float]:  # noqa: ANN001
    """The rounded unit vector from the orbit target to the camera."""
    return [round(v, 2) for v in direction(owner)]


def test_scn_11_every_tool_of_the_full_view_works_by_key(owner, make) -> None:  # noqa: ANN001
    make(scene_page(PARTS, full=True), files=FILES)
    wait_scene(owner)
    press = owner.page.keyboard.press
    shadow(owner, "canvas").focus()
    press("3")
    assert camera_side(owner) == [0, -1, 0]
    press("4")
    assert camera_side(owner) == [1, 0, 0]
    press("ArrowUp")  # 10 degrees higher
    assert camera_side(owner) == [0.98, 0, 0.17]
    target = run(owner, "return el.controls.target.toArray();")
    press("Shift+ArrowUp")
    assert run(owner, "return el.controls.target.z;") < target[2]
    before = visible_height(owner)
    press("+")
    assert visible_height(owner) == pytest.approx(before / 1.15, rel=0.01)
    press("z")
    for key, expected in (("s", "x"), ("s", "y"), ("s", "z"), ("s", None)):
        press(key)
        assert run(owner, "return el.state.section.axis;") == expected
    press("s")
    middle = run(owner, "return el.state.section.value;")
    press(".")
    assert run(owner, "return el.state.section.value;") == pytest.approx(middle + 1.5)
    press("S")
    assert run(owner, "return el.state.section.flip;")
    look = "const look = el.feature('look'); return ['edges', 'grid', 'perspective'].map((n) => look.on(n));"
    for key in "dgl":
        press(key)
    assert run(owner, look) == [False, False, False]
    press("W")
    assert run(owner, "return el.state.listFolded;")


def test_scn_11_a_mark_is_placed_by_key_at_the_middle_of_the_view(owner, make) -> None:  # noqa: ANN001
    make(scene_page(PARTS, full=True), files=FILES)
    wait_scene(owner)
    shadow(owner, "canvas").focus()
    for key in ("2", "y", "Enter"):
        owner.page.keyboard.press(key)
    marks = run(owner, "return el.state.marks;")
    assert [m["part"] for m in marks] == ["base"]
    # Seen from the top, the middle of the fitted 60 x 40 plate is its centre.
    assert marks[0]["point"] == pytest.approx([30, 20, 10], abs=0.5)
    owner.page.keyboard.press("Y")
    assert run(owner, "return (el.state.marks || []).length;") == 0


def test_scn_11_a_small_scene_takes_keys_only_with_the_focus(owner, make) -> None:  # noqa: ANN001
    make("<h1>Part</h1>" + scene_page(PARTS, height=300), files=FILES)
    wait_scene(owner)
    owner.frame.locator("h1").click()
    before = camera_side(owner)
    owner.page.keyboard.press("3")
    assert camera_side(owner) == before
    shadow(owner, "canvas").focus()
    owner.page.keyboard.press("3")
    assert camera_side(owner) == [0, -1, 0]
    owner.page.keyboard.press("Z")
    assert fills_the_page(owner)


def test_scn_11_a_focused_slider_keeps_the_arrow_keys(owner, make) -> None:  # noqa: ANN001
    make(scene_page(PARTS, full=True), files=FILES)
    wait_scene(owner)
    before = camera_side(owner)
    shadow(owner, "[aria-label='Opacity of post']").focus()
    owner.page.keyboard.press("ArrowLeft")
    assert info(owner)["post"]["opacity"] == pytest.approx(0.95)
    assert camera_side(owner) == before


# ---- moving and painting parts, for the features ------------------------------------


def test_scn_10_moved_parts_are_fitted_cut_and_picked_where_they_are(
    owner, make
) -> None:  # noqa: ANN001
    make(scene_page(PARTS, full=True), files=FILES)
    wait_scene(owner)
    boxes = run(
        owner,
        "const M = el.THREE.Matrix4; const post = el.parts[1];"
        " el.setOffset('explode', post, new M().makeTranslation(0, 0, 50));"
        " el.setOffset('motion', post, new M().makeTranslation(5, 0, 0)); el.partsMoved();"
        " const both = [post.box.min.toArray(), post.box.max.toArray()];"
        " el.setOffset('explode', post, null); el.partsMoved();"
        " return [both, post.box.min.toArray()];",
    )
    assert boxes == [[[15, 10, 60], [25, 20, 90]], [15, 10, 10]]


def test_scn_10_paint_covers_the_owners_colour_and_gives_it_back(owner, make) -> None:  # noqa: ANN001
    make(scene_page(PARTS, full=True), files=FILES)
    wait_scene(owner)
    colour = "'#' + el.parts[1].materials[0].color.getHexString()"
    painted = run(
        owner,
        f"const seen = []; const p = el.parts[1]; el.setPaint('t', p, {{colour: '#00ff00', opacity: 0.5}});"
        f" seen.push({colour}, p.materials[0].opacity); el.setPaint('t', p, null);"
        f" seen.push({colour}, p.materials[0].opacity); return seen;",
    )
    assert painted == ["#00ff00", 0.5, "#d9914a", 1]


def test_scn_11_no_key_of_the_3d_view_is_used_twice(owner, make) -> None:  # noqa: ANN001
    make("<h1>Page</h1>")
    twice = owner.page.evaluate(
        "() => keyMap.groups().flatMap(([, rows]) => rows).filter((r) => r.id && r.id.startsWith('scene.'))"
        ".map((r) => [r.id, [...keyMap.clashes(r.id, keyMap.current(r.id)).keys()], keyMap.current(r.id).length])"
        ".filter(([, clashes, keys]) => clashes.length || !keys)"
    )
    assert twice == []


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_scn_10_a_look_at_the_full_view_shows_the_model(owner, make, scheme) -> None:  # noqa: ANN001
    made = make("<title>Model</title>" + scene_page(PARTS, full=True), files=FILES)
    wait_scene(owner)
    owner.page.emulate_media(color_scheme=scheme)
    result = call(
        owner,
        "POST",
        f"/api/sessions/{made.sid}/look",
        json={"width": 1100, "height": 760, "scheme": scheme},
    )
    keep_picture(result, f"full-look-{scheme}.png")
    assert result["errors"] == [] and result["audit"]["findings"] == []
    _, _, rows = decode_png(Path(result["png"]).read_bytes())
    orange = sum(near(p, (217, 145, 74), 60) for row in rows for p in row)
    assert orange > 2000  # the post


# ---- names and groups of a split file (SCN-01, SCN-02) ------------------------------


def split_page(**config) -> str:  # noqa: ANN003
    part = {"src": "two.step", "split": True, **config.pop("part", {})}
    return scene_page([part], full=True, **config)


def test_scn_02_a_split_file_is_grouped_by_part_names(owner, make) -> None:  # noqa: ANN001
    files = {"two.step": two_solid_step()}
    make(split_page(), files=files)
    wait_scene(owner)
    first, second = info(owner)
    make(split_page(part={"groups": {"One": [first]}, "group": "Rest"}), files=files)
    wait_scene(owner)
    found = {name: part["group"] for name, part in info(owner).items()}
    assert found == {first: "One", second: "Rest"}


def test_scn_01_a_name_that_fits_no_part_of_a_split_file_is_reported(
    owner, make
) -> None:  # noqa: ANN001
    files = {"two.step": two_solid_step()}
    labels = [{"text": "nut", "at": [0, 0, 0], "part": "nut"}]
    made = make(split_page(labels=labels), files=files)
    wait_scene(owner)
    result = call(owner, "POST", f"/api/sessions/{made.sid}/look", json={"width": 900})
    messages = [e["message"] for e in result["errors"]]
    assert messages == ['canvas-scene: label "nut": no part or group is called "nut"']


def test_scn_10_the_picture_of_the_page_shows_the_controls_over_the_model(
    owner, make
) -> None:  # noqa: ANN001
    made = make("<title>Model</title>" + scene_page(PARTS, full=True), files=FILES)
    wait_scene(owner)
    size = {"width": 1100, "height": 760, "scheme": "light"}
    result = call(owner, "POST", f"/api/sessions/{made.sid}/look", json=size)
    keep_picture(result, "full-look-controls.png")
    _, _, rows = decode_png(Path(result["png"]).read_bytes())
    # The parts list is at the upper right: its pale box and the blue of its sliders.
    corner = [p for row in rows[14:120] for p in row[830:1080]]
    assert sum(near(p, (255, 255, 255), 2) for p in corner) > len(corner) / 2
    assert sum(near(p, (36, 86, 200), 40) for p in corner) > 200
