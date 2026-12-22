"""Measuring in the 3D view: distance, faces, angle, diameter, snapping (SCN-16)."""

# ruff: noqa: E501  (long JavaScript snippets)

from __future__ import annotations

import math
import os
from pathlib import Path

import pytest

from .scene_fixtures import _facet, _stl, box_stl, torus_stl
from .test_scene_block import run, scene_page, shadow, wait_scene
from .test_scene_select import at

pytestmark = pytest.mark.browser


def cylinder_stl(centre, radius: float, height: float, sides: int) -> bytes:  # noqa: ANN001
    """A closed cylinder along z whose rim vertices lie on the true circle."""
    cx, cy, z0 = centre

    def point(i: int, z: float) -> tuple:
        a = 2 * math.pi * (i % sides) / sides
        return (cx + radius * math.cos(a), cy + radius * math.sin(a), z)

    triangles = []
    z1 = z0 + height
    for i in range(sides):
        a, b, c, d = point(i, z0), point(i + 1, z0), point(i + 1, z1), point(i, z1)
        triangles += [_facet(a, b, c), _facet(a, c, d)]
        triangles += [_facet((cx, cy, z1), d, c), _facet((cx, cy, z0), b, a)]
    return _stl(triangles)


def prism_stl(outline: list[tuple], height: float) -> bytes:
    """A closed prism along z over a convex counter-clockwise outline."""
    triangles = []
    for i, (x, y) in enumerate(outline):
        u, v = outline[(i + 1) % len(outline)]
        a, b, c, d = (x, y, 0), (u, v, 0), (u, v, height), (x, y, height)
        triangles += [_facet(a, b, c), _facet(a, c, d)]
    for i in range(1, len(outline) - 1):
        p, q, r = outline[0], outline[i], outline[i + 1]
        triangles.append(_facet((*p, height), (*q, height), (*r, height)))
        triangles.append(_facet((*p, 0), (*r, 0), (*q, 0)))
    return _stl(triangles)


FILES = {
    "low.stl": box_stl((0, 0, 0), (20, 20, 10)),
    "high.stl": box_stl((30, 0, 0), (20, 20, 25)),
}
PARTS = [{"src": "low.stl"}, {"src": "high.stl"}]


def start(owner, make, files=FILES, parts=PARTS, view="top", **config):  # noqa: ANN001, ANN201, ANN003
    """A full scene with the measure tool on, seen from ``view``."""
    config.setdefault("units", "mm")
    made = make(scene_page(parts, full=True, **config), files=files)
    wait_scene(owner)
    button = shadow(owner, "[data-scene-tool=measure]")
    button.click()
    assert button.get_attribute("aria-pressed") == "true"
    run(owner, "el.setView(arg);", view)
    return made


def click_at(owner, point, dx: float = 0, dy: float = 0) -> None:  # noqa: ANN001
    p = at(owner, point)
    shadow(owner, "canvas").click(position={"x": p["x"] + dx, "y": p["y"] + dy})


def snap_at(owner, point, dx: float = 0, dy: float = 0) -> str | None:  # noqa: ANN001
    """What hovering at the model point says a click would take."""
    p = at(owner, point)
    shadow(owner, "canvas").hover(position={"x": p["x"] + dx, "y": p["y"] + dy})
    mark = shadow(owner, ".measure-snap")
    return mark.get_attribute("data-snap") if mark.count() else None


def labels(owner) -> list[str]:  # noqa: ANN001
    return shadow(owner, ".measure-label").all_inner_texts()


def picture(owner, name: str) -> None:  # noqa: ANN001
    if folder := os.environ.get("SCENE_PNG_DIR"):
        owner.page.set_viewport_size({"width": 1129, "height": 792})
        for scheme in ("light", "dark"):
            owner.page.emulate_media(color_scheme=scheme)
            owner.page.wait_for_timeout(300)
            owner.page.screenshot(path=str(Path(folder) / f"{name}-{scheme}.png"))


