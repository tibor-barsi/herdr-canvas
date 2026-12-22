"""All features of the full 3D view in one scene (SCN-09 to SCN-21)."""

# ruff: noqa: E501  (long JavaScript snippets)

from __future__ import annotations

import json
import os
import re
from itertools import combinations
from pathlib import Path

import pytest

from helpers import PACKAGE_DIR

from .scene_fixtures import box_stl
from .test_scene_block import run, scene_page, shadow, wait_scene

pytestmark = pytest.mark.browser

FILES = {
    "base.stl": box_stl((0, 0, 0), (120, 80, 10)),
    "rail.stl": box_stl((10, 35, 10), (100, 10, 8)),
    "cart.stl": box_stl((40, 25, 18), (30, 30, 12)),
    "arm.stl": box_stl((50, 35, 30), (10, 10, 40)),
}
N = 12
GRID = [
    [40 + 30 * i / N, 25 + 30 * j / N, 30.0] for j in range(N + 1) for i in range(N + 1)
]
CELLS = [j * (N + 1) + i for j in range(N) for i in range(N)]
STRESS = {
    "units": "MPa",
    "vertices": GRID,
    "triangles": [
        t for a in CELLS for t in ([a, a + 1, a + N + 2], [a, a + N + 2, a + N + 1])
    ],
    "values": [(x - 40) * 5 for x, _, _ in GRID],
    "displacement": [[0, 0, -0.001 * (x - 40)] for x, _, _ in GRID],
    "note": "10 N on the free edge",
}
SCENE = {
    "full": True,
    "units": "mm",
    "views": [
        {"name": "Whole model", "result": "none"},
        {"name": "Cart", "from": [1, -1, 0.6], "hide": ["arm"], "result": "none"},
        {"name": "Stress", "result": "Stress", "exaggerate": True},
        {"name": "Apart", "explode": 0.5, "joints": {"travel": 20}, "result": "none"},
    ],
    "labels": [
        {"text": "rail", "at": [12, 35, 14], "part": "rail"},
        {"text": "cart", "at": [70, 40, 24], "part": "cart"},
    ],
    "joints": [
        {"name": "travel", "type": "slide", "parts": ["moving"], "axis": [1, 0, 0], "min": -30, "max": 40},
        {"name": "arm", "type": "rotate", "parts": ["arm"], "axis": [0, 1, 0], "origin": [55, 40, 30], "min": -60, "max": 60},
    ],
    "results": [{"name": "Stress", "src": "stress.json", "part": "cart", "limit": 180}],
    "bed": {"size": [180, 180], "height": 100, "name": "Printer A", "file": "plate.3mf"},
}  # fmt: skip
PARTS = [
    {"src": "base.stl", "group": "fixed", "density": 2.7, "material": "aluminium"},
    {"src": "rail.stl", "group": "fixed"},
    {"src": "cart.stl", "group": "moving"},
    {"src": "arm.stl", "group": "moving", "explode": [0, 0, 60]},
]
SCENE["versions"] = [
    {
        "name": "v1",
        "parts": [{**PARTS[0], "src": "base-old.stl", "name": "base"}, *PARTS[1:3]],
    },
    {"name": "v2", "parts": PARTS},
]
FILES["base-old.stl"] = box_stl((0, 0, 0), (100, 80, 10))
BOXES = """
  const boxes = {};
  for (const s of ['.bar-view', '.bar-use', '.view-tabs', '.scene-side', '.result-card', '.select-card',
    '.bed-note', '.size-note', '.axis-cross', '.scene-panel:not([hidden])', '.scene-label']) {
    el.shadowRoot.querySelectorAll(s).forEach((n, i) => {
      const r = n.getBoundingClientRect();
      if (r.width && r.height) boxes[s + i] = [r.left, r.top, r.right, r.bottom];
    });
  }
  return boxes;"""


def overlaps(owner) -> list[tuple[str, str]]:  # noqa: ANN001
    """The controls that cover each other or leave the window."""
    boxes = run(owner, BOXES)
    width, height = run(owner, "return [innerWidth, innerHeight];")
    found = [
        (a, b)
        for a, b in combinations(boxes, 2)
        if boxes[a][0] < boxes[b][2]
        and boxes[b][0] < boxes[a][2]
        and boxes[a][1] < boxes[b][3]
        and boxes[b][1] < boxes[a][3]
    ]
    outside = [
        (name, "window")
        for name, (left, top, right, bottom) in boxes.items()
        if left < 0 or top < 0 or right > width or bottom > height
    ]
    return found + outside


def everything(make, **config):  # noqa: ANN001, ANN003, ANN201
    files = {**FILES, "stress.json": json.dumps(STRESS).encode(), "plate.3mf": b"PK"}
    return make(
        "<title>All</title>" + scene_page(PARTS, **{**SCENE, **config}), files=files
    )


