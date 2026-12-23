"""REL-01: one version number everywhere, and a changelog part for each version."""

from __future__ import annotations

import importlib.util
import shutil
from pathlib import Path

import pytest

pytestmark = pytest.mark.unit

REPO = Path(__file__).resolve().parents[3]
SPEC = importlib.util.spec_from_file_location(
    "release", REPO / "codebase/scripts/release.py"
)
release = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(release)


@pytest.fixture
def copy(tmp_path: Path) -> Path:
    """Copy the files that hold the version, with one unreleased change."""
    for name in release.PLACES:
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(REPO / name, tmp_path / name)
    (tmp_path / "CHANGELOG.md").write_text(
        "# Changes\n\n## Unreleased\n\n- A change.\n\n## 0.0.1 - 2026-01-01\n\nOld.\n"
    )
    return tmp_path


def test_rel_01_every_file_holds_the_newest_changelog_version() -> None:
    newest = [name for name in release.parts(REPO) if name != "Unreleased"][0]
    assert set(release.versions(REPO).values()) == {newest}


def test_rel_01_a_release_numbers_every_file_and_dates_the_changes(copy) -> None:
    before = {name: (copy / name).read_text() for name in release.PLACES}
    old = release.versions(copy)["codebase/pyproject.toml"]
    release.prepare(copy, "99.0.0", "2026-12-23")
    assert set(release.versions(copy).values()) == {"99.0.0"}
    for name, text in before.items():  # nothing but the one number changed
        assert (copy / name).read_text().replace("99.0.0", old, 1) == text, name
    parts = release.parts(copy)
    assert list(parts) == ["Unreleased", "99.0.0", "0.0.1"]
    assert parts["Unreleased"] == ("", "")
    assert parts["99.0.0"] == ("2026-12-23", "- A change.")


@pytest.mark.parametrize("version", ["0.0.9", "0.5", "v99.0.0"])
def test_rel_01_a_version_that_is_not_newer_is_refused(copy, version) -> None:
    before = release.versions(copy)
    with pytest.raises(SystemExit):
        release.prepare(copy, version, "2026-12-23")
    assert release.versions(copy) == before


def test_rel_01_a_release_without_changes_is_refused(copy) -> None:
    release.prepare(copy, "99.0.0", "2026-12-23")
    with pytest.raises(SystemExit, match="nothing under Unreleased"):
        release.prepare(copy, "99.0.1", "2026-12-23")


def test_rel_01_the_notes_have_no_line_end_inside_a_sentence(copy) -> None:
    (copy / "CHANGELOG.md").write_text(
        "# Changes\n\n## 1.0.0 - 2026-01-01\n\nNew:\n\n- One\n  two.\n- Three.\n\n"
        "Before you\nupgrade.\n\n## 0.9.0 - 2025-01-01\n\nOld.\n"
    )
    assert release.notes(copy, "1.0.0") == (
        "New:\n\n- One two.\n- Three.\n\nBefore you upgrade."
    )
    with pytest.raises(SystemExit, match="no part 2.0.0"):
        release.notes(copy, "2.0.0")