def test_scn_16_corners_give_the_distance_and_its_parts(owner, make) -> None:  # noqa: ANN001
    made = start(owner, make)
    clear = shadow(owner, "[data-scene-tool='measure.clear']")
    assert clear.is_hidden()
    assert snap_at(owner, [0, 0, 10], 6, -5) == "corner"
    assert snap_at(owner, [10, 0, 10], 0, -5) == "edge"
    assert snap_at(owner, [10, 10, 10]) == "surface"
    assert snap_at(owner, [0, 0, 10], -30, 30) is None
    click_at(owner, [0, 0, 10], 4, -4)
    click_at(owner, [50, 20, 25], -4, 4)
    # (50, 20, 15) apart: sqrt(2500 + 400 + 225)
    assert labels(owner) == ["55.90 mm\ndx 50.00  dy 20.00  dz 15.00 mm"]
    [action] = made.wait_action("input", 1)
    assert action["value"] == {
        "kind": "distance", "value": 55.9017, "units": "mm",
        "parts": ["low", "high"], "points": [[0, 0, 10], [50, 20, 25]],
    }  # fmt: skip
    assert clear.is_visible()
    clear.click()
    assert labels(owner) == [] and clear.is_hidden()


def test_scn_16_two_parallel_faces_give_their_gap(owner, make) -> None:  # noqa: ANN001
    made = start(owner, make)
    click_at(owner, [6, 13, 10])
    click_at(owner, [43, 8, 25])
    [text] = labels(owner)
    assert text.startswith("faces 15.00 mm\ndx 0.00  dy 0.00  dz 15.00 mm")
    [action] = made.wait_action("input", 1)
    assert action["value"]["kind"] == "faces" and action["value"]["value"] == 15


def test_scn_16_two_tilted_faces_give_distance_and_angle(owner, make) -> None:  # noqa: ANN001
    # A wedge whose slope stands at 30 degrees to the floor of the flat box beside it.
    slope = 20 * math.tan(math.radians(30))
    wedge = prism_stl(
        [(0, 0), (20, 0), (0, slope)], 20
    )  # seen from above: a slanted side
    files = {"wedge.stl": wedge, "flat.stl": box_stl((30, 0, 0), (10, 10, 20))}
    start(
        owner,
        make,
        files=files,
        parts=[{"src": "wedge.stl"}, {"src": "flat.stl"}],
        view="iso",
    )
    run(
        owner,
        "el.camera.position.set(60, 90, 80).add(el.controls.target); el.controls.update(); el.fitVisible();",
    )
    click_at(owner, [8, slope * 0.6, 8])  # the slanted face, normal at 60 degrees to x
    click_at(owner, [40, 4, 8])  # the box's face with normal along x
    [text] = labels(owner)
    assert "angle 60.00°" in text and "faces" not in text


def test_scn_16_a_circular_edge_gives_centre_and_diameter(owner, make) -> None:  # noqa: ANN001
    files = {"pin.stl": cylinder_stl((10, 10, 0), 6, 20, 48)}
    made = start(owner, make, files=files, parts=[{"src": "pin.stl"}])
    on_rim = [10 + 6 * math.cos(1.0), 10 + 6 * math.sin(1.0), 20]
    assert snap_at(owner, [10, 10, 20]) == "centre"
    assert snap_at(owner, on_rim) == "edge"
    click_at(owner, on_rim)
    assert "diameter" in shadow(owner, ".measure-hint").first.inner_text()
    click_at(owner, [4, 10, 20])
    assert labels(owner) == ["Ø 12.00 mm"]
    [action] = made.wait_action("input", 1)
    value = action["value"]
    assert value["kind"] == "diameter" and value["value"] == pytest.approx(12, rel=1e-3)
    assert value["parts"] == ["pin"] and value["points"] == [
        pytest.approx([10, 10, 20], abs=1e-3)
    ]
    # Centre to a point of the face: not a diameter.
    shadow(owner, "[data-scene-tool='measure.clear']").click()
    click_at(owner, [10, 10, 20])
    click_at(owner, on_rim)
    assert labels(owner)[0].startswith("6.00 mm")
    picture(owner, "measure-hole")


@pytest.mark.parametrize(("sides", "diameter"), [(8, True), (7, False)])
def test_scn_16_eight_sides_make_a_circle_and_seven_do_not(
    owner, make, sides, diameter
) -> None:  # noqa: ANN001
    files = {"pin.stl": cylinder_stl((0, 0, 0), 10, 5, sides)}
    start(owner, make, files=files, parts=[{"src": "pin.stl"}])
    assert (snap_at(owner, [0, 0, 5]) == "centre") is diameter


def test_scn_16_a_chamfered_square_is_not_a_circle(owner, make) -> None:  # noqa: ANN001
    # All eight corners lie on one circle, but the long sides are no part of it.
    outline = [
        (10, -8),
        (10, 8),
        (8, 10),
        (-8, 10),
        (-10, 8),
        (-10, -8),
        (-8, -10),
        (8, -10),
    ]
    start(
        owner,
        make,
        files={"plate.stl": prism_stl(outline, 3)},
        parts=[{"src": "plate.stl"}],
    )
    assert snap_at(owner, [0, 0, 3]) == "surface"
    assert snap_at(owner, [10, 0, 3]) == "edge"


