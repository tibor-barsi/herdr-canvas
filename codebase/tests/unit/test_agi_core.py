"""Always-on core, MCP instructions, shorter skill, `guide blocks` (AGI-09..14)."""

from __future__ import annotations

import asyncio
import json
import re
from pathlib import Path

import pytest
from mcp import Client

from agent_canvas.cli import main
from agent_canvas.guide_text import _read, blocks_text, core_text, guide_text
from agent_canvas.hooks import closing_lines, format_events
from agent_canvas.hub.routes.sessions import _next_step
from agent_canvas.mcp_server import (
    INSTRUCTIONS,
    INSTRUCTIONS_CORE_FROM_HOOK,
    create_server,
)
from helpers import PLUGIN_DIR

pytestmark = pytest.mark.unit

SKILL = PLUGIN_DIR / "skills" / "agent-canvas" / "SKILL.md"
CORE_CAP = 1450
MCP_CAP = 4096
SKILL_WORD_CAP = 150


def skill_body() -> str:
    return SKILL.read_text().split("\n---\n", 1)[1].lstrip("\n")


def loop_section() -> str:
    return guide_text().split("## The loop, worked through", 1)[1].split("\n## ", 1)[0]


def test_agi_23_the_next_step_gives_the_address_unless_a_window_showed_the_page(
    tmp_path: Path,
) -> None:
    page = tmp_path / "infill.html"
    page.write_text("<title>Infill</title>")
    shown = _next_step("infill.html", page, None, True, "http://x/y")
    assert shown.startswith('Tell the owner the page "Infill" is on the canvas.')
    assert "http://x/y" not in shown
    text = _next_step("infill.html", page, None, False, "http://x/y")
    assert text.startswith('No window showed the page "Infill"')
    assert "Give the owner this address: http://x/y" in text
    assert "cannot be given at that address" in text and "canvas window" in text
    assert "Tell the owner" not in text and "answers --wait" in text


def test_agi_23_a_connected_window_that_has_not_shown_the_page_gets_no_address(
    tmp_path: Path,
) -> None:
    page = tmp_path / "infill.html"
    page.write_text("<title>Infill</title>")
    text = _next_step("infill.html", page, None, "pending", "http://x/y")
    assert "http://x/y" not in text and "Give the owner" not in text
    assert "has not shown the page" in text and "session's card" in text
    assert 'Tell the owner the page title "Infill"' in text
    assert "answers --wait" in text


def test_agi_24_the_guide_says_how_to_show_a_pdf_for_review() -> None:
    text = " ".join(guide_text().split())
    assert "agent-canvas show FILE.pdf --copy ABS_PATH" in text
    assert "run again after each rebuild" in text
    assert "never wrap a PDF in an HTML page" in text


def test_agi_09_the_core_is_one_file_under_the_cap() -> None:
    core = core_text()
    assert core == _read("core.md").strip()
    assert len(core) <= CORE_CAP, len(core)


def test_agi_09_the_core_names_cards_loop_and_where_answers_come_from() -> None:
    core = " ".join(core_text().split())
    for phrase in (
        "`canvas-ask`", "`canvas-do`", "`canvas-report`", "`canvas-decision`",
        "`canvas-alert`", "agent-canvas look NAME --draft",
        "agent-canvas show NAME --publish", "tell the owner the page title",
        "agent-canvas answers --wait --no-timeout", "owner's next message", "`pending`",
        "agent-canvas guide blocks",
    ):  # fmt: skip
        assert phrase in core, phrase


def test_agi_09_the_guide_starts_with_the_core() -> None:
    assert guide_text().startswith(core_text() + "\n\n")


def test_agi_11_the_mcp_instructions_carry_the_core_under_the_cap() -> None:
    async def received() -> str | None:
        async with Client(create_server()) as client:
            return client.instructions

    text = asyncio.run(received())
    assert text == INSTRUCTIONS
    assert text.endswith(core_text())
    assert "session_start" in text and "`session`" in text
    assert len(text) <= MCP_CAP, len(text)


