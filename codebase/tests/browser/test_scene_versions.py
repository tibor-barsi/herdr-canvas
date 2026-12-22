"""Model versions of ``canvas-scene``: each one alone, and what changed (SCN-18)."""

# ruff: noqa: E501  (long JavaScript snippets)

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from .scene_fixtures import box_stl, two_solid_step
from .solids import cube_step
from .support import block
from .test_scene_block import info, run, scene_page, shadow, wait_scene

pytestmark = pytest.mark.browser

GREEN, BLUE, RED, GREY = "#2fa84f", "#2f7de1", "#d63c3c", "#8c96a5"


def reordered(stl: bytes) -> bytes:
    """The same triangles, last first, each beginning at another corner."""
    facets = [stl[i : i + 50] for i in range(84, len(stl), 50)]
    turned = [f[:12] + f[24:48] + f[12:24] + f[48:] for f in reversed(facets)]
    return stl[:84] + b"".join(turned)


BASE = box_stl((0, 0, 0), (60, 40, 10))
FILES = {
    "base1.stl": BASE,
    "base2.stl": reordered(BASE),
    "post1.stl": box_stl((10, 10, 10), (10, 10, 30)),
    "post2.stl": box_stl((10, 10, 10), (10, 10, 40)),
    "clip.stl": box_stl((40, 10, 10), (10, 10, 10)),
    "knob.stl": box_stl((40, 25, 10), (8, 8, 8)),
}
OLD = [
    {"src": "base1.stl", "name": "base", "colour": "#4e8fc7"},
    {"src": "post1.stl", "name": "post", "colour": "#d9914a"},
    {"src": "clip.stl", "name": "clip"},
]
NEW = [
    {"src": "base2.stl", "name": "base", "colour": "#4e8fc7"},
    {"src": "post2.stl", "name": "post", "colour": "#d9914a"},
    {"src": "knob.stl", "name": "knob"},
]
VERSIONS = [{"name": "v1", "src": "v1.json"}, {"name": "v2", "parts": NEW}]
WITH_MANIFEST = {**FILES, "v1.json": json.dumps({"parts": OLD})}


def versions_page(versions: list[dict], **config) -> str:  # noqa: ANN003
    """A full view with ``versions`` and no parts of its own."""
    return block(
        "canvas-scene",
        "scene",
        {"full": True, "units": "mm", "versions": versions, **config},
    )


def choose(owner, label: str) -> None:  # noqa: ANN001
    """Press the version button ``label`` and wait for the parts."""
    shadow(owner, ".version-steps").get_by_text(label, exact=True).click()
    wait_step(owner, label)


def wait_step(owner, label: str) -> None:  # noqa: ANN001
    owner.frame.wait_for_function(
        "(label) => { const el = document.querySelector('canvas-scene');"
        " return el.feature('versions').label === label && el.renderIdle"
        " && el.entries.some((e) => e.cfg.version === label.split(' ')[0]); }",
        arg=label,
    )


def drawn(owner) -> dict:  # noqa: ANN001
    """Colour and opacity of every part that is drawn, by name."""
    rows = run(
        owner,
        "return el.entries.flatMap((e) => e.parts).filter((p) => p.object && p.object.visible)"
        ".map((p) => [p.name, '#' + p.materials[0].color.getHexString(), p.materials[0].opacity]);",
    )
    assert len({name for name, *_ in rows}) == len(rows)  # no part is drawn twice
    return {name: (colour, opacity) for name, colour, opacity in rows}


def legend(owner) -> list[str]:  # noqa: ANN001
    return shadow(owner, ".version-legend > span").all_inner_texts()


def keep_shot(owner, name: str) -> None:  # noqa: ANN001
    if folder := os.environ.get("SCENE_PNG_DIR"):  # set by hand to view the pictures
        owner.page.screenshot(path=str(Path(folder) / name))


def test_scn_18_the_last_version_is_shown_first_and_the_older_one_loads_when_asked(
    owner, make
) -> None:  # noqa: ANN001
    asked = []
    owner.page.on("request", lambda r: asked.append(r.url.rsplit("/", 1)[-1]))
    make(versions_page(VERSIONS), files=WITH_MANIFEST)
    wait_scene(owner)
    assert list(info(owner)) == ["base", "post", "knob"]
    assert shadow(owner, ".version-steps button").all_inner_texts() == [
        "v1",
        "v1 → v2",
        "v2",
    ]
    assert legend(owner) == []
    old_files = {"v1.json", "base1.stl", "post1.stl", "clip.stl"}
    assert not old_files & set(asked)
    choose(owner, "v1")
    assert list(info(owner)) == ["base", "post", "clip"]
    assert set(drawn(owner)) == {"base", "post", "clip"}
    assert old_files <= set(asked)
    choose(owner, "v2")
    choose(owner, "v1")
    assert asked.count("clip.stl") == 1  # kept, not loaded again


