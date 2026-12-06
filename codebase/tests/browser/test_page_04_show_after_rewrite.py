"""A page rewritten and shown again at once reaches the open window (PAGE-04).

Agents write a page and call ``show`` right after. When ``show`` saves the new
version before the file watcher sees the write, ``show`` must send it to the
window itself: the window keeps a page that is already on screen and waits for
the update.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from .pdf_fixtures import text_pdf
from .support import call
from .test_view_04_pdf_viewer import wait_ready

pytestmark = pytest.mark.browser

WAIT_MS = 8000
SHOWN = "(t) => document.getElementById('v')?.textContent === t"


def show(made, name: str = "page.html", copy: Path | None = None) -> dict:  # noqa: ANN001
    body = {"project": str(made.folder.parents[1]), "name": name}
    if copy is not None:
        body["copy"] = str(copy)
    return call(made.owner, "POST", f"/api/sessions/{made.sid}/show", json=body)


def test_page_04_a_page_rewritten_and_shown_at_once_reaches_the_open_window(
    make, owner
) -> None:  # noqa: ANN001
    made = make("<p id=v>one</p>")
    made.rewrite("<p id=v>two</p>")
    assert show(made)["version"] == 2
    owner.frame.wait_for_function(SHOWN, arg="two", timeout=WAIT_MS)


def test_page_04_a_page_copied_in_by_show_reaches_the_open_window(
    make, owner, tmp_path: Path
) -> None:  # noqa: ANN001
    made = make("<p id=v>one</p>")
    source = tmp_path / "build" / "page.html"
    source.parent.mkdir()
    source.write_text("<p id=v>two</p>")
    assert show(made, copy=source)["version"] == 2
    owner.frame.wait_for_function(SHOWN, arg="two", timeout=WAIT_MS)


def test_page_04_a_rewrite_the_watcher_saved_first_reaches_the_window(
    make, owner
) -> None:  # noqa: ANN001
    made = make("<p id=v>one</p>")
    made.rewrite("<p id=v>two</p>")
    saved = made.folder / "history" / "pages" / "page.0002.html"
    for _ in range(200):  # the watcher saves (and pushes) it before show
        if saved.exists():
            break
        owner.page.wait_for_timeout(10)
    assert show(made)["version"] == 2
    owner.frame.wait_for_function(SHOWN, arg="two", timeout=WAIT_MS)


def test_page_04_a_new_page_shown_at_once_keeps_what_its_scripts_built(
    make, owner
) -> None:  # noqa: ANN001
    made = make("<p id=v>one</p>")
    (made.folder / "next.html").write_text(
        "<p id=v>next</p><script>document.body.append("
        "Object.assign(document.createElement('div'), {id: 'built'}))</script>"
    )
    assert show(made, "next.html")["version"] == 1
    owner.frame.wait_for_selector("#built", state="attached")
    owner.frame.evaluate("window.__first = true")
    owner.page.wait_for_timeout(1000)  # an update for it would have come by now
    assert owner.frame.evaluate("window.__first === true")  # not reloaded
    assert owner.frame.locator("#built").count() == 1  # not morphed away


def test_page_04_a_pdf_copied_in_again_by_show_updates_the_viewer(
    make, owner, tmp_path: Path
) -> None:  # noqa: ANN001
    made = make("<p>first</p>")
    source = tmp_path / "build" / "doc.pdf"
    source.parent.mkdir()
    source.write_bytes(text_pdf(2))
    show(made, "doc.pdf", copy=source)
    wait_ready(owner)
    source.write_bytes(text_pdf(2, tag=" v2"))
    assert show(made, "doc.pdf", copy=source)["version"] == 2
    owner.frame.wait_for_function(
        "acViewer.index !== null && acViewer.index.text.includes(' v2')",
        timeout=WAIT_MS,
    )