def test_agi_16_the_plugin_server_leaves_the_core_to_the_session_start_hook(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def received() -> str | None:
        async with Client(create_server()) as client:
            return client.instructions

    monkeypatch.setenv("AGENT_CANVAS_CORE_FROM_HOOK", "1")
    text = asyncio.run(received())
    assert text == INSTRUCTIONS_CORE_FROM_HOOK
    assert core_text() not in text and "SessionStart context" in text
    assert "commands below" not in text and "session_start" not in text
    monkeypatch.delenv("AGENT_CANVAS_CORE_FROM_HOOK")
    assert asyncio.run(received()) == INSTRUCTIONS


def test_agi_16_the_plugin_config_sets_the_variable() -> None:
    server = json.loads((PLUGIN_DIR / ".mcp.json").read_text())["mcpServers"]
    assert server["agent-canvas"]["env"] == {"AGENT_CANVAS_CORE_FROM_HOOK": "1"}


def test_agi_12_guide_blocks_prints_the_block_reference(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main(["guide", "blocks", "--all"]) == 0
    text = capsys.readouterr().out
    assert text == blocks_text()
    assert text.startswith("# Blocks")
    for tag in ("canvas-ask", "canvas-choices", "canvas-plot", "canvas-model"):
        assert f"## `{tag}`" in text, tag
    assert "Kit classes:" in text


def blocks_output(capsys: pytest.CaptureFixture[str], *args: str) -> tuple[int, str]:
    code = main(["guide", "blocks", *args])
    return code, capsys.readouterr().out


def test_agi_17_guide_blocks_prints_the_preamble_and_an_index(
    capsys: pytest.CaptureFixture[str],
) -> None:
    code, text = blocks_output(capsys)
    full = blocks_text()
    assert code == 0 and len(text) < len(full) / 3
    assert text.startswith(full.split("\n## ", 1)[0].strip())
    assert "## `canvas-" not in text
    lines = [line for line in text.splitlines() if line.startswith("- `")]
    names = re.findall(r"^## `?(canvas-[a-z]+|Design kit)`?$", full, re.M)
    assert len(lines) == len(names) == 23
    for line in lines:  # name, then a summary sentence
        assert re.fullmatch(r"- `[a-z-]+`: [A-Z][^\n]+\.", line), line
    assert "- `canvas-ask`: One question" in text and "- `kit`: " in text
    assert "`agent-canvas guide blocks NAME [NAME...]`" in text.splitlines()[-1]


def test_agi_17_guide_blocks_with_names_prints_the_preamble_and_those_sections(
    capsys: pytest.CaptureFixture[str],
) -> None:
    code, text = blocks_output(capsys, "ask", "kit")
    assert code == 0
    assert text.startswith("# Blocks")
    assert text.count("\n## ") == 2
    assert "## `canvas-ask`" in text and "## Design kit" in text
    assert "## `canvas-plot`" not in text and "Kit classes:" in text
    again = blocks_output(capsys, "canvas-ask", "ask")
    assert again[1].count("## `canvas-ask`") == 1


def test_agi_17_the_scene_section_brings_the_full_view(
    capsys: pytest.CaptureFixture[str],
) -> None:
    code, text = blocks_output(capsys, "scene")
    assert code == 0 and text.count("\n## ") == 1
    assert text.count("### The full 3D view") == 1
    assert "full 3D view" not in blocks_output(capsys, "model")[1]


def test_agi_17_an_unknown_block_name_is_a_usage_error_listing_the_valid_ones(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main(["guide", "blocks", "ask", "nope"]) == 2
    captured = capsys.readouterr()
    out = captured.out + captured.err
    assert "usage" in out and "'nope'" in out
    assert "ask, decision" in out and "kit" in out


def test_agi_17_all_and_names_do_not_combine(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main(["guide", "blocks", "--all", "ask"]) == 2


def test_agi_12_guide_without_a_topic_is_the_guide_without_the_blocks(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main(["guide"]) == 0
    text = capsys.readouterr().out
    assert text == guide_text()
    assert "## `canvas-" not in text
    assert "`agent-canvas guide blocks`" in text


def test_agi_13_the_guide_is_core_loop_cards_reference_in_that_order() -> None:
    body = guide_text()
    headings = re.findall(r"^## (.+)$", body, re.M)
    assert headings[:2] == ["The loop, worked through", "Which card for which need"]
    assert len(headings) > 2  # the reference follows


def test_agi_15_the_skill_is_a_short_pointer_to_the_guide_commands() -> None:
    words = len(skill_body().split())
    assert words <= SKILL_WORD_CAP, words
    body = " ".join(skill_body().split())
    for phrase in (
        "session-start context", "run `agent-canvas guide`",
        "`agent-canvas guide blocks`", "`agent-canvas guide blocks NAME...`",
        "installed tool", "always current",
    ):  # fmt: skip
        assert phrase in body, phrase
    assert core_text() not in skill_body()
    assert "## The loop" not in body


def test_agi_14_the_example_has_draft_look_publish_and_the_answer() -> None:
    loop = " ".join(loop_section().split())
    for phrase in (
        "infill.TAG.draft.html", "agent-canvas look infill --draft", '"png":',
        '"audit": {"findings"', "agent-canvas show infill --publish", '"next":',
        "agent-canvas answers --wait --no-timeout", '"state": "answered"',
        "owner's next message",
    ):  # fmt: skip
        assert phrase in loop, phrase


def test_agi_14_the_example_ask_is_a_valid_canvas_ask_config() -> None:
    html = loop_section().split("```html", 1)[1].split("```", 1)[0]
    assert "<title>" in html and '<canvas-ask data-canvas-id="q-infill">' in html
    config = json.loads(html.split('"application/json">', 1)[1].split("</script>")[0])
    assert set(config) <= {"question", "context", "options", "recommended", "default"}
    assert config["recommended"] in config["options"]


def test_agi_14_the_example_quotes_the_real_next_line_and_hook_text(
    tmp_path: Path,
) -> None:
    page = tmp_path / "infill.html"
    page.write_text("<title>Infill for the bracket</title>")
    quoted = 'Tell the owner the page "Infill for the bracket" is on the canvas.'
    assert _next_step("infill.html", page, None).startswith(quoted)
    assert quoted.replace('"', '\\"') in " ".join(loop_section().split())

    event = {
        "kind": "answer",
        "page": "infill.html",
        "target": {"canvas_id": "q-infill"},
        "value": {
            "question": "Which infill do we print the bracket with?",
            "form": "one",
            "answer": ["gyroid"],
            "other": None,
            "note": "fine, go on",
            "replaces": None,
        },
    }
    told = "\n".join([format_events([event]), *closing_lines([event], 0)])
    assert f"```text\n{told}\n```" in loop_section()
