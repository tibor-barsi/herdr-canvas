"""``answers --wait --no-timeout`` waits in slices and reopens a dropped wait (ANS-05)."""

from __future__ import annotations

import json
from typing import Any

import pytest

from agent_canvas import answers
from agent_canvas.output import CliError

pytestmark = pytest.mark.unit


class FakeSocket:
    def __init__(self, reply: dict[str, Any] | Exception) -> None:
        self.reply = reply
        self.sent: list[dict[str, Any]] = []

    def send(self, text: str) -> None:
        self.sent.append(json.loads(text))

    def recv(self, timeout: float) -> str:
        if isinstance(self.reply, Exception):
            raise self.reply
        return json.dumps(self.reply)

    def close(self) -> None:
        pass


class FakeClient:
    """Hands out sockets in order; ``start=False`` opens fail while ``down``."""

    def __init__(self, sockets: list[FakeSocket], down: bool = False) -> None:
        self.sockets, self.down, self.opened = sockets, down, []

    def open_answers_wait(self, session_id: str, *, start: bool = True) -> FakeSocket:
        self.opened.append(start)
        if self.down and not start:
            raise CliError("hub-unreachable", "down")
        return self.sockets.pop(0)


def test_ans_05_a_slice_that_runs_out_starts_the_next_one_silently() -> None:
    timeout = FakeSocket({"status": "timeout", "items": []})
    done = FakeSocket({"status": "answered", "items": [{"id": "q1"}]})
    client = FakeClient([timeout, done])
    result, code = answers.wait_answers_without_limit(client, "s", ["q1"], None)
    assert code == 0 and result["items"] == [{"id": "q1"}]
    assert timeout.sent[0]["timeout"] == answers.SLICE_SECONDS == 43_200


def test_ans_05_a_lost_hub_is_retried_then_started_through_the_normal_open(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(answers, "reconnect", lambda open_socket: open_socket())
    lost = FakeSocket(TimeoutError())  # the hub went silent: hub-unreachable
    done = FakeSocket({"status": "answered", "items": []})
    client = FakeClient([lost, done], down=True)
    _, code = answers.wait_answers_without_limit(client, "s", [], None)
    assert code == 0
    assert client.opened == [True, False, True]