@pytest.mark.parametrize("size", [(1129, 792), (1500, 940), (1920, 1080)])
def test_scn_10_all_controls_stay_clear_of_each_other(owner, make, size) -> None:  # noqa: ANN001
    owner.page.emulate_media(color_scheme="dark", reduced_motion="reduce")
    owner.page.set_viewport_size({"width": size[0], "height": size[1]})
    everything(make)
    wait_scene(owner)
    folder = os.environ.get("SCENE_PNG_DIR")
    for index, view in enumerate(SCENE["views"]):
        shadow(owner, f".view-tabs button:text-is('{view['name']}')").click()
        if view["name"] == "Stress":
            shadow(owner, "[data-scene-tool=select]").click()
            run(owner, "el.feature('select').select(el.parts[0]);")
        if view["name"] == "Apart":
            shadow(owner, ".version-steps button:text-is('v1 → v2')").click()
            shadow(owner, ".version-legend").filter(has_text="1 new").wait_for()
        if folder:
            owner.page.wait_for_timeout(150)  # the frame's new picture
            name = f"together-{size[0]}-{index}.png"
            owner.page.screenshot(path=str(Path(folder) / name))
        assert overlaps(owner) == [], view["name"]
        assert run(
            owner,
            "return [...el.shadowRoot.querySelectorAll('.with-label')].every((n) =>"
            " Math.abs(n.firstChild.getBoundingClientRect().top - n.lastChild.getBoundingClientRect().top) < 12);",
        )
    run(owner, "el.shadowRoot.querySelector('.bar-use').style.left = '90%';")
    assert overlaps(owner)  # the check itself sees a bar that is out of place


def test_scn_10_the_example_of_the_guide_is_a_valid_scene(owner, make) -> None:  # noqa: ANN001
    text = (PACKAGE_DIR / "guide" / "scene.md").read_text()
    example = json.loads(re.search(r"```json\n(.*?)```", text, re.S)[1])
    make(scene_page(example.pop("parts"), **example), files={})
    shadow(owner, ".view-tabs button").first.wait_for()
    assert shadow(owner, ".block-error").count() == 0


def test_scn_07_a_mark_goes_with_its_part_and_is_given_in_file_coordinates(
    owner,
    make,  # noqa: ANN001
) -> None:
    joints = [{"name": "travel", "type": "slide", "parts": ["cart"], "axis": [1, 0, 0], "min": 0, "max": 40}]  # fmt: skip
    made = make(
        scene_page([{"src": "cart.stl"}], full=True, joints=joints), files=FILES
    )
    wait_scene(owner)
    sprite = "return el.markSprites.map((s) => Math.round(s.position.x * 100) / 100);"
    run(owner, "el.setView('top'); el.feature('motion').set('travel', 40);")
    shadow(owner, "canvas").focus()
    owner.page.keyboard.press("y")
    run(owner, "el.fitVisible();")
    owner.page.keyboard.press("Enter")
    [mark] = made.wait_action("scene-mark", 1)
    x, y, z = mark["value"]["point"]
    assert [x, y, z] == pytest.approx([55, 40, 30], abs=1.5)
    [moved] = run(owner, sprite)
    run(owner, "el.feature('motion').set('travel', 0);")
    [home] = run(owner, sprite)
    assert moved - home == pytest.approx(40, abs=0.1)


def test_scn_19_a_joint_moves_a_group_and_a_kind_with_y_up(owner, make) -> None:  # noqa: ANN001
    files = {f"bolt-{i}.stl": box_stl((20 * i, 0, 0), (5, 5, 5)) for i in (1, 2)}
    parts = [
        {"src": "bolt-1.stl"},
        {"src": "bolt-2.stl"},
        {"src": "arm.stl", "group": "top"},
    ]
    joints = [{"name": "lift", "type": "slide", "parts": ["bolt", "top"], "axis": [0, 1, 0], "min": 0, "max": 9}]  # fmt: skip
    make(scene_page(parts, full=True, up="y", joints=joints), files={**FILES, **files})
    wait_scene(owner)
    run(owner, "el.feature('motion').set('lift', 9);")
    assert run(owner, "return el.parts.map((p) => p.moved.elements[13]);") == [9, 9, 9]


def test_scn_10_a_small_box_among_other_elements_enlarges_and_goes_back(
    owner, make
) -> None:  # noqa: ANN001
    owner.page.set_viewport_size({"width": 1129, "height": 792})
    config = {**SCENE, "full": False, "height": 300, "views": SCENE["views"][2:]}
    files = {**FILES, "stress.json": json.dumps(STRESS).encode(), "plate.3mf": b"PK"}
    page = (
        '<title>Report</title><link rel="stylesheet" href="/static/kit/kit.css">'
        f'<main class="page"><h1>Report</h1>{scene_page(PARTS, **config)}<p>Text below</p></main>'
    )
    make(page, files=files)
    wait_scene(owner)
    size = "const r = el.getBoundingClientRect(); return [r.left, r.top, r.right - innerWidth, r.bottom - innerHeight];"
    small = run(owner, size)
    assert run(owner, "return el.viewer.clientHeight;") == 300
    left = run(
        owner,
        "const b = el.visibleBox(), c = el.canvas.getBoundingClientRect(); let x = 1e9;"
        " for (const i of [b.min.x, b.max.x]) for (const j of [b.min.y, b.max.y]) for (const k of [b.min.z, b.max.z])"
        "  x = Math.min(x, c.left + (new el.THREE.Vector3(i, j, k).project(el.camera).x + 1) / 2 * c.width);"
        " return x - el.shadowRoot.querySelector('.result-card').getBoundingClientRect().right;",
    )
    assert left >= 0  # the scale stands beside the model
    shadow(owner, ".enlarge").click()
    assert run(owner, size) == [0, 0, 0, 0]
    shadow(owner, ".enlarge").click()
    assert run(owner, size) == pytest.approx(small, abs=1)