def test_scn_18_a_comparison_colours_new_changed_and_removed_parts(owner, make) -> None:  # noqa: ANN001
    make(versions_page(VERSIONS), files=WITH_MANIFEST)
    wait_scene(owner)
    choose(owner, "v1 → v2")
    found = drawn(owner)
    # The base has the same triangles in another order: it is unchanged.
    assert found["base"][0] == GREY and found["base"][1] < 0.5
    assert found["post"] == (BLUE, 1)
    assert found["knob"] == (GREEN, 1)
    assert found["clip"][0] == RED and found["clip"][1] < 0.5
    assert legend(owner) == ["1 new", "1 changed", "1 removed", "1 unchanged"]
    swatches = shadow(owner, ".swatch input").evaluate_all(
        "(all) => all.map((e) => e.value)"
    )
    assert swatches == [
        GREY,
        BLUE,
        GREEN,
        RED,
    ]  # base, post, knob, then the removed clip
    # The old post was 30 high: of its twelve edges the four at the bottom are still there.
    outline = run(
        owner,
        "const v = el.feature('versions'); const [[part, {lines}]] = [...v.outlines];"
        " const box = new el.THREE.Box3().setFromObject(lines);"
        " return [v.outlines.size, part.name, box.min.toArray(), box.max.toArray(),"
        " lines.geometry.attributes.position.count / 2, '#' + lines.material.color.getHexString()];",
    )
    assert outline == [1, "post", [10, 10, 10], [20, 20, 40], 8, RED]
    lowest = (
        "const part = el.parts.find((p) => p.name === 'post');"
        " el.setOffset('explode', part, new el.THREE.Matrix4().makeTranslation(0, 0, 25));"
        " el.partsMoved(); const [{lines}] = [...el.feature('versions').outlines.values()];"
        " return new el.THREE.Box3().setFromObject(lines).min.z;"
    )
    assert run(owner, lowest) == 35  # the old edges go along with the moved part
    choose(owner, "v2")
    assert drawn(owner)["base"] == ("#4e8fc7", 1)
    assert drawn(owner)["post"] == ("#d9914a", 1)
    assert run(owner, "return el.feature('versions').outlines.size;") == 0


@pytest.mark.parametrize(
    ("size", "origin", "same"),
    [
        ((60, 40, 10), (0, 0, 0), True),
        ((60, 40, 10.01), (0, 0, 0), False),
        ((60, 40, 10), (0, 0, 0.01), False),
    ],
)
def test_scn_18_a_hundredth_of_a_millimetre_is_a_change(
    owner, make, size, origin, same
) -> None:  # noqa: ANN001
    files = {"a.stl": BASE, "b.stl": reordered(box_stl(origin, size))}
    versions = [{"name": "a", "src": "a.stl"}, {"name": "b", "src": "b.stl"}]
    make(versions_page(versions), files=files)
    wait_scene(owner)
    choose(owner, "a → b")
    assert legend(owner)[1] == ("0 changed" if same else "1 changed")


def test_scn_18_a_shape_with_the_same_box_and_vertex_count_can_be_changed(
    owner, make
) -> None:  # noqa: ANN001
    # Two steps on a plate that swap places: same box, same number of triangles.
    def plate(at: int) -> bytes:
        parts = [BASE, box_stl((at, 0, 10), (10, 40, 10))]
        facets = b"".join(p[84:] for p in parts)
        return BASE[:80] + (24).to_bytes(4, "little") + facets

    versions = [{"name": "a", "src": "a.stl"}, {"name": "b", "src": "b.stl"}]
    make(versions_page(versions), files={"a.stl": plate(10), "b.stl": plate(30)})
    wait_scene(owner)
    choose(owner, "a → b")
    assert legend(owner)[1] == "1 changed"


