"""Calculated results in colour on a part of ``canvas-scene`` (SCN-20)."""

# ruff: noqa: E501  (long JavaScript snippets)

from __future__ import annotations

import json
import math
import os
from pathlib import Path

import pytest

from helpers import decode_png

from .scene_fixtures import box_stl
from .support import until
from .test_scene_block import near, run, scene_page, shadow, wait_scene

pytestmark = pytest.mark.browser

FILES = {
    "plate.stl": box_stl((0, 0, 0), (100, 50, 10)),
    "foot.stl": box_stl((0, 0, -10), (10, 10, 10)),
}
PARTS = [{"src": "plate.stl"}, {"src": "foot.stl", "colour": "#d9914a"}]
# The top face of the plate as two triangles; value = x + 2y below the diagonal, 1.5x + y above.
PLATE = {
    "units": "MPa",
    "vertices": [[0, 0, 10], [100, 0, 10], [100, 50, 10], [0, 50, 10]],
    "triangles": [[0, 1, 2], [0, 2, 3]],
    "values": [0, 100, 200, 50],
    "displacement": [[0, 0, 0], [0, 0, 0], [0, 0, 0.02], [0, 0, 0]],
    "note": "Point load of 1 kN at the far corner",
}


def files(**results: object) -> dict:
    """The part files and one JSON file per result."""
    texts = {
        f"{name}.json": data if isinstance(data, str) else json.dumps(data)
        for name, data in results.items()
    }
    return {**FILES, **{name: text.encode() for name, text in texts.items()}}


def page(results: list[dict], **config: object) -> str:
    """A full scene with the plate, the foot and ``results``."""
    return scene_page(PARTS, full=True, units="mm", results=results, **config)


def stress(**extra: object) -> list[dict]:
    return [{"name": "Stress", "src": "stress.json", "part": "plate", **extra}]


def card(owner) -> str:  # noqa: ANN001
    return shadow(owner, ".result-card").inner_text()


def screen(owner, x: float, y: float, z: float = 10) -> list[float]:  # noqa: ANN001
    """The pixel of the frame at which a model point is drawn."""
    return run(
        owner,
        "const p = new el.THREE.Vector3(...arg).project(el.camera), r = el.canvas.getBoundingClientRect();"
        " return [r.x + (p.x + 1) / 2 * r.width, r.y + (1 - p.y) / 2 * r.height];",
        [x, y, z],
    )


def frame_point(owner, point: list[float]) -> list[float]:  # noqa: ANN001
    box = owner.page.locator("iframe#frame").bounding_box()
    return [box["x"] + point[0], box["y"] + point[1]]


def hover(owner, x: float, y: float) -> None:  # noqa: ANN001
    owner.page.mouse.move(*frame_point(owner, screen(owner, x, y)))


def tip(owner, text: str) -> None:  # noqa: ANN001
    shadow(owner, ".result-tip").filter(has_text=text).wait_for(timeout=5000)


def pixel(owner, x: float, y: float) -> tuple:  # noqa: ANN001
    at = screen(owner, x, y)
    _, _, rows = decode_png(owner.frame.locator("canvas-scene canvas").screenshot())
    return rows[round(at[1])][round(at[0])]


def top_view(owner) -> None:  # noqa: ANN001
    run(owner, "el.setView('top');")


def test_scn_20_colours_scale_largest_and_note(owner, make) -> None:  # noqa: ANN001
    make(page(stress(limit=250)), files=files(stress=PLATE))
    wait_scene(owner)
    top_view(owner)
    text = card(owner)
    assert "Stress (MPa)" in text and "largest 200 MPa, limit 250 MPa" in text
    assert "Point load of 1 kN" in text
    assert not any(word in text.lower() for word in ("safe", "pass"))
    ticks = shadow(owner, ".result-tick").all_inner_texts()
    assert ticks == ["0", "50", "100", "150", "200"]
    # Value 100 of 0..200 is the middle of viridis, 115 lies between two table colours.
    assert near(pixel(owner, 75, 12.5), (33, 145, 140), 4)
    assert near(pixel(owner, 50, 40), (37, 162, 133), 4)
    assert not near(pixel(owner, 50, 40), (33, 145, 140), 4)  # the check can fail
    # The plate gives way to the result; the other part is grey and see-through.
    parts = run(
        owner,
        "return el.parts.map((p) => [p.object.visible, p.materials[0].opacity]);",
    )
    assert parts[0][0] is False and parts[1] == [True, 0.2]
    assert shadow(owner, ".result-max").inner_text() == "200 MPa"
    at = shadow(owner, ".result-max .dot").bounding_box()
    want = frame_point(owner, screen(owner, 100, 50))
    assert [at["x"] + at["width"] / 2, at["y"] + at["height"] / 2] == pytest.approx(
        want, abs=1.5
    )


