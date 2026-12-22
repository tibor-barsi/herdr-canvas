"""Click a part of the 3D view for its size, volume and mass (SCN-15)."""

# ruff: noqa: E501  (long JavaScript snippets)

from __future__ import annotations

import json
import os
import struct
from pathlib import Path

import pytest

from .scene_fixtures import box_stl, glb_cube, hollow_box_stl, open_box_stl
from .test_scene_block import info, run, scene_page, shadow, wait_scene

pytestmark = pytest.mark.browser

FILES = {
    "cube.stl": box_stl((0, 0, 0)),
    "hollow.stl": hollow_box_stl((30, 0, 0), size=20, wall=5),
    "open.stl": open_box_stl((70, 0, 0)),
}
PARTS = [
    {"src": "cube.stl", "density": 2.7, "material": "aluminium"},
    {"src": "hollow.stl", "density": 8.0},
    {"src": "open.stl", "density": 1.0},
]


def scaled_glb(scale: list[float]) -> bytes:
    """The 10 mm GLB cube with its node scaled."""
    data = glb_cube(10.0)
    length = struct.unpack("<I", data[12:16])[0]
    document = json.loads(data[20 : 20 + length])
    document["nodes"][0]["scale"] = scale
    text = json.dumps(document).encode()
    text += b" " * (-len(text) % 4)
    rest = data[20 + length :]
    head = struct.pack("<4sII", b"glTF", 2, 20 + len(text) + len(rest))
    return head + struct.pack("<I4s", len(text), b"JSON") + text + rest


def at(owner, point) -> dict:  # noqa: ANN001
    """The position on the canvas where the model point is drawn."""
    return run(
        owner,
        "el.camera.updateMatrixWorld(); const p = new el.THREE.Vector3(...arg).project(el.camera);"
        " return {x: (p.x + 1) / 2 * el.canvas.clientWidth, y: (1 - p.y) / 2 * el.canvas.clientHeight};",
        point,
    )


def click_at(owner, point) -> None:  # noqa: ANN001
    shadow(owner, "canvas").click(position=at(owner, point))


def card(owner) -> str:  # noqa: ANN001
    return shadow(owner, ".select-card").inner_text()


def faded(owner) -> list[str]:  # noqa: ANN001
    """Names of the parts drawn faded."""
    return run(
        owner,
        "return el.parts.filter((p) => p.materials[0].opacity < 0.5).map((p) => p.name);",
    )


def start(owner, make, files=FILES, parts=PARTS, **config):  # noqa: ANN001, ANN201, ANN003
    """A full scene seen from the top with the part data tool on."""
    config.setdefault("units", "mm")
    made = make(scene_page(parts, full=True, **config), files=files)
    wait_scene(owner)
    button = shadow(owner, "[data-scene-tool=select]")
    button.click()
    assert button.get_attribute("aria-pressed") == "true"
    run(owner, "el.setView('top');")
    return made


def test_scn_15_a_click_shows_size_volume_and_mass_and_fades_the_rest(
    owner, make
) -> None:  # noqa: ANN001
    made = start(owner, make)
    click_at(owner, [5, 5, 10])
    text = card(owner)
    for expected in (
        "cube",
        "10.00 × 10.00 × 10.00 mm",
        "1.00 cm³",
        "2.70 g",
        "aluminium",
    ):
        assert expected in text
    assert faded(owner) == ["hollow", "open"]
    assert shadow(owner, ".part-row.selected").inner_text().strip() == "cube"
    [action] = made.wait_action("select", 1)
    assert action["value"] == {"part": "cube"}
    if folder := os.environ.get("SCENE_PNG_DIR"):
        owner.page.set_viewport_size({"width": 1129, "height": 792})
        run(owner, "el.setView('iso');")
        for scheme in ("light", "dark"):
            owner.page.emulate_media(color_scheme=scheme)
            owner.page.wait_for_timeout(300)
            owner.page.screenshot(path=str(Path(folder) / f"select-{scheme}.png"))


def test_scn_15_a_hollow_part_has_its_wall_volume_and_an_open_one_none(
    owner, make
) -> None:  # noqa: ANN001
    start(owner, make)
    click_at(owner, [40, 10, 20])
    # 20^3 - 10^3 = 7000 mm^3 = 7 cm^3, at 8 g/cm^3
    assert "20.00 × 20.00 × 20.00 mm" in card(owner)
    assert "7.00 cm³" in card(owner) and "56.00 g" in card(owner)
    shadow(owner, ".part-name").filter(has_text="open").click()
    assert "open surface, no volume" in card(owner)
    assert "Mass" not in card(owner)


