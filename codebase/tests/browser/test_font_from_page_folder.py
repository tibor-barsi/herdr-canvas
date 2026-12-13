"""A page may load a font file from its own page folder (SEC-06)."""

from __future__ import annotations

from pathlib import Path

import pytest

import agent_canvas

pytestmark = pytest.mark.browser

FONT = (
    Path(agent_canvas.__file__).parent
    / "static/vendor/katex/fonts/KaTeX_AMS-Regular.woff2"
)
PAGE = """<!doctype html><title>t</title><style>
@font-face { font-family: Probe; src: url("probe.woff2") format("woff2"); }
p { font-family: Probe, serif; }
</style><p>Probe text</p>"""


def test_sec_06_a_font_file_of_the_page_folder_loads(owner, make) -> None:  # noqa: ANN001
    make(PAGE, files={"probe.woff2": FONT.read_bytes()})
    loaded = owner.frame.evaluate(
        "document.fonts.load('16px Probe').then((faces) => faces.length)"
    )
    assert loaded == 1