def test_scn_20_the_value_at_the_pointer_is_interpolated(owner, make) -> None:  # noqa: ANN001
    make(page(stress()), files=files(stress=PLATE))
    wait_scene(owner)
    top_view(owner)
    hover(owner, 75, 12.5)  # 75 + 2 * 12.5
    tip(owner, "100 MPa")
    hover(owner, 50, 40)  # 1.5 * 50 + 40
    tip(owner, "115 MPa")
    hover(owner, 60, 10)
    tip(owner, "80 MPa")
    shadow(owner, ".scene-side").hover()
    assert shadow(owner, ".result-tip").is_hidden()


@pytest.mark.parametrize("perspective", [True, False])
def test_scn_20_the_markers_stay_on_their_points_while_the_model_turns(
    owner, make, perspective: bool
) -> None:  # noqa: ANN001
    make(page(stress()), files=files(stress=PLATE))
    wait_scene(owner)
    run(owner, "el.feature('look').set({perspective: arg});", perspective)
    assert run(owner, "return el.camera.isPerspectiveCamera === true;") is perspective
    hover(owner, 75, 12.5)
    tip(owner, "100 MPa")
    # After each drawing: how far the marker and the value are from where the camera of
    # that picture shows their points, and where the marker is.
    run(
        owner,
        """
        const results = el.feature("results"), draw = el.draw.bind(el);
        el.offsets = [];
        const at = (element, point) => {
          const camera = el.camera.clone();
          camera.updateMatrixWorld(true);
          const p = new el.THREE.Vector3(...point).project(camera), r = el.canvas.getBoundingClientRect();
          const box = element.getBoundingClientRect(), shift = element === results.tip ? [12, 8] : [0, 0];
          return [box.x - shift[0] - r.x - (p.x + 1) / 2 * r.width, box.y - shift[1] - r.y - (1 - p.y) / 2 * r.height];
        };
        const value = results.probe.point.toArray();
        el.draw = () => {
          draw();
          const {x, y} = results.marker.getBoundingClientRect();
          el.offsets.push({max: at(results.marker, [100, 50, 10]), tip: at(results.tip, value), x, y});
        };
        """,
    )
    x, y = frame_point(owner, screen(owner, 75, 12.5))
    owner.page.mouse.down()
    for step in range(1, 13):
        owner.page.mouse.move(x + 9 * step, y + 3 * step)
    owner.page.mouse.up()
    owner.page.mouse.wheel(0, -200)
    seen = run(owner, "return el.offsets;")
    assert len(seen) >= 12
    moved = math.hypot(*(seen[-1][axis] - seen[0][axis] for axis in "xy"))
    assert moved > 30  # the model did turn
    for name in ("max", "tip"):
        worst = max(max(map(abs, one[name])) for one in seen)
        assert worst < 0.1, (name, worst)


def test_scn_20_enter_reads_the_value_at_the_centre_cross(owner, make) -> None:  # noqa: ANN001
    make(page(stress()), files=files(stress=PLATE))
    wait_scene(owner)
    shadow(owner, "canvas").focus()
    owner.page.keyboard.press("2")  # top: the cross is over the middle of the plate
    owner.page.keyboard.press("Enter")
    x, y = run(
        owner,
        "const r = el.canvas.getBoundingClientRect(), ray = new el.THREE.Raycaster();"
        " ray.setFromCamera(new el.THREE.Vector2(2 * el.freeMiddle[0] / r.width, -2 * el.freeMiddle[1] / r.height), el.camera);"
        " const t = (10 - ray.ray.origin.z) / ray.ray.direction.z;"
        " return ray.ray.at(t, new el.THREE.Vector3()).toArray().slice(0, 2);",
    )
    expected = x + 2 * y if y <= x / 2 else 1.5 * x + y
    assert x == pytest.approx(50, abs=1) and y == pytest.approx(25, abs=1)
    shown = shadow(owner, ".result-tip").inner_text()
    assert float(shown.split()[0]) == pytest.approx(expected, abs=0.1)


