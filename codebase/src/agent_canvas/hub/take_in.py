"""
Take the pages of other machines' pools into this hub's pool (POOL-12).

A folder sync brings the pools of the owner's other machines into the project,
each beside this hub's own (``pool-TAG``). :func:`take_in` copies what is new
there into the own pool: a page this pool lacks comes with its record, versions,
comments and answers; of a page both hold, the copy changed last is shown and
the other one is kept as a saved version; comments and answers made elsewhere
are added. Another machine's pool is only ever read.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import TYPE_CHECKING, Any

from agent_canvas.files_safe import ANSWERS_DIR, COMMENTS_DIR, write_safely
from agent_canvas.hub import clock, comments, migrate
from agent_canvas.hub.registry import is_project_id, pool_id, pool_key
from agent_canvas.hub.watcher import PageHistory
from agent_canvas.paths import make_private_dirs

if TYPE_CHECKING:
    from agent_canvas.hub.registry import SessionRegistry

LOG_NAME = ".taken-in.json"
LOG_SCHEMA = "agent-canvas/taken-in@1"
_POOL = re.compile(r"pool-[0-9a-f]{8}")
_STAMP = re.compile(r"\d{4}-\d\d-\d\dT[\d:.]+Z")
_ERRORS = (OSError, ValueError, KeyError, TypeError)
# What each other pool looked like when it was last read, by (own, other) folder.
_read: dict[tuple[str, str], tuple[Any, ...]] = {}


def take_in(registry: SessionRegistry, project_key: str) -> dict[str, list[str]]:
    """
    Take in what the other pools of one project hold and this hub's pool lacks.

    Parameters
    ----------
    registry : SessionRegistry
        The hub's sessions. A hub that follows another one's pools takes nothing.
    project_key : str
        The project key (``registry.pool_key`` of a session's project).

    Returns
    -------
    dict[str, list[str]]
        ``pages``: the pages added or replaced; ``feedback``: the pages that got
        comments or answers. A pool that cannot be read is skipped, never raised.
    """
    done: dict[str, list[str]] = {"pages": [], "feedback": []}
    if registry.follow_file is not None:
        return done
    own = registry.pool_folder(project_key)
    for other in _others(own):
        try:
            signature = _signature(other)
            if _read.get((str(own), str(other))) == signature:
                continue
            _take_pool(registry, project_key, own, other, done)
            _read[(str(own), str(other))] = signature
        except _ERRORS as error:
            print(
                f"agent-canvas: the pages of {other} were not taken in: {error!r}",
                file=sys.stderr,
            )
    return {key: sorted(set(names)) for key, names in done.items()}


def take_in_session(registry: SessionRegistry, session_id: str) -> dict[str, list[str]]:
    """Take in the other pools of a session's project; an unknown session has none."""
    project = registry.project_of(session_id)
    if project is None or is_project_id(session_id):
        return {"pages": [], "feedback": []}
    return take_in(registry, pool_key(project))


def take_in_at_start(registry: SessionRegistry) -> None:
    """Take in the other pools of every project of the hub's sessions."""
    keys = {
        pool_key(m["project"])
        for m in registry.list(True, None)
        if not is_project_id(m["id"])
    }
    for key in sorted(keys):
        done = take_in(registry, key)
        if done["pages"] or done["feedback"]:
            print(
                f"agent-canvas: took in {len(done['pages'])} pages of {key} from "
                f"other machines' pools; {len(done['feedback'])} pages got "
                "comments or answers",
                file=sys.stderr,
            )


def _others(own: Path) -> list[Path]:
    """Return the pools of other hubs beside ``own``: real folders, never links."""
    try:
        found = sorted(own.parent.iterdir())
    except OSError:
        return []
    return [
        p
        for p in found
        if _POOL.fullmatch(p.name)
        and p.name != own.name
        and p.is_dir()
        and not p.is_symlink()
    ]


def _signature(pool: Path) -> tuple[Any, ...]:
    """Return names, sizes and times of the files a take-in reads in ``pool``."""
    rows = []
    for folder in (pool, pool / COMMENTS_DIR, pool / ANSWERS_DIR):
        if not folder.is_dir() or folder.is_symlink():
            continue
        for path in sorted(folder.iterdir()):
            if path.is_file():
                stat = path.stat()
                rows.append((folder.name, path.name, stat.st_size, stat.st_mtime_ns))
    return tuple(rows)


def _take_pool(
    registry: SessionRegistry,
    project_key: str,
    own: Path,
    other: Path,
    done: dict[str, list[str]],
) -> None:
    """Take in one other pool, page by page; a page that fails is skipped."""
    settings = migrate._settings(other)
    for page in migrate._pages(other, settings["pages"]):
        try:
            entry = settings["page_meta"].get(page) or {}
            if _take_page(registry, project_key, own, other, page, entry):
                done["pages"].append(page)
            elif (own / page).is_file() and _take_feedback(own, other, page):
                done["feedback"].append(page)
        except _ERRORS as error:
            print(
                f"agent-canvas: {page} of {other} was not taken in: {error!r}",
                file=sys.stderr,
            )


def _take_page(
    registry: SessionRegistry,
    project_key: str,
    own: Path,
    other: Path,
    page: str,
    entry: Mapping[str, Any],
) -> bool:
    """Add or replace one page from another pool; True when the own page changed."""
    data = (other / page).read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    key = f"{other.name}/{page}"
    meta = registry.get(pool_id(registry.pool_tag, project_key))
    mine = dict(meta.page_meta.get(page) or {}) if meta else {}
    if not (own / page).is_file() and not mine:
        if _log(own)["pages"].get(key) == digest or _stem_taken(own, meta, page):
            return False
        return _add(registry, project_key, own, other, page, entry, data)
    if not (own / page).is_file() or _log(own)["pages"].get(key) == digest:
        return False
    current = (own / page).read_bytes()
    history = PageHistory(own)
    known = [history.read(page, number) for number, _ in history.versions(page)]
    newer = _changed_at(entry, other / page, digest) > _changed_at(
        mine, own / page, hashlib.sha256(current).hexdigest()
    )
    if data != current and data not in known:
        if newer:
            _replace(registry, project_key, own, other, page, entry, data)
        else:  # ours stays the page; theirs is kept, and the newest saved is ours
            history.save(page, data)
            history.save(page, current)
    _note(own, "pages", key, digest)
    return data != current and data not in known and newer


def _add(
    registry: SessionRegistry,
    project_key: str,
    own: Path,
    other: Path,
    page: str,
    entry: Mapping[str, Any],
    data: bytes,
) -> bool:
    """Copy a page this pool lacks, with all that belongs to it, and record it."""
    items = migrate._items(other, page, None, data)
    pool = registry.pool_session(project_key)
    outcome = migrate._take({"items": items}, own)
    if isinstance(outcome, tuple):  # a file of it differs from one held here
        print(
            f"agent-canvas: {page} of {other} stays there: {outcome[0]} differs "
            f"from the file in {own}",
            file=sys.stderr,
        )
        return False
    registry.record_taken_in(pool["id"], page, _record(entry, other, outcome))
    _note(own, "pages", f"{other.name}/{page}", outcome)
    document = _load_json(other / COMMENTS_DIR / f"{page}.json", {"comments": []})
    for comment in document["comments"]:
        _note(own, "comments", f"{other.name}/{page}", comment["id"])
    return True


def _replace(
    registry: SessionRegistry,
    project_key: str,
    own: Path,
    other: Path,
    page: str,
    entry: Mapping[str, Any],
    data: bytes,
) -> None:
    """Put a newer copy in the place of the own page, which stays a saved version."""
    PageHistory(own).save(page, (own / page).read_bytes())
    text = data.decode("utf-8", "replace")
    for path in [*migrate._named_files(other, text), other / page]:
        target = own / path.relative_to(other)
        make_private_dirs(target.parent)
        write_safely(target, path.read_bytes())
        stat = path.stat()
        os.utime(target, ns=(stat.st_atime_ns, stat.st_mtime_ns))
    digest = hashlib.sha256(data).hexdigest()
    pool = pool_id(registry.pool_tag, project_key)
    registry.record_taken_in(pool, page, _record(entry, other, digest))
    _take_feedback(own, other, page)


def _record(entry: Mapping[str, Any], other: Path, digest: str) -> dict[str, Any]:
    """Return the page record of a copy taken from ``other``, naming where from."""
    record: dict[str, Any] = {**entry, "digest": digest}
    for key in ("created_by", "updated_by"):
        if record.get(key):
            record[key] = {"from": other.name, **record[key]}
    return record


def _changed_at(entry: Mapping[str, Any], path: Path, digest: str) -> float:
    """Return when a page got its content: the record's time, else the file's."""
    who = entry.get("updated_by") or entry.get("created_by")
    if who and entry.get("digest") == digest:
        return clock.seconds_of(who["time"])
    return path.stat().st_mtime


def _stem_taken(own: Path, meta: Any, page: str) -> bool:
    """Tell whether another page of the own pool has this page's stem (VIEW-11)."""
    names = [*(meta.pages if meta else []), *migrate._pool_pages(own)]
    return any(n != page and Path(n).stem == Path(page).stem for n in names)


def _take_feedback(own: Path, other: Path, page: str) -> bool:
    """Add the comments and answers another pool has of a page both hold."""
    changed = _take_answers(own, other, page)
    theirs = _load_json(other / COMMENTS_DIR / f"{page}.json", None)
    if theirs is None:
        return changed
    key = f"{other.name}/{page}"
    with comments._lock:
        mine = comments.load(own, page)
        before = json.dumps(mine)
        held = {c["id"]: c for c in mine["comments"]}
        seen = set(_log(own)["comments"].get(key, []))
        for theirs_one in theirs["comments"]:
            ours = held.get(theirs_one["id"])
            if ours is not None:
                if _latest(theirs_one) > _latest(ours):  # their later state of it
                    ours.update(
                        {**theirs_one, "n": ours["n"], "picture": ours["picture"]}
                    )
            elif (
                theirs_one["id"] not in seen
                and len(mine["comments"]) < comments.MAX_COMMENTS
            ):
                mine["comments"].append(_numbered(own, other, page, theirs_one, mine))
            _note(own, "comments", key, theirs_one["id"])
        if json.dumps(mine) != before:
            comments._save(own, page, mine)
            changed = True
    return changed


def _numbered(
    own: Path, other: Path, page: str, comment: Mapping[str, Any], mine: dict[str, Any]
) -> dict[str, Any]:
    """Return another pool's comment under this pool's next number, picture copied."""
    number = mine["next"]
    mine["next"] = number + 1
    picture = None
    theirs = f"{COMMENTS_DIR}/{page}.{comment['n']}.png"  # never another path
    if comment.get("picture") == theirs and migrate._plain_file(other / theirs):
        picture = f"{COMMENTS_DIR}/{page}.{number}.png"
        make_private_dirs(own / COMMENTS_DIR)
        write_safely(own / picture, (other / theirs).read_bytes())
    return {**comment, "n": number, "picture": picture}


def _take_answers(own: Path, other: Path, page: str) -> bool:
    """Take the answers another pool has and this one lacks or has an older one of."""
    theirs = _load_json(other / ANSWERS_DIR / f"{page}.json", None)
    if theirs is None:
        return False
    path = own / ANSWERS_DIR / f"{page}.json"
    mine = _load_json(path, {**theirs, "items": {}})
    changed = False
    for item, entry in theirs["items"].items():
        held = mine["items"].get(item)
        if held is None or _latest(entry) > _latest(held):
            mine["items"][item] = entry
            changed = True
    if changed:
        make_private_dirs(path.parent)
        write_safely(path, json.dumps(mine, indent=2) + "\n")
    return changed


def _latest(value: Any) -> float:
    """Return the newest time stamp found anywhere in a stored record (0 if none)."""
    if isinstance(value, str):
        return clock.seconds_of(value) if _STAMP.fullmatch(value) else 0.0
    if isinstance(value, Mapping):
        value = list(value.values())
    if isinstance(value, list):
        return max((_latest(v) for v in value), default=0.0)
    return 0.0


def _load_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text())
    except FileNotFoundError:
        return default


def _log(own: Path) -> dict[str, Any]:
    """Return what was dealt with before: page digests and comment ids per source."""
    log = _load_json(own / LOG_NAME, {})
    return {"schema": LOG_SCHEMA, "pages": {}, "comments": {}, **log}


def _note(own: Path, kind: str, key: str, value: str) -> None:
    """Record a page digest or a comment id as dealt with; written only if new."""
    log = _log(own)
    if kind == "pages" and log["pages"].get(key) != value:
        log["pages"][key] = value
    elif kind == "comments" and value not in log["comments"].get(key, []):
        log["comments"][key] = sorted([*log["comments"].get(key, []), value])
    else:
        return
    write_safely(own / LOG_NAME, json.dumps(log, indent=2) + "\n")
