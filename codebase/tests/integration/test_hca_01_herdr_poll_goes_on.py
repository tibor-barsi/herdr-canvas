"""The hub's Herdr poll goes on after a failed poll (HCA, the 30 s Herdr-row waits)."""

from __future__ import annotations

import logging

import pytest

pytestmark = pytest.mark.integration


def test_hca_01_a_failing_poll_is_logged_once_and_the_next_poll_publishes(
    hub, caplog: pytest.LogCaptureFixture
) -> None:  # noqa: ANN001
    services = hub.app.state.services
    failures = [RuntimeError("dictionary changed size during iteration")] * 3
    published = []

    def poll() -> bool:
        if failures:
            raise failures.pop()
        return True

    publish = services.state.channel.publish
    services.state.channel.publish = lambda name: (
        published.append(name) or publish(name)
    )
    with caplog.at_level(logging.ERROR):
        services.herdr_app.poll = poll
        hub.wait_for(lambda: "herdr" in published, timeout=10)
    logged = [r for r in caplog.records if "dictionary changed size" in r.getMessage()]
    assert not failures and len(logged) == 1, caplog.text
