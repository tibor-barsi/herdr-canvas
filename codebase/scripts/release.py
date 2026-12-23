"""Give herdr-canvas a new version number, or print the notes of a version.

Usage (from ``codebase/``)::

    uv run python scripts/release.py 0.5.0          # number the unreleased changes
    uv run python scripts/release.py --notes 0.5.0  # text for the GitHub release

The first form writes the number into every file that holds it and turns the
"Unreleased" part of ``CHANGELOG.md`` into the part of that version, dated today.
It commits, tags and publishes nothing; ``AGENTS.md`` has the steps after it.
"""

from __future__ import annotations

import argparse
import re
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
# Every file that holds the version number, with the text around the number.
PLACES = {
    "codebase/pyproject.toml": r'(?m)^(version = ")([^"]+)(")',
    "codebase/src/agent_canvas/__init__.py": r'(__version__ = ")([^"]+)(")',
    "codebase/uv.lock": r'(name = "agent-canvas"\nversion = ")([^"]+)(")',
    "plugin/.claude-plugin/plugin.json": r'("version": ")([^"]+)(")',
}


def versions(root: Path) -> dict[str, str]:
    """Return the version number each file of ``PLACES`` holds."""
    return {
        name: re.search(pattern, (root / name).read_text(encoding="utf-8"))[2]
        for name, pattern in PLACES.items()
    }


def parts(root: Path) -> dict[str, tuple[str, str]]:
    """Return the parts of the changelog, newest first: name -> (date, text)."""
    text = (root / "CHANGELOG.md").read_text(encoding="utf-8")
    pieces = re.split(r"(?m)^## (\S+)(?: - (\S+))?\n", text)[1:]
    return {
        name: (day or "", body.strip())
        for name, day, body in zip(pieces[::3], pieces[1::3], pieces[2::3])
    }


def notes(root: Path, version: str) -> str:
    """Return the changes of ``version`` with each paragraph and point on one line.

    A GitHub release page shows every line end of its text as a line break.
    """
    if version not in parts(root):
        raise SystemExit(f"CHANGELOG.md has no part {version}")
    return re.sub(r"(?<!\n)\n *(?=[^\s-])", " ", parts(root)[version][1])


def number(version: str) -> tuple[int, ...]:
    """Return ``1.2.3`` as numbers, so that 0.10.0 is newer than 0.9.0."""
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise SystemExit(f"{version}: a version looks like 0.5.0")
    return tuple(int(n) for n in version.split("."))


def prepare(root: Path, version: str, today: str) -> None:
    """Write ``version`` into every place and date the unreleased changes."""
    old = versions(root)["codebase/pyproject.toml"]
    if number(version) <= number(old):
        raise SystemExit(f"{version} is not newer than {old}")
    if not parts(root).get("Unreleased", ("", ""))[1]:
        raise SystemExit("CHANGELOG.md has nothing under Unreleased")
    for name, pattern in PLACES.items():
        path = root / name
        text = path.read_text(encoding="utf-8")
        text = re.sub(pattern, rf"\g<1>{version}\g<3>", text, count=1)
        path.write_text(text, encoding="utf-8")
    log = root / "CHANGELOG.md"
    text = log.read_text(encoding="utf-8")
    heading = f"## Unreleased\n\n## {version} - {today}\n"
    log.write_text(text.replace("## Unreleased\n", heading, 1), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("version")
    parser.add_argument("--notes", action="store_true", help="print its changes")
    args = parser.parse_args()
    if args.notes:
        print(notes(ROOT, args.version))
        return
    prepare(ROOT, args.version, date.today().isoformat())
    print(f"herdr-canvas is now {args.version}")


if __name__ == "__main__":
    main()
