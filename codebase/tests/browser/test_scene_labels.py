"""Labels with lead lines on the model of the 3D view (SCN-13)."""

# ruff: noqa: E501  (long JavaScript snippets)

from __future__ import annotations

import os
from pathlib import Path

import pytest

from helpers import decode_png

from .support import call
from .test_scene_block import info, near, run, scene_page, shadow, wait_scene
from .test_scene_full import FILES, PARTS

pytestmark = pytest.mark.browser

LABELS = [
    {"text": "front face", "at": [30, 0, 5]},
    {"text": "back face", "at": [30, 40, 5]},
    {"text": "post top", "at": [15, 15, 40], "part": "post"},
]

# Each shown label: its box, its dot, its classes, and the box of the model on screen.
SEEN = """
const layer = el.shadowRoot.querySelector('.scene-labels');
if (layer.hidden) return [];
const base = layer.getBoundingClientRect();
const rect = (e) => { const r = e.getBoundingClientRect();
  return {x: r.x - base.x, y: r.y - base.y, w: r.width, h: r.height}; };
return [...layer.querySelectorAll('.scene-label:not([hidden])')].map((box) => {
  const dot = layer.querySelector(`circle[data-label="${box.dataset.label}"]`);
  return {text: box.textContent, box: rect(box), behind: box.classList.contains('behind'),
    dot: [Number(dot.getAttribute('cx')), Number(dot.getAttribute('cy'))]};
});
"""


def seen(owner) -> dict:  # noqa: ANN001
    return {label["text"]: label for label in run(owner, SEEN)}


def screen(owner, point: list[float]) -> list[float]:  # noqa: ANN001
    """Where a model point is drawn, in the pixels of the view."""
    return run(
        owner,
        "const p = new el.THREE.Vector3(...arg).project(el.camera);"
        " return [(p.x + 1) / 2 * el.viewer.clientWidth, (1 - p.y) / 2 * el.viewer.clientHeight];",
        point,
    )


def overlap(a: dict, b: dict) -> bool:
    return not (
        a["x"] + a["w"] <= b["x"]
        or b["x"] + b["w"] <= a["x"]
        or a["y"] + a["h"] <= b["y"]
        or b["y"] + b["h"] <= a["y"]
    )


def on_model(owner, box: dict) -> bool:  # noqa: ANN001
    """True when a part is drawn under any of fifteen points of ``box``."""
    return run(
        owner,
        "const c = el.canvas.getBoundingClientRect();"
        " return [0, 1, 2, 3, 4].some((i) => [0, 1, 2].some((j) => Boolean(el.pick("
        "{clientX: c.left + arg.x + arg.w * i / 4, clientY: c.top + arg.y + arg.h * j / 2}))));",
        box,
    )


def picture(owner, name: str) -> None:  # noqa: ANN001
    if folder := os.environ.get("SCENE_PNG_DIR"):
        owner.page.screenshot(path=str(Path(folder) / name))


def test_scn_13_the_overlap_check_sees_an_overlap() -> None:
    box = {"x": 0, "y": 0, "w": 10, "h": 10}
    assert overlap(box, {**box, "x": 9})
    assert not overlap(box, {**box, "x": 10})


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_scn_13_labels_point_at_their_places_and_stay_off_the_model(
    owner, make, scheme
) -> None:  # noqa: ANN001
    owner.page.set_viewport_size({"width": 1129, "height": 792})
    owner.page.emulate_media(color_scheme=scheme)
    make(scene_page(PARTS, full=True, labels=LABELS), files=FILES)
    wait_scene(owner)
    found = seen(owner)
    assert sorted(found) == ["back face", "front face", "post top"]
    for label in LABELS:
        assert found[label["text"]]["dot"] == pytest.approx(
            screen(owner, label["at"]), abs=0.5
        )
    boxes = [label["box"] for label in found.values()]
    for i, box in enumerate(boxes):
        assert not on_model(owner, box), box
        assert not any(overlap(box, other) for other in boxes[i + 1 :]), boxes
    centre = screen(owner, [30, 20, 10])  # the check sees a box that is on the model
    assert on_model(owner, {"x": centre[0], "y": centre[1], "w": 10, "h": 10})
    picture(owner, f"labels-{scheme}.png")


def test_scn_13_labels_at_one_point_never_cover_each_other(owner, make) -> None:  # noqa: ANN001
    labels = [{"text": f"note number {i}", "at": [30, 0, 5]} for i in range(6)]
    make(scene_page(PARTS, full=True, labels=labels), files=FILES)
    wait_scene(owner)
    for key in ("iso", "front", "top", "side"):
        run(owner, "el.setView(arg);", key)
        boxes = [label["box"] for label in seen(owner).values()]
        assert len(boxes) == 6
        for i, box in enumerate(boxes):
            assert not any(overlap(box, other) for other in boxes[i + 1 :]), (
                key,
                boxes,
            )


def test_scn_13_a_label_follows_its_part_and_goes_with_it(owner, make) -> None:  # noqa: ANN001
    make(scene_page(PARTS, full=True, labels=LABELS), files=FILES)
    wait_scene(owner)
    run(
        owner,
        "el.setOffset('explode', el.parts[1], new el.THREE.Matrix4().makeTranslation(0, 0, 25));"
        " el.partsMoved();",
    )
    assert seen(owner)["post top"]["dot"] == pytest.approx(
        screen(owner, [15, 15, 65]), abs=0.5
    )
    shadow(owner, "[aria-label='Show post']").click()
    assert not info(owner)["post"]["visible"]
    assert sorted(seen(owner)) == ["back face", "front face"]