def test_scn_20_values_outside_the_range_and_without_a_value(owner, make) -> None:  # noqa: ANN001
    data = {**PLATE, "values": [-20, None, 200, 50]}
    make(page(stress(min=0, max=150)), files=files(stress=data))
    wait_scene(owner)
    top_view(owner)
    text = card(owner)
    assert "▲ up to 200" in text and "▼ down to -20" in text
    assert "1 point has no value (grey)" in text
    assert "smallest -20 MPa" in text
    assert near(pixel(owner, 75, 12.5), (154, 160, 166), 4)  # the triangle with null
    hover(owner, 75, 12.5)
    tip(owner, "no value")
    # 1.5x + y does not hold here: the corners are -20, 200, 50.
    assert not near(pixel(owner, 50, 40), (154, 160, 166), 4)


def test_scn_20_no_arrows_inside_the_range_and_a_close_limit_stays_apart(
    owner, make
) -> None:  # noqa: ANN001
    data = {**PLATE, "values": [0, 100, 127.649, 50]}
    make(page(stress(limit=128)), files=files(stress=data))
    wait_scene(owner)
    text = card(owner)
    assert "▲" not in text and "▼" not in text
    assert "largest 127.6 MPa, limit 128 MPa" in text


def test_scn_20_exaggerated_displacement(owner, make) -> None:  # noqa: ANN001
    make(page(stress()), files=files(stress=PLATE))
    wait_scene(owner)
    corner = (
        "const r = el.feature('results'); const p = r.shown.mesh.geometry.attributes.position;"
        " let top = -1e9; for (let i = 0; i < p.count; i++) top = Math.max(top, p.getZ(i));"
        " return [+top.toFixed(4), r.shown.outline.visible];"
    )
    assert run(owner, corner) == [10, False]
    assert "deformation" not in card(owner)
    button = shadow(owner, "button:text-is('Exaggerate')")
    button.click()
    # 5 % of the diagonal 112.7 mm (100 x 50 x 20) over 0.02 mm is 282: x200.
    assert "deformation x200" in card(owner)
    assert run(owner, corner) == [14, True]
    assert button.get_attribute("aria-pressed") == "true"
    shadow(owner, "canvas").focus()
    owner.page.keyboard.press("G")
    assert run(owner, corner) == [10, False]
    assert "deformation" not in card(owner)


def test_scn_20_choosing_by_control_and_key_and_fields(owner, make) -> None:  # noqa: ANN001
    both = {
        **{k: PLATE[k] for k in ("vertices", "triangles")},
        "fields": {
            "Stress": {"units": "MPa", "values": PLATE["values"]},
            "Heat": {"units": "K", "values": [300, 310, 320, 330]},
        },
    }
    results = [
        {"name": "Load", "src": "both.json", "part": "plate", "field": "Stress"},
        {"name": "Warm", "src": "both.json", "part": "plate", "field": "Heat"},
    ]
    make(page(results), files=files(both=both))
    wait_scene(owner)
    assert "Load (MPa)" in card(owner)
    shadow(owner, "[aria-label='Result']").select_option("Warm")
    until(owner.page, lambda: "Warm (K)" in card(owner))
    assert "largest 330 K" in card(owner)
    assert shadow(owner, "button:text-is('Exaggerate')").is_hidden()
    shadow(owner, "canvas").focus()
    owner.page.keyboard.press("E")  # past the last one: none
    assert shadow(owner, ".result-card").is_hidden()
    assert run(owner, "return el.parts[0].object.visible;")
    assert run(owner, "return el.parts[1].materials[0].opacity;") == 1
    owner.page.keyboard.press("E")
    until(owner.page, lambda: "Load (MPa)" in card(owner))


def test_scn_20_another_result_does_not_move_the_picture(owner, make) -> None:  # noqa: ANN001
    second = {"name": "Second", "src": "second.json", "part": "plate"}
    make(page([*stress(), second]), files=files(stress=PLATE, second=PLATE))
    wait_scene(owner)
    run(
        owner,
        "const draw = el.draw.bind(el); el.middles = [el.shaped];"
        " el.draw = () => { draw(); el.middles.push(el.shaped); };",
    )
    shadow(owner, "select[aria-label='Result']").select_option("Second")
    shadow(owner, ".result-title").filter(has_text="Second").wait_for(timeout=5000)
    middles = run(owner, "return el.middles;")
    assert len(middles) > 1 and len(set(middles)) == 1, middles


