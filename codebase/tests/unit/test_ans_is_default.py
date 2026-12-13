"""When an answer is the Ask's default (ANS-07)."""

from __future__ import annotations

import pytest

from agent_canvas.hub.routes.answers import _is_default

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    ("default", "answer", "other", "expected"),
    [
        ("keep", ["keep"], None, True),
        (["a", "b"], ["b", "a"], None, True),
        ("keep", ["change"], None, False),
        ("keep", ["keep"], "something else", False),
        (None, ["keep"], None, False),
        ("Keep the principles", "Keep the principles", None, True),
        ("Keep the principles", "Keep them", None, False),
        (3, 3, None, True),
        (3, 4, None, False),
        ("yes", "yes", None, True),
    ],
)
def test_ans_07_the_default_is_matched_as_the_card_would_send_it(
    default, answer, other, expected  # noqa: ANN001
) -> None:
    assert _is_default(default, answer, other) is expected