def test_scn_13_a_point_behind_the_model_is_fainter(owner, make) -> None:  # noqa: ANN001
    make(scene_page(PARTS, full=True, labels=LABELS), files=FILES)
    wait_scene(owner)
    for camera in ("front", "iso", "front"):
        run(owner, "el.setView(arg);", camera)
    found = seen(owner)
    assert found["back face"]["behind"] and not found["front face"]["behind"]
    # Without perspective too.
    owner.page.keyboard.press("l")
    run(owner, "el.setView('front');")
    found = seen(owner)
    assert found["back face"]["behind"] and not found["front face"]["behind"]


def test_scn_13_the_switch_and_the_key_hide_the_labels_and_the_choice_stays(
    owner, make
) -> None:  # noqa: ANN001
    made = make(scene_page(PARTS, full=True, labels=LABELS), files=FILES)
    wait_scene(owner)
    shadow(owner, "[data-menu=Look]").click()
    switch = shadow(owner, "[data-scene-tool='labels']")
    assert switch.get_attribute("aria-pressed") == "true"
    switch.click()
    assert seen(owner) == {} and switch.get_attribute("aria-pressed") == "false"
    shadow(owner, "canvas").focus()
    owner.page.keyboard.press("t")
    assert len(seen(owner)) == 3
    owner.page.keyboard.press("t")
    made.rewrite(scene_page(PARTS, full=True, labels=LABELS, units="mm"))
    owner.frame.wait_for_function(
        "() => document.querySelector('canvas-scene').shadowRoot"
        "?.querySelector('.size-note').textContent.includes('mm')"
    )
    assert seen(owner) == {}


def test_scn_13_a_scene_without_labels_has_no_switch_and_a_small_one_shows_them(
    owner, make
) -> None:  # noqa: ANN001
    made = make("<h1>Part</h1>" + scene_page(PARTS, height=300), files=FILES)
    wait_scene(owner)
    shadow(owner, ".enlarge").click()
    shadow(owner, "[data-menu=Look]").click()
    assert shadow(owner, "[data-scene-tool='labels']").is_hidden()
    shadow(owner, ".enlarge").click()
    made.rewrite("<h1>Part</h1>" + scene_page(PARTS, height=300, labels=LABELS))
    owner.frame.wait_for_function(
        "() => document.querySelector('canvas-scene').shadowRoot"
        "?.querySelectorAll('.scene-label:not([hidden])').length === 3"
    )
    picture(owner, "labels-small.png")


def test_scn_13_the_lead_lines_are_in_the_snapshot(owner, make) -> None:  # noqa: ANN001
    make(scene_page(PARTS, full=True, labels=LABELS), files=FILES)
    wait_scene(owner)
    at = run(
        owner,
        "const {end, point} = el.feature('labels').items[0];"
        " return [end.x + (point.x - end.x) / 4, end.y + (point.y - end.y) / 4];",
    )
    pixel = (
        "return el.snapshot().then(({image, rect}) => { const k = image.width / rect.width;"
        " const c = document.createElement('canvas'); c.width = image.width; c.height = image.height;"
        " c.getContext('2d').drawImage(image, 0, 0);"
        " return [...c.getContext('2d').getImageData(arg[0] * k, arg[1] * k, 1, 1).data]; });"
    )
    assert near(run(owner, pixel, at)[:3], (31, 35, 40), 60)
    shadow(owner, "canvas").focus()
    owner.page.keyboard.press("t")
    assert not near(run(owner, pixel, at)[:3], (31, 35, 40), 60)


def test_scn_13_the_labels_are_in_a_look(owner, make) -> None:  # noqa: ANN001
    def white(labels: list) -> int:
        made = make(
            "<title>Model</title>" + scene_page(PARTS, full=True, labels=labels),
            files=FILES,
        )
        wait_scene(owner)
        result = call(
            owner,
            "POST",
            f"/api/sessions/{made.sid}/look",
            json={"width": 1100, "height": 760, "scheme": "light"},
        )
        assert result["errors"] == [] and result["audit"]["findings"] == []
        if folder := os.environ.get("SCENE_PNG_DIR"):
            name = f"labels-look-{len(labels)}.png"
            (Path(folder) / name).write_bytes(Path(result["png"]).read_bytes())
        _, _, rows = decode_png(Path(result["png"]).read_bytes())
        return sum(near(p, (255, 255, 255), 1) for row in rows for p in row)

    assert white(LABELS) > white([]) + 3000


BAD = {
    "shape": (["x"], "label 1: must be an object"),
    "no-text": ([{"at": [0, 0, 0]}], 'label 1: key "text" is required'),
    "at": ([{"text": "a", "at": [0, 0]}], '"at" must be three numbers'),
    "part": (
        [{"text": "a", "at": [0, 0, 0], "part": "nut"}],
        'no part or group is called "nut"',
    ),
}


@pytest.mark.parametrize("case", BAD)
def test_scn_13_a_bad_label_gives_one_clear_problem(owner, make, case) -> None:  # noqa: ANN001
    labels, problem = BAD[case]
    make(scene_page(PARTS, labels=labels), files=FILES)
    error = shadow(owner, ".block-error")
    error.wait_for()
    assert problem in error.inner_text()


def test_scn_13_in_a_close_up_the_boxes_stay_near_their_points(owner, make) -> None:  # noqa: ANN001
    owner.page.set_viewport_size({"width": 1700, "height": 900})
    labels = [{"text": "middle", "at": [35, 25, 10]}]
    make(scene_page(PARTS, full=True, labels=labels), files=FILES)
    wait_scene(owner)
    length = run(
        owner,
        "el.controls.target.set(35, 25, 10); el.lens.position.sub(el.controls.target).multiplyScalar(0.25).add(el.controls.target);"
        " el.controls.update(); el.draw();"
        " const [item] = el.feature('labels').items; return Math.abs(item.end.x - item.point.x);",
    )
    assert length == pytest.approx(70, abs=2)
