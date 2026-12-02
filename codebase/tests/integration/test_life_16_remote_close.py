# ruff: noqa: F811  # the `link` fixture is imported from test_mch_01
"""Closing a page or a card of another machine's canvas from this hub (LIFE-16, #12).

Built on the fakes of ``test_mch_01``: a second hub in this process is the canvas of
machine ``rem``; the window is a cookie WebSocket on this hub.
"""

from __future__ import annotations

import httpx
import pytest
from tests.conftest import HubHandle
from tests.integration.test_mch_01_machine_link import (  # noqa: F401
    Link,
    Window,
    link,
    with_session,
)

pytestmark = pytest.mark.integration


def test_life_16_closing_a_remote_page_and_card_reaches_the_remote_hub(
    link: Link, hub: HubHandle
) -> None:
    remote_id, folder = link.session()
    (folder / "two.html").write_text("<p>two</p>")
    shown = httpx.post(
        f"{link.remote.base_url}/api/sessions/{remote_id}/show",
        headers=link.remote.key_headers,
        json={"project": str(link.folder / "proj"), "name": "two.html"},
        timeout=15,
    )
    assert shown.status_code == 200, shown.text
    window = Window(hub)
    window.wait(with_session(remote_id))
    owner = {"Cookie": window.cookie, "Origin": hub.base_url}
    registry = link.remote.app.state.services.registry

    def remote_tabs() -> dict[str, dict]:
        return {t["id"]: t for t in link.remote.on_loop(registry.tabs)}

    body = {"session": remote_id, "page": "page.html", "close": True}
    closed = httpx.post(f"{hub.base_url}/api/home/pages", json=body, headers=owner)
    assert closed.status_code == 200, closed.text
    assert closed.json()["closed"] is True
    assert remote_tabs()[remote_id]["pages"] == ["two.html"]

    card = httpx.post(
        f"{hub.base_url}/api/sessions/{remote_id}/close", json={}, headers=owner
    )
    assert card.status_code == 200, card.text
    assert card.json()["closed"] == ["two.html"]
    assert remote_id not in remote_tabs()
    window.wait(
        lambda m: (
            m["type"] == "tabs" and all(t["id"] != remote_id for t in m["sessions"])
        )
    )

    unhidden = httpx.post(
        f"{hub.base_url}/api/sessions/{remote_id}/unhide", json={}, headers=owner
    )
    assert unhidden.status_code == 200, unhidden.text
    restore = {"session": remote_id, "page": "two.html", "restore": True}
    httpx.post(f"{hub.base_url}/api/home/pages", json=restore, headers=owner)
    assert remote_tabs()[remote_id]["pages"] == ["two.html"]
    window.socket.close()