def test_scn_16_facets_of_a_curved_surface_are_not_flat_faces(owner, make) -> None:  # noqa: ANN001
    files = {"pin.stl": cylinder_stl((0, 0, 0), 6, 20, 48)}
    start(owner, make, files=files, parts=[{"src": "pin.stl"}], view="front")
    click_at(owner, [-3, -5.19, 7])
    click_at(owner, [3, -5.19, 13])
    [text] = labels(owner)
    assert "faces" not in text and "angle" not in text


def test_scn_16_keys_measure_at_the_cross_and_esc_drops_a_half_made_one(
    owner, make
) -> None:  # noqa: ANN001
    files = {"pin.stl": cylinder_stl((0, 0, 0), 6, 20, 48)}
    make(scene_page([{"src": "pin.stl"}], full=True, units="mm"), files=files)
    wait_scene(owner)
    press = owner.page.keyboard.press
    shadow(owner, "canvas").focus()
    press("h")
    press("2")
    press("Enter")  # the middle of the view: the centre of the top rim
    press("Escape")
    assert shadow(owner, ".measure-end").count() == 0
    press("Enter")
    for _ in range(3):
        press("Shift+ArrowRight")  # move the model, then take another point
    press("Enter")
    assert len(labels(owner)) == 1 and "Ø" not in labels(owner)[0]
    press("D")
    assert labels(owner) == []
    press("h")
    assert run(owner, "return el.state.tool;") is None


def test_scn_16_enter_after_a_click_on_a_rim_gives_the_diameter(owner, make) -> None:  # noqa: ANN001
    files = {"pin.stl": cylinder_stl((0, 0, 0), 6, 20, 48)}
    start(owner, make, files=files, parts=[{"src": "pin.stl"}])
    click_at(owner, [6, 0, 20])
    owner.page.keyboard.press("Enter")
    assert labels(owner) == ["Ø 12.00 mm"]


def test_scn_16_measurements_follow_moved_parts_and_vanish_with_hidden_ones(
    owner, make
) -> None:  # noqa: ANN001
    start(owner, make)
    click_at(owner, [0, 0, 10])
    click_at(owner, [30, 0, 25])
    assert labels(owner)[0].startswith("33.54 mm")  # sqrt(900 + 225)
    run(
        owner,
        "el.setOffset('explode', el.parts[1], new el.THREE.Matrix4().makeTranslation(10, 0, 0)); el.partsMoved();",
    )
    assert labels(owner)[0].startswith("42.72 mm")  # sqrt(1600 + 225)
    box = shadow(owner, "[aria-label='Show high']")
    box.uncheck()
    assert labels(owner) == []
    box.check()
    assert len(labels(owner)) == 1


def test_scn_16_hidden_and_cut_away_points_are_not_offered(owner, make) -> None:  # noqa: ANN001
    parts = [{"src": "low.stl"}]
    start(owner, make, parts=parts)
    # From above, the bottom corners lie under the top ones: the top one is taken.
    click_at(owner, [0, 0, 10])
    assert run(owner, "return el.feature('measure').pending.p;") == [0, 0, 10]
    owner.page.keyboard.press("Escape")
    run(
        owner,
        "el.setSectionAxis('x'); el.state.section.value = 8; el.syncSection(); el.draw();",
    )
    kept = run(
        owner, "return el.plane.distanceToPoint(new el.THREE.Vector3(0, 0, 10)) >= 0;"
    )
    gone, there = ([20, 0, 10], [0, 0, 10]) if kept else ([0, 0, 10], [20, 0, 10])
    assert snap_at(owner, there) == "corner"
    assert snap_at(owner, gone) is None


def test_scn_16_the_cut_face_is_measured_on_the_plane(owner, make) -> None:  # noqa: ANN001
    start(owner, make, parts=[{"src": "low.stl"}])
    run(
        owner,
        "el.setSectionAxis('z'); el.state.section.value = 4; el.syncSection(); el.draw();",
    )
    assert snap_at(owner, [7, 12, 4]) == "surface"
    click_at(owner, [7, 12, 4])
    assert run(
        owner, "const p = el.feature('measure').pending; return [p.p[2], p.n];"
    ) == [4, [0, 0, -1]]