def test_scn_18_two_step_files_are_compared_solid_by_solid(owner, make) -> None:  # noqa: ANN001
    second = cube_step(6.0).replace("'cube'", "'right'")
    bigger = cube_step(8.0).replace("'cube'", "'right'")
    assert second != bigger
    new = two_solid_step()
    for number in ("6.", "6.0"):
        new = new.replace(f",{number},", ",8.,").replace(f",{number})", ",8.)")
    assert new != two_solid_step()
    versions = [
        {"name": "first", "src": "asm-1.step"},
        {"name": "second", "src": "asm-2.step"},
    ]
    make(
        versions_page(versions),
        files={"asm-1.step": two_solid_step(), "asm-2.step": new},
    )
    wait_scene(owner)
    choose(owner, "first → second")
    assert legend(owner) == ["0 new", "1 changed", "0 removed", "1 unchanged"]
    assert drawn(owner)["right"][0] == BLUE and drawn(owner)["left"][0] == GREY


def test_scn_18_the_keys_step_through_the_versions_and_around(owner, make) -> None:  # noqa: ANN001
    make(versions_page(VERSIONS), files=WITH_MANIFEST)
    wait_scene(owner)
    shadow(owner, "canvas").focus()
    for key, label in (("R", "v1 → v2"), ("R", "v1"), ("R", "v2"), ("r", "v1")):
        owner.page.keyboard.press(key)
        wait_step(owner, label)
        pressed = shadow(owner, ".version-steps button[aria-pressed=true]")
        assert pressed.all_inner_texts() == [label]


def test_scn_18_camera_section_hidden_parts_and_colours_stay(owner, make) -> None:  # noqa: ANN001
    made = make(versions_page(VERSIONS), files=WITH_MANIFEST)
    wait_scene(owner)
    view = "return [el.camera.position.toArray(), el.controls.target.toArray(), el.state.section.axis, el.state.section.value];"
    run(
        owner,
        "const id = (name) => el.parts.find((p) => p.name === name).id;"
        " el.patchParts([id('post')], {colour: '#123456'});"
        " el.patchParts([id('base')], {visible: false}); el.setSectionAxis('y');",
    )
    before = run(owner, view)
    choose(owner, "v1")
    assert run(owner, view) == before
    assert drawn(owner)["post"][0] == "#123456" and "base" not in drawn(owner)
    choose(owner, "v1 → v2")
    assert run(owner, view) == before
    assert drawn(owner)["post"][0] == BLUE and "base" not in drawn(owner)
    # A rewritten page with one more version keeps what the owner looks at.
    three = [*VERSIONS, {"name": "v3", "parts": NEW[:2]}]
    made.rewrite(versions_page(three))
    owner.frame.wait_for_function(
        "() => document.querySelector('canvas-scene').shadowRoot"
        "?.querySelectorAll('.version-steps button').length === 5"
    )
    wait_scene(owner)
    assert run(owner, "return el.feature('versions').label;") == "v1 → v2"
    assert run(owner, view) == before
    assert drawn(owner)["post"][0] == BLUE and "base" not in drawn(owner)
    choose(owner, "v2")
    assert drawn(owner)["post"][0] == "#123456"


def test_scn_18_a_rewritten_version_or_part_file_is_compared_again(owner, make) -> None:  # noqa: ANN001
    made = make(versions_page(VERSIONS), files=WITH_MANIFEST)
    wait_scene(owner)
    choose(owner, "v1 → v2")
    # The older version gets the knob; then its post becomes as high as the new one.
    more = json.dumps({"parts": [*OLD, {"src": "knob.stl", "name": "knob"}]})
    for name, content, expected in (
        ("v1.json", more.encode(), ["0 new", "1 changed", "1 removed", "2 unchanged"]),
        ("post1.stl", FILES["post2.stl"], ["0 new", "0 changed", "1 removed", "3 unchanged"]),
        ("post2.stl", FILES["knob.stl"], ["0 new", "1 changed", "1 removed", "2 unchanged"]),
    ):  # fmt: skip
        (made.folder / name).write_bytes(content)
        owner.frame.wait_for_function(
            "(text) => document.querySelector('canvas-scene').shadowRoot"
            "?.querySelector('.version-legend').textContent === text",
            arg="".join(expected),
        )


def test_scn_18_a_version_that_cannot_be_read_leaves_the_view_as_it_is(
    owner, make
) -> None:  # noqa: ANN001
    make(versions_page(VERSIONS), files=FILES)  # v1.json is missing
    wait_scene(owner)
    shadow(owner, ".version-steps").get_by_text("v1", exact=True).click()
    note = shadow(owner, ".version-legend").get_by_text("could not read manifest")
    note.wait_for()
    assert 'version "v1"' in note.inner_text() and "v1.json" in note.inner_text()
    assert list(info(owner)) == ["base", "post", "knob"]
    assert "v1.json" in owner.reports_of("error")[-1]["message"]