def test_scn_15_nothing_esc_and_ending_the_tool_give_everything_back(
    owner, make
) -> None:  # noqa: ANN001
    start(owner, make)
    gone = shadow(owner, ".select-card")
    for end in ("nothing", "esc", "tool"):
        click_at(owner, [5, 5, 10])
        assert gone.is_visible() and faded(owner)
        if end == "nothing":
            click_at(owner, [5, 15, 0])
        elif end == "esc":
            owner.page.keyboard.press("Escape")
        else:
            shadow(owner, "[data-scene-tool=select]").click()
        assert gone.is_hidden() and faded(owner) == [], end
        assert shadow(owner, ".part-row.selected").count() == 0
    assert shadow(owner, ".pick-name").count() == 0


def test_scn_15_the_tool_the_cross_and_the_list_work_by_key(owner, make) -> None:  # noqa: ANN001
    make(scene_page(PARTS, full=True, units="mm"), files=FILES)
    wait_scene(owner)
    press = owner.page.keyboard.press
    shadow(owner, "canvas").focus()
    press("i")
    assert run(owner, "return el.state.tool;") == "select"
    shadow(owner, ".pick-name").filter(has_text="hollow").focus()
    press("Enter")
    assert "hollow" in card(owner)
    press("Escape")
    shadow(owner, "canvas").focus()
    press("2")
    press("Enter")  # the middle of the fitted row of boxes is the hollow one
    assert "hollow" in card(owner)
    press("i")
    assert shadow(owner, ".select-card").is_hidden()


def test_scn_15_a_scaled_glb_node_and_other_units_count(owner, make) -> None:  # noqa: ANN001
    files = {"wide.glb": scaled_glb([2, 1, 1]), "mirrored.glb": scaled_glb([-1, 1, 1])}
    parts = [
        {"src": "wide.glb", "density": 1.0},
        {"src": "mirrored.glb", "density": 1.0},
    ]
    start(owner, make, files=files, parts=parts, units="cm")
    shadow(owner, ".part-name").filter(has_text="wide").click()
    # 20 x 10 x 10 cm = 2000 cm^3 = 2 kg at 1 g/cm^3
    for expected in ("20.00 × 10.00 × 10.00 cm", "2000.00 cm³", "2.00 kg"):
        assert expected in card(owner)
    shadow(owner, ".part-name").filter(has_text="mirrored").click()
    assert "1000.00 cm³" in card(owner) and "1.00 kg" in card(owner)


@pytest.mark.parametrize(
    ("units", "volume", "mass"),
    [
        ("in", "16387.06 cm³", "16.39 kg"),
        ("m", "1000000000.00 cm³", "1000000.00 kg"),
        ("", "1000.00 units³", None),
    ],
)
def test_scn_15_units_are_converted(owner, make, units, volume, mass) -> None:  # noqa: ANN001
    start(owner, make, parts=[{"src": "cube.stl", "density": 1.0}], units=units)
    click_at(owner, [5, 5, 10])
    assert volume in card(owner)
    assert (mass in card(owner)) if mass else ("Mass" not in card(owner))


def test_scn_15_a_split_step_file_gives_every_part_the_density(owner, make) -> None:  # noqa: ANN001
    from .scene_fixtures import two_solid_step

    start(
        owner,
        make,
        files={"two.step": two_solid_step()},
        parts=[{"src": "two.step", "split": True, "density": 2.0}],
    )
    for name, volume, mass in (
        ("left", "1.00 cm³", "2.00 g"),
        ("right", "0.216 cm³", "0.432 g"),
    ):
        shadow(owner, ".part-name").filter(has_text=name).click()
        assert volume in card(owner) and mass in card(owner)


def test_scn_15_the_selection_survives_a_page_rewrite(owner, make) -> None:  # noqa: ANN001
    made = start(owner, make)
    click_at(owner, [5, 5, 10])
    changed = [{**PARTS[0], "density": 7.8}, *PARTS[1:]]
    made.rewrite(scene_page(changed, full=True, units="mm"))
    owner.frame.wait_for_function(
        "() => document.querySelector('canvas-scene').shadowRoot"
        "?.querySelector('.select-card').textContent.includes('7.80 g')"
    )
    assert faded(owner) == ["hollow", "open"]
    assert info(owner)["hollow"]["opacity"] == 1  # the fading is not a setting


def test_scn_15_a_bad_density_shows_an_error_box(owner, make) -> None:  # noqa: ANN001
    make(scene_page([{"src": "cube.stl", "density": -1}]), files=FILES)
    owner.frame.wait_for_function(
        "() => document.querySelector('canvas-scene').shadowRoot?.textContent.includes('\"density\" must be above 0')"
    )