def test_scn_20_the_choice_survives_a_page_rewrite(owner, make) -> None:  # noqa: ANN001
    results = [
        {"name": "First", "src": "stress.json", "part": "plate"},
        {"name": "Second", "src": "stress.json", "part": "plate"},
    ]
    made = make(page(results), files=files(stress=PLATE))
    wait_scene(owner)
    shadow(owner, "[aria-label='Result']").select_option("Second")
    shadow(owner, "button:text-is('Exaggerate')").click()
    made.rewrite(page(results, height=500))
    owner.frame.wait_for_function(
        "() => document.querySelector('canvas-scene').config.height === 500"
    )
    until(owner.page, lambda: "Second (MPa)" in card(owner))
    assert "deformation x200" in card(owner)


def test_scn_20_a_rewritten_result_file_is_read_again(owner, make) -> None:  # noqa: ANN001
    made = make(page(stress()), files=files(stress=PLATE))
    wait_scene(owner)
    (made.folder / "stress.json").write_text(
        json.dumps({**PLATE, "values": [0, 100, 400, 50]})
    )
    until(owner.page, lambda: "largest 400 MPa" in card(owner))


@pytest.mark.parametrize(
    ("data", "problem"),
    [
        ({**PLATE, "values": [1, 2, 3]}, "3 values for 4 vertices"),
        ({**PLATE, "triangles": [[0, 1, 4]]}, "triangle 1"),
        ({**PLATE, "values": [1, 2, "NaN", 4]}, "value 3"),
        ({**PLATE, "displacement": [[0, 0, 0]]}, "displacement"),
        ('{"units": "MPa", "values": [NaN]}', "not valid JSON"),
    ],
)
def test_scn_20_a_bad_file_is_its_own_problem(owner, make, data, problem) -> None:  # noqa: ANN001
    results = [
        {"name": "Bad", "src": "bad.json", "part": "plate"},
        {"name": "Good", "src": "stress.json", "part": "plate"},
    ]
    make(page(results), files=files(bad=data, stress=PLATE))
    wait_scene(owner)
    assert problem in card(owner)
    assert run(owner, "return el.parts.map((p) => p.object.visible);") == [True, True]
    assert shadow(owner, ".result-max").is_hidden()
    shadow(owner, "[aria-label='Result']").select_option("Good")
    until(owner.page, lambda: "largest 200 MPa" in card(owner))


@pytest.mark.parametrize(
    ("entry", "problem"),
    [
        ({"src": "stress.json"}, '"name" is required'),
        ({"name": "A", "src": "stress.csv"}, ".json"),
        ({"name": "A", "src": "stress.json", "min": 5, "max": 5}, "below"),
    ],
)
def test_scn_20_a_bad_config_is_named(owner, make, entry, problem) -> None:  # noqa: ANN001
    make(page([entry]), files=files(stress=PLATE))
    box = owner.frame.locator("canvas-scene .block-error")
    box.wait_for()
    assert problem in box.inner_text()


