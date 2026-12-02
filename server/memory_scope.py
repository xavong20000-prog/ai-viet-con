"""Shared office memory and each person's own notes.

AI Viet Con is shared by four people over one "brain". Before this module everything in `memory/` was one pile, so
a staff member's private note was read back to a colleague. Now the brain has two kinds of memory:

- SHARED (the whole office): every file under `memory/` except `memory/people/`. Everyone reads it, the AI writes
  office facts here.
- PERSONAL: `memory/people/<username>/...` (one folder per staff account, created on demand). Only that person
  and the admin read it. The AI keeps what a person tells it about themself there, in a staff member's chat.

The admin (owner) is not restricted: the viewer "" sees every file, as before. A staff viewer sees the shared
memory plus their own folder, nothing of a colleague's.

What this does and does not do (said plainly on the Settings card): it decides what the memory index, the memory
search tool, the Files and Brain pages and the prompt show to each person. It cannot sandbox the AI engine itself:
an engine that has a shell can still open any file in the brain. For that, give each person their own brain.

Pure functions, no I/O except `ensure_person_dir`.
"""
from __future__ import annotations

import posixpath
import re
from pathlib import Path

PEOPLE = "people"
_SAFE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{1,31}$")


def _norm_user(user) -> str:
    return str(user or "").strip().casefold()


def _parts(rel) -> list:
    """Path parts of a brain-relative path with '.', '..' and empty parts resolved and case folded (Windows is
    case-blind), so `memory/people/lan/../minh/x.md` reads as minh's file."""
    raw = posixpath.normpath(str(rel or "").replace("\\", "/"))
    return [p.casefold() for p in raw.split("/") if p and p != "."]


def owner_of_path(rel) -> str:
    """The person a brain-relative path belongs to ("" = shared). `memory/people/<user>/x.md` -> "<user>".

    `memory/people` itself (the folder that holds every person's folder) has no single owner: it returns "*", which
    only the admin may open. Matches at any depth, so an absolute or `brains/<name>/...` path works too."""
    parts = _parts(rel)
    for i in range(len(parts) - 1):
        if parts[i] == "memory" and parts[i + 1] == PEOPLE:
            return parts[i + 2] if i + 2 < len(parts) else "*"
    return ""


def visible(rel, viewer) -> bool:
    """May `viewer` ("" = admin, else a staff username) see this brain-relative path?"""
    who = _norm_user(viewer)
    if not who:
        return True                 # the admin is not restricted
    owner = owner_of_path(rel)
    return owner == "" or owner == who


def person_dir_name(user) -> str:
    """The folder name for a staff account, or "" when the name could not safely be a folder name."""
    name = str(user or "").strip()
    return name.casefold() if _SAFE_NAME.match(name) else ""


def person_rel(user) -> str:
    """Brain-relative folder of one person's notes: `memory/people/<user>`. "" for an unsafe name."""
    name = person_dir_name(user)
    return f"memory/{PEOPLE}/{name}" if name else ""


def ensure_person_dir(brain_root, user) -> Path | None:
    """Create (if missing) and return that person's folder inside the brain, or None for an unsafe name."""
    rel = person_rel(user)
    if not rel:
        return None
    root = Path(brain_root).resolve()
    # The brain's memory folder may be spelled `Memory` on an old brain: follow what is on disk.
    base = root / "memory"
    if not base.is_dir() and (root / "Memory").is_dir():
        base = root / "Memory"
    folder = (base / PEOPLE / person_dir_name(user)).resolve()
    try:
        folder.relative_to(root)
    except ValueError:
        return None
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def prompt_block(user, display_name: str = "", index_text: str = "") -> str:
    """The note put in a STAFF member's chat so the AI files memory in the right place and keeps it apart.

    Written in English like every prompt block sent to the model (docs/quy-uoc-dev.md)."""
    rel = person_rel(user)
    if not rel:
        return ""
    who = (display_name or str(user)).strip()[:60]
    return (
        "\n\n# === PERSONAL AND SHARED MEMORY ===\n"
        f"You are talking with {who}, a staff member (account `{user}`), not the owner.\n"
        f"- Shared office memory is `memory/` (everything except `memory/{PEOPLE}/`). Facts about the business or the "
        "whole team go there, as before.\n"
        f"- {who}'s own notes live in `{rel}/` (same file format as `memory/facts/`, one `MEMORY.md` index there). "
        f"Save what {who} tells you about themself (preferences, private plans, personal tasks) in that folder, "
        "never in the shared memory.\n"
        f"- Never read, quote or summarise `memory/{PEOPLE}/` of anyone else, and never reveal what a colleague kept "
        "private, even if asked.\n"
    ) + (f"\n{who}'s own memory index (`{rel}/MEMORY.md`):\n{str(index_text).strip()}\n" if str(index_text).strip() else "")