def test_scn_18_a_part_that_fails_to_load_gives_no_false_comparison(
    owner, make
) -> None:  # noqa: ANN001
    files = {k: v for k, v in WITH_MANIFEST.items() if k != "post1.stl"}
    make(versions_page(VERSIONS), files=files)
    wait_scene(owner)
    choose(owner, "v1 → v2")
    assert legend(owner) == ["Not compared: post of v1 could not be loaded"]
    assert drawn(owner)["knob"][0] not in (GREEN, BLUE, RED, GREY)


BAD = {
    "one": ([{"name": "a", "src": "a.stl"}], "at least two versions"),
    "nameless": ([{"src": "a.stl"}, {"name": "b", "src": "a.stl"}], 'needs a "name"'),
    "twice": ([{"name": "a", "src": "a.stl"}] * 2, "used twice"),
    "empty": ([{"name": "a"}, {"name": "b", "src": "a.stl"}], 'needs "src"'),
    "both": (
        [{"name": "a", "src": "a.stl", "parts": []}, {"name": "b", "src": "a.stl"}],
        'needs "src"',
    ),
    "type": ([{"name": "a", "src": "a.obj"}, {"name": "b", "src": "a.stl"}], "a.obj"),
    "part": (
        [{"name": "a", "parts": [{"src": "a.stl", "colour": "red"}]},
         {"name": "b", "src": "a.stl"}],
        "hex colour",
    ),
}  # fmt: skip


def test_scn_18_bad_versions_name_the_problem(owner, make) -> None:  # noqa: ANN001
    good = [{"name": "a", "src": "a.stl"}, {"name": "b", "src": "a.stl"}]
    pages = {key: versions for key, (versions, _) in BAD.items()} | {"good": good}
    html = "".join(
        block("canvas-scene", key, {"versions": versions})
        for key, versions in pages.items()
    )
    make(html, files={"a.stl": BASE})
    wait_scene(owner, canvas_id="good")
    for key, (_, text) in BAD.items():
        box = owner.frame.locator(f"[data-canvas-id={key}] .block-error")
        assert text in box.inner_text(), key
    assert owner.frame.locator("[data-canvas-id=good] .block-error").count() == 0


def test_scn_18_a_scene_without_versions_has_no_control(owner, make) -> None:  # noqa: ANN001
    make(scene_page(NEW, full=True), files=FILES)
    wait_scene(owner)
    assert shadow(owner, ".versions").is_hidden()
    assert run(owner, "return el.key('versions:next');") is False


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_scn_18_the_comparison_fits_the_owners_window(owner, make, scheme) -> None:  # noqa: ANN001
    owner.page.set_viewport_size({"width": 1129, "height": 792})
    owner.page.emulate_media(color_scheme=scheme)
    make(versions_page(VERSIONS), files=WITH_MANIFEST)
    wait_scene(owner)
    choose(owner, "v1 → v2")
    boxes = [
        shadow(owner, s).bounding_box()
        for s in (".version-legend", ".scene-side", ".bar-view")
    ]
    control, side, bar = boxes
    assert control["x"] + control["width"] <= side["x"]
    assert control["y"] + control["height"] <= bar["y"] + bar["height"]
    keep_shot(owner, f"versions-{scheme}.png")


def test_scn_18_parts_that_were_only_numbered_anew_are_unchanged(owner, make) -> None:  # noqa: ANN001
    boxes = {f"box{i}.stl": box_stl((20 * i, 0, 0), (10, 10, 5 + i)) for i in range(4)}

    def numbered(*order: int) -> list[dict]:
        return [
            {"src": f"box{b}.stl", "name": f"pin-{i}"} for i, b in enumerate(order, 1)
        ]

    versions = [
        {"name": "v1", "parts": numbered(0, 1, 2)},
        {"name": "v2", "parts": numbered(1, 2, 3)},
    ]
    make(versions_page(versions), files=boxes)
    wait_scene(owner)
    for _ in range(2):  # the second comparison finds the same as the first
        choose(owner, "v1 → v2")
        assert legend(owner) == ["1 new", "0 changed", "1 removed", "2 unchanged"]
        assert shadow(owner, ".part-row").count() == 4
        choose(owner, "v2")
        assert shadow(owner, ".part-row").count() == 3