def test_scn_20_a_hundred_thousand_triangles_stay_usable(owner, make) -> None:  # noqa: ANN001
    n = 224  # 2 * 224 * 224 = 100 352 triangles
    grid = [[100 * i / n, 50 * j / n, 10] for j in range(n + 1) for i in range(n + 1)]
    triangles = []
    for j in range(n):
        for i in range(n):
            a = j * (n + 1) + i
            triangles += [[a, a + 1, a + n + 2], [a, a + n + 2, a + n + 1]]
    data = {
        "units": "MPa",
        "vertices": grid,
        "triangles": triangles,
        "values": [x for x, _, _ in grid],
    }
    make(page(stress()), files=files(stress=data))
    wait_scene(owner)
    top_view(owner)
    hover(owner, 60, 20)
    tip(owner, "60 MPa")
    took = run(
        owner,
        "const r = el.canvas.getBoundingClientRect(), t = performance.now();"
        " for (let i = 0; i < 5; i++) el.feature('results').probeAt(r.x + r.width / 2, r.y + r.height / 2);"
        " return (performance.now() - t) / 5;",
    )
    print(f"one reading on {len(triangles)} triangles: {took:.0f} ms")


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_scn_20_picture_of_a_result(owner, make, scheme) -> None:  # noqa: ANN001
    owner.page.set_viewport_size({"width": 1129, "height": 792})
    n = 40
    grid = [[100 * i / n, 50 * j / n, 10] for j in range(n + 1) for i in range(n + 1)]
    triangles = []
    for j in range(n):
        for i in range(n):
            a = j * (n + 1) + i
            triangles += [[a, a + 1, a + n + 2], [a, a + n + 2, a + n + 1]]
    data = {
        "units": "MPa",
        "vertices": grid,
        "triangles": triangles,
        "values": [187 * (x / 100) ** 2 for x, _, _ in grid],
        "displacement": [[0, 0, -0.4 * (x / 100) ** 2] for x, _, _ in grid],
        "note": "Cantilever, 40 N at the free end; top face only",
    }
    owner.page.emulate_media(color_scheme=scheme)
    make(page(stress(limit=200, min=0, max=150)), files=files(stress=data))
    wait_scene(owner)
    shadow(owner, "button:text-is('Exaggerate')").click()
    hover(owner, 60, 20)
    tip(owner, "MPa")
    if folder := os.environ.get("SCENE_PNG_DIR"):
        owner.page.screenshot(path=str(Path(folder) / f"results-{scheme}.png"))


def test_scn_20_scale_bars_tabs_and_model_stay_clear_of_each_other(owner, make) -> None:  # noqa: ANN001
    owner.page.set_viewport_size({"width": 1129, "height": 792})
    joints = [
        {
            "name": "tilt",
            "type": "rotate",
            "parts": ["foot"],
            "axis": [0, 1, 0],
            "min": 0,
            "max": 9,
        }
    ]
    views = [{"name": "Whole model"}, {"name": "Without result", "result": "none"}]
    make(page(stress(), joints=joints, views=views), files=files(stress=PLATE))
    wait_scene(owner)
    boxes = run(
        owner,
        "const r = (s) => { const b = el.shadowRoot.querySelector(s).getBoundingClientRect();"
        " return [b.left, b.top, b.right, b.bottom]; };"
        " const c = el.canvas.getBoundingClientRect(), b = el.visibleBox(), xs = [];"
        " for (const x of [b.min.x, b.max.x]) for (const y of [b.min.y, b.max.y])"
        "  for (const z of [b.min.z, b.max.z])"
        "   xs.push(c.left + (new el.THREE.Vector3(x, y, z).project(el.camera).x + 1) / 2 * c.width);"
        " return {scale: r('.result-card'), bar: r('.bar-view'), tabs: r('.view-tabs'),"
        "  list: r('.scene-side'), model: [Math.min(...xs), Math.max(...xs)]};",
    )
    assert boxes["scale"][1] >= max(boxes["bar"][3], boxes["tabs"][3])
    assert boxes["scale"][2] <= boxes["model"][0]
    assert boxes["model"][1] <= boxes["list"][0]


def test_scn_12_a_prepared_view_picks_the_result(owner, make) -> None:  # noqa: ANN001
    views = [
        {"name": "Bare", "result": "none"},
        {"name": "Bent", "result": "Stress", "exaggerate": True},
    ]
    make(page(stress(), views=views), files=files(stress=PLATE))
    wait_scene(owner)
    assert not shadow(owner, ".result-card").is_visible()
    shadow(owner, ".view-tabs button:text-is('Bent')").click()
    assert "deformation x" in card(owner)
    shadow(owner, ".view-tabs button:text-is('Bare')").click()
    assert not shadow(owner, ".result-card").is_visible()


def test_scn_20_the_value_at_the_pointer_stays_when_the_file_is_rewritten(
    owner,
    make,  # noqa: ANN001
) -> None:
    make(page(stress()), files=files(stress=PLATE))
    wait_scene(owner)
    top_view(owner)
    hover(owner, 60, 10)
    tip(owner, "80 MPa")
    doubled = {**PLATE, "values": [2 * v for v in PLATE["values"]]}
    make(page(stress()), files=files(stress=doubled))
    tip(owner, "160 MPa")  # without moving the pointer
