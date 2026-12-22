"""The agent guideline text shared by ``agent-canvas guide`` and the plugin skill.

The text is ``guide/core.md`` (the always-on core, also given by the SessionStart
hook and the MCP server instructions) followed by ``guide/guideline.md``; the
block reference ``guide/blocks.md`` is printed by ``agent-canvas guide blocks``;
``guide blocks scene`` adds the full 3D view of ``guide/scene.md``.
``scripts/build_plugin.py`` writes the skill: the front matter and a short pointer
to ``agent-canvas guide``, because Claude Code keeps its own copy of the plugin
and a copy of the guide would go stale. A test checks that the generated skill
has not drifted (CLI-13, AGI-09, AGI-12, AGI-15).
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from importlib import resources

SKILL_NAME = "agent-canvas"
SKILL_DESCRIPTION = (
    "Put questions, decisions, approvals and hand-run checklists to the owner on "
    "the agent-canvas window, and show plots, options, geometry, run status and "
    "documents to comment on; the owner answers by clicking, commenting and "
    "typing, and it comes back to you as feedback. Use it when the owner says "
    '"on the canvas", "let me pick", "let me choose", "so I can comment" or "ask '
    'me", when something should be seen to be judged (a picture, a comparison, '
    "a document), when there are several questions, or when a question can wait "
    "for the owner to answer later; not for one-sentence answers, which stay in "
    "the terminal."
)


def _read(name: str) -> str:
    """Return a guide source file as text."""
    return (resources.files("agent_canvas") / "guide" / name).read_text("utf-8")


def core_text() -> str:
    """
    Return the always-on core (AGI-09).

    Returns
    -------
    str
        Markdown without a trailing newline.
    """
    return _read("core.md").strip()


def guide_text() -> str:
    """
    Return the guideline: the core followed by the instructions.

    Returns
    -------
    str
        Markdown ending with one newline.
    """
    return core_text() + "\n\n" + _read("guideline.md").strip() + "\n"


def blocks_text() -> str:
    """
    Return the block reference printed by ``agent-canvas guide blocks`` (AGI-12).

    Returns
    -------
    str
        Markdown ending with one newline.
    """
    return _read("blocks.md").strip() + "\n"


SKILL_POINTER = """\
The short rules are already in the session-start context. Before you build or
change a page, run `agent-canvas guide` and follow it: the loop from draft to
published page, which card fits which need, how to wait for answers and how to
handle comments.

The page elements are listed by `agent-canvas guide blocks`; show the ones you
need in full with `agent-canvas guide blocks NAME...`.

This text comes from the installed tool, so it is always current.
"""


def _block_sections() -> tuple[str, dict[str, str]]:
    """Return the preamble of ``blocks.md`` and its sections by name."""
    preamble, *sections = re.split(r"^(?=## )", _read("blocks.md"), flags=re.M)
    named = {}
    for section in sections:
        heading = section.split("\n", 1)[0]
        named[re.sub(r"^## |`", "", heading).replace("Design kit", "kit")] = section
    return preamble.strip(), named


def blocks_index_text() -> str:
    """
    Return the block reference without the sections: preamble and an index.

    Returns
    -------
    str
        Markdown ending with one newline: the preamble, one line per element
        (name and one-sentence summary) and how to get the details.
    """
    preamble, sections = _block_sections()
    lines = []
    for name, section in sections.items():
        summary = section.split("\n\n", 1)[1].split("\n\n", 1)[0]
        lines.append(f"- `{name}`: {' '.join(summary.split())}")
    how = (
        "Details of an element: `agent-canvas guide blocks NAME [NAME...]` "
        "(`ask` or `canvas-ask`; `kit` for the design kit); everything: "
        "`agent-canvas guide blocks --all`."
    )
    return "\n\n".join([preamble, "## Elements", "\n".join(lines), how]) + "\n"


def blocks_sections_text(names: Sequence[str]) -> str:
    """
    Return the preamble and the named sections of the block reference.

    Parameters
    ----------
    names : Sequence[str]
        Element names; ``ask`` and ``canvas-ask`` both match, ``kit`` is the
        design kit.

    Returns
    -------
    str
        Markdown ending with one newline.

    Raises
    ------
    ValueError
        When a name matches no section; the message lists the valid names.
    """
    preamble, sections = _block_sections()
    chosen = []
    for name in names:
        key = name if name in sections else f"canvas-{name}"
        if key not in sections:
            valid = ", ".join(n.removeprefix("canvas-") for n in sections)
            raise ValueError(f"Unknown block {name!r}. Valid names: {valid}.")
        text = sections[key]
        if key == "canvas-scene":  # its full view has a text of its own
            text = text.strip() + "\n\n" + _read("scene.md")
        if text not in chosen:
            chosen.append(text)
    return "\n\n".join([preamble, *(s.strip() for s in chosen)]) + "\n"


def skill_text() -> str:
    """
    Return the content of ``plugin/skills/agent-canvas/SKILL.md``.

    Returns
    -------
    str
        The skill front matter followed by a short pointer to
        ``agent-canvas guide`` (not the guide itself, AGI-15).
    """
    front = f"---\nname: {SKILL_NAME}\ndescription: {SKILL_DESCRIPTION}\n---\n\n"
    return front + SKILL_POINTER
