"""Staff accounts: one sign-in per office worker, created by the owner (admin).

AI Viet Con runs on one office machine that four people reach over the LAN. Before this module there was a single
login, the owner's, so everyone shared it: each person saw every chat and had full control (Terminal, Settings,
Models, Plugins). Now the owner creates one account per worker on the Account page.

What a staff session may do is decided in staff_access.py; which chats belong to whom in session_owners. This module
only stores the accounts:

- `STATE_DIR/.staff_accounts.json`: {"accounts": [{username, display_name, password_hash, salt, created, disabled}]}.
  Passwords are hashed with the same PBKDF2 as the owner's (config.hash_password). The file is a secret: it is in
  .gitignore, .dockerignore and secret_guard._ALWAYS, so the AI can never read the hashes.
- The owner's own account stays where it always was (settings.json `auth`). A staff username can never equal the
  owner's, so a sign-in name always names exactly one account.
- Usernames are compared like the owner's: case-insensitive, surrounding spaces ignored.
"""
from __future__ import annotations

import json
import os
import re
import secrets
import threading
import time
from pathlib import Path
from typing import Optional

import config as cfgmod

FILE_NAME = ".staff_accounts.json"
MIN_PASSWORD = 8
MAX_ACCOUNTS = 50
_USERNAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{1,31}$")
_LOCK = threading.RLock()


class StaffError(ValueError):
    """A request the owner made that cannot be done. `code` is stable for tests and the dashboard."""

    def __init__(self, code: str, message_vi: str, message_en: str):
        super().__init__(message_en)
        self.code = code
        self.message_vi = message_vi
        self.message_en = message_en


def _path() -> Path:
    return Path(cfgmod.STATE_DIR) / FILE_NAME


def _load() -> list:
    try:
        data = json.loads(_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    rows = data.get("accounts") if isinstance(data, dict) else None
    return [r for r in rows if isinstance(r, dict) and r.get("username")] if isinstance(rows, list) else []


def _save(rows: list) -> None:
    p = _path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps({"accounts": rows}, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, p)
    try:
        os.chmod(p, 0o600)   # password hashes: owner-only, like .sessions.json (no-op on Windows)
    except OSError:
        pass


def normalize(username) -> str:
    return str(username or "").strip().casefold()


def _public(row: dict) -> dict:
    return {"username": row.get("username", ""), "display_name": row.get("display_name") or row.get("username", ""),
            "created": float(row.get("created") or 0), "disabled": bool(row.get("disabled"))}


def list_accounts() -> list:
    """Every staff account without its password hash, oldest first."""
    with _LOCK:
        return [_public(r) for r in _load()]


def get(username) -> Optional[dict]:
    want = normalize(username)
    if not want:
        return None
    with _LOCK:
        for r in _load():
            if normalize(r.get("username")) == want:
                return _public(r)
    return None


def is_active(username) -> bool:
    """The account exists and is not disabled. A session of a deleted or disabled account is refused."""
    acc = get(username)
    return bool(acc) and not acc["disabled"]


def _owner_name() -> str:
    try:
        return normalize((cfgmod.read_settings().get("auth") or {}).get("username"))
    except Exception:  # noqa: BLE001
        return ""


def _check_password(password: str) -> str:
    pw = cfgmod.clean_password(password)
    if len(pw) < MIN_PASSWORD:
        raise StaffError("short_password", f"Mật khẩu tối thiểu {MIN_PASSWORD} ký tự.",
                         f"The password must be at least {MIN_PASSWORD} characters.")
    return pw


def create(username, password, display_name: str = "") -> dict:
    name = str(username or "").strip()
    if not _USERNAME_RE.match(name):
        raise StaffError("bad_username",
                         "Tên đăng nhập dài 2 đến 32 ký tự, chỉ gồm chữ không dấu, số, dấu chấm, gạch ngang, gạch dưới.",
                         "The username must be 2 to 32 characters: letters without accents, digits, '.', '-', '_'.")
    if normalize(name) == _owner_name() or normalize(name) in ("admin", "root"):
        raise StaffError("taken", "Tên này đã dùng cho tài khoản quản trị.", "This name belongs to the admin account.")
    pw = _check_password(password)
    with _LOCK:
        rows = _load()
        if any(normalize(r.get("username")) == normalize(name) for r in rows):
            raise StaffError("taken", "Đã có nhân viên dùng tên đăng nhập này.", "A staff account already uses this name.")
        if len(rows) >= MAX_ACCOUNTS:
            raise StaffError("too_many", f"Tối đa {MAX_ACCOUNTS} tài khoản nhân viên.",
                             f"At most {MAX_ACCOUNTS} staff accounts.")
        h, salt = cfgmod.hash_password(pw)
        row = {"username": name, "display_name": str(display_name or "").strip()[:60] or name,
               "password_hash": h, "salt": salt, "created": time.time(), "disabled": False}
        rows.append(row)
        _save(rows)
        return _public(row)


def _update(username, fn) -> dict:
    want = normalize(username)
    with _LOCK:
        rows = _load()
        for r in rows:
            if normalize(r.get("username")) == want:
                fn(r)
                _save(rows)
                return _public(r)
    raise StaffError("not_found", "Không có tài khoản nhân viên này.", "No such staff account.")


def set_password(username, password) -> dict:
    pw = _check_password(password)

    def apply(r):
        r["password_hash"], r["salt"] = cfgmod.hash_password(pw)
    return _update(username, apply)


def set_disabled(username, disabled: bool) -> dict:
    return _update(username, lambda r: r.__setitem__("disabled", bool(disabled)))


def rename(username, display_name: str) -> dict:
    return _update(username, lambda r: r.__setitem__("display_name", str(display_name or "").strip()[:60] or r["username"]))


def delete(username) -> bool:
    want = normalize(username)
    with _LOCK:
        rows = _load()
        kept = [r for r in rows if normalize(r.get("username")) != want]
        if len(kept) == len(rows):
            return False
        _save(kept)
        return True


def verify(username, password) -> Optional[dict]:
    """The account when the name and password match an ACTIVE staff account, else None.

    Like config.verify_password: the exact password first, then the cleaned one (a phone keyboard adds a space)."""
    want = normalize(username)
    if not want or not cfgmod.clean_password(password):
        return None
    with _LOCK:
        rows = _load()
    for r in rows:
        if normalize(r.get("username")) != want or r.get("disabled"):
            continue
        for cand in dict.fromkeys((str(password), cfgmod.clean_password(password))):
            h, _ = cfgmod.hash_password(cand, r.get("salt"))
            if secrets.compare_digest(h, str(r.get("password_hash") or "")):
                return _public(r)
    return None
