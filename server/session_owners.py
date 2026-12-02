"""Which staff member a chat belongs to.

Every chat a staff member starts is recorded here as {chat id: staff username}. A chat with no entry belongs to the
owner (admin): that is every chat made before staff accounts existed, and every chat the owner, a bot, a schedule or
any background job starts. So the owner keeps seeing everything, and a staff member sees only what is theirs.

Kept apart from the sessions table on purpose: the chat store has dozens of queries, and one small map decides the
same thing without touching any of them. `STATE_DIR/session_owners.json`, ignored by git and Docker.
"""
from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Iterable, Optional

import config as cfgmod

FILE_NAME = "session_owners.json"
_LOCK = threading.RLock()
_CACHE: dict = {"path": None, "mtime": None, "data": {}}


def _path() -> Path:
    return Path(cfgmod.STATE_DIR) / FILE_NAME


def _load() -> dict:
    p = _path()
    try:
        mtime = p.stat().st_mtime_ns
    except OSError:
        return {}
    if _CACHE["path"] == str(p) and _CACHE["mtime"] == mtime:
        return _CACHE["data"]
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    data = {str(k): str(v) for k, v in data.items() if k and v} if isinstance(data, dict) else {}
    _CACHE.update(path=str(p), mtime=mtime, data=data)
    return data


def _save(data: dict) -> None:
    p = _path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, p)
    _CACHE.update(path=None, mtime=None, data={})


def _norm(name) -> str:
    return str(name or "").strip().casefold()


def staff_from_cookies(cookies) -> str:
    """The staff username of a browser session cookie jar, or "" (the admin, no session, or no login at all)."""
    try:
        tok = cookies.get("javis_session", "")
    except Exception:  # noqa: BLE001
        return ""
    if not tok or not cfgmod.valid_session(tok):
        return ""
    return cfgmod.session_staff(tok)


def owner_of(session_id) -> str:
    """The staff username that owns this chat, or "" when it belongs to the owner (admin)."""
    with _LOCK:
        return _load().get(str(session_id or ""), "")


def is_owner(session_id, staff) -> bool:
    return bool(_norm(staff)) and _norm(owner_of(session_id)) == _norm(staff)


def claim(session_id, staff) -> bool:
    """Record `staff` as the owner of a chat that has no owner yet. True when the chat is theirs afterwards.

    The caller must only claim a chat that does not exist yet (a new chat id): an existing chat with no entry is the
    admin's, and claiming it would hand it over."""
    sid, who = str(session_id or "").strip(), str(staff or "").strip()
    if not sid or not who:
        return False
    with _LOCK:
        data = dict(_load())
        cur = data.get(sid)
        if cur:
            return _norm(cur) == _norm(who)
        data[sid] = who
        _save(data)
        return True


def chats_of(staff) -> set:
    want = _norm(staff)
    with _LOCK:
        return {sid for sid, who in _load().items() if _norm(who) == want}


def forget(session_ids: Iterable[str]) -> None:
    """Drop entries of chats that were deleted."""
    ids = {str(s) for s in session_ids if s}
    if not ids:
        return
    with _LOCK:
        data = dict(_load())
        if any(s in data for s in ids):
            _save({k: v for k, v in data.items() if k not in ids})


def drop_staff(staff) -> int:
    """A staff account was deleted: its chats go back to the owner (admin). Returns how many."""
    want = _norm(staff)
    with _LOCK:
        data = dict(_load())
        kept = {k: v for k, v in data.items() if _norm(v) != want}
        if len(kept) != len(data):
            _save(kept)
        return len(data) - len(kept)


def can_use(session_id, staff, exists: bool) -> bool:
    """May this staff member read or write chat `session_id`? `exists`: the chat is already in the chat store.

    Their own chat: yes. A chat id nobody owns and that does not exist yet: yes, it becomes theirs (a new chat).
    Anything else (another staff member's chat, any chat of the owner): no."""
    sid = str(session_id or "").strip()
    if not sid or not _norm(staff):
        return False
    who = owner_of(sid)
    if who:
        return _norm(who) == _norm(staff)
    if exists:
        return False
    return claim(sid, staff)


def filter_rows(rows, staff, key: str = "id", owned: Optional[set] = None) -> list:
    """Only the rows (dicts with a chat id under `key`) that belong to `staff`."""
    mine = owned if owned is not None else chats_of(staff)
    return [r for r in (rows or []) if isinstance(r, dict) and str(r.get(key) or "") in mine]