def test_scn_16_measurements_survive_a_page_rewrite_and_not_a_changed_part(
    owner, make
) -> None:  # noqa: ANN001
    made = start(owner, make)
    click_at(owner, [0, 0, 10])
    click_at(owner, [30, 0, 25])
    made.rewrite(scene_page(PARTS, full=True, units="cm"))
    owner.frame.wait_for_function(
        "() => document.querySelector('canvas-scene').shadowRoot"
        "?.querySelector('.measure-label')?.textContent.includes('33.54 cm')"
    )
    (made.folder / "high.stl").write_bytes(box_stl((30, 0, 0), (20, 20, 40)))
    owner.frame.wait_for_function(
        "() => !document.querySelector('canvas-scene').shadowRoot.querySelector('.measure-label')",
        timeout=15000,
    )


@pytest.mark.timing
def test_scn_16_hovering_200_000_triangles_stays_fast(owner, make) -> None:  # noqa: ANN001
    boxes = [
        box_stl((x * 2, y * 2, 0), (1, 1, 1))[84:]
        for x in range(129)
        for y in range(130)
    ]
    many = b" " * 80 + (len(boxes) * 12).to_bytes(4, "little") + b"".join(boxes)
    smooth = torus_stl(around=500, tube=200)  # 200 000 triangles, no feature edges
    for name, data in (("smooth", smooth), ("edged", many)):
        make(
            scene_page([{"src": f"{name}.stl"}], canvas_id=name, full=True),
            files={f"{name}.stl": data},
        )
        wait_scene(owner, canvas_id=name)
        first, hover = owner.frame.evaluate(
            "() => { const el = document.querySelector('canvas-scene'); el.setView('top');"
            " const m = el.feature('measure'); el.useTool('measure');"
            " const r = el.canvas.getBoundingClientRect();"
            " const one = (i) => { const t = performance.now();"
            "   m.snap({clientX: r.width * (0.3 + i * 0.02), clientY: r.height * 0.5});"
            "   return performance.now() - t; };"
            " const first = one(0); const all = [...Array(21).keys()].map(one).sort((a, b) => a - b);"
            " return [first, all[10]]; }"
        )
        print(f"{name}: first hover {first:.0f} ms, then {hover:.0f} ms (median)")
        assert hover < 250


def tube_stl(outer: float, inner: float, height: float, sides: int) -> bytes:
    """A ring along z: a round plate with a hole through its middle."""

    def point(radius: float, i: int, z: float) -> tuple:
        a = 2 * math.pi * (i % sides) / sides
        return (radius * math.cos(a), radius * math.sin(a), z)

    triangles = []
    for i in range(sides):
        for r, turn in ((outer, False), (inner, True)):
            a, b = point(r, i, 0), point(r, i + 1, 0)
            c, d = point(r, i + 1, height), point(r, i, height)
            if turn:
                a, b, c, d = b, a, d, c
            triangles += [_facet(a, b, c), _facet(a, c, d)]
        for z, turn in ((height, False), (0, True)):
            a, b = point(inner, i, z), point(outer, i, z)
            c, d = point(outer, i + 1, z), point(inner, i + 1, z)
            if turn:
                b, d = d, b
            triangles += [_facet(a, b, c), _facet(a, c, d)]
    return _stl(triangles)


def test_scn_16_the_rim_of_a_hole_gives_the_hole_diameter(owner, make) -> None:  # noqa: ANN001
    files = {"ring.stl": tube_stl(10, 4, 5, 40)}
    start(owner, make, files=files, parts=[{"src": "ring.stl"}])
    assert snap_at(owner, [0, 0, 5]) == "centre"
    click_at(owner, [0, 4, 5])
    owner.page.keyboard.press("Enter")
    assert labels(owner) == ["Ø 8.00 mm"]


def test_scn_16_a_flat_face_beside_a_rounding_is_still_flat(owner, make) -> None:  # noqa: ANN001
    # A 20 mm block with one upright edge rounded with radius 5.
    arc = [
        (15 + 5 * math.cos(i * math.pi / 24), 15 + 5 * math.sin(i * math.pi / 24))
        for i in range(13)
    ]
    block = prism_stl([(0, 0), (20, 0), *arc, (0, 20)], 20)
    start(owner, make, files={"block.stl": block}, parts=[{"src": "block.stl"}])
    for side, point in ((1, [20, 6, 8]), (-1, [0, 8, 12])):
        run(
            owner,
            "el.camera.position.set(arg * 100, -30, 30).add(el.controls.target);"
            " el.controls.update(); el.draw();",
            side,
        )
        click_at(owner, point)
    assert labels(owner)[0].startswith("faces 20.00 mm")
