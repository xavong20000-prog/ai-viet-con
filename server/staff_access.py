"""What a staff session may reach. Pure functions, decided per request in main._auth_guard.

The owner's brief (CLAUDE.local.md, priority 1): each worker has their own account, sees only their own chats, and
cannot open Terminal, Settings, Models or Plugins. The owner (admin) keeps everything.

The rule is ALLOW-LIST for anything that changes state and DENY-LIST for reads:

- A read (GET/HEAD) is allowed unless its path is in READ_DENY: the pages a staff member must not open, and reads
  that hand out secrets or the machine itself (Terminal, sign-in cookies, API tokens, the security log, backups,
  exports). Settings stays readable because the dashboard reads it to draw itself, and GET /settings already masks
  every key.
- Anything else (POST, PUT, DELETE...) is refused unless its path is in WRITE_ALLOW: chatting, their own chats,
  attachments, voice, notifications. A route added later is refused for staff until someone decides otherwise,
  which is the safe way round.
- A path that names a chat (/sessions/<id>/...) is also checked against session_owners: a staff member reaches only
  chats that are theirs (main.py does that check, this module only says which id the path names).
"""
from __future__ import annotations

import re
from typing import Optional

# Reads a staff session may not make. Prefix match on whole path segments (see _under).
READ_DENY = (
    "/terminal", "/ws/terminal", "/ws/voice-live",
    "/auth/tokens", "/auth/security", "/auth/2fa", "/auth/reset-help",
    "/staff",
    "/logins", "/backup", "/diag", "/health/loop", "/incidents",
    "/export", "/brains/export", "/improvement-export",
    "/plugins", "/packs/token", "/mcp", "/connect", "/oauth", "/claude", "/grok", "/antigravity", "/plan-accounts",
    "/ollama-local", "/provider", "/providers", "/openrouter",
    "/update", "/autostart", "/remote-access", "/domain/status", "/domain/ssl",
    "/github", "/channels", "/chatbots", "/conversations",
    "/workflows/run", "/workflows/resume", "/workflows/runs",
    # Whole-folder downloads and brain-wide Markdown scans would carry a colleague's personal notes (memory_scope.py).
    "/files/zip", "/files/mdindex", "/files/md-hong",
    # The owner's own work and results: team chats, share links, the inbox and notices (they quote answers of the
    # owner's background jobs), tasks, schedules, self-learning, usage. None of it is a staff member's.
    "/teams", "/share", "/inbox", "/notifications", "/notify", "/kanban", "/my-tasks", "/reminders", "/loops", "/loop",
    "/learn", "/auto-learning", "/runtime", "/usage", "/background", "/viec", "/goals", "/goal-requests",
    "/resonance", "/coding", "/webhooks", "/schedules", "/watch", "/tasks", "/jobs",
)

# Reads under a denied prefix that the chat screen itself makes on every load. Each only says whether something works
# or lists names (no secret, no content of anyone's work), and refusing them only filled the console with errors.
READ_ALLOW_EXACT = frozenset({
    "/connect/health", "/remote-access/status", "/domain/status", "/teams/unread", "/provider/models",
    "/resonance/agents",
})

# Writes a staff session may make. Exact paths, plus the chat paths matched by _CHAT_PATH below.
WRITE_ALLOW = frozenset({
    "/auth/logout", "/auth/staff-password",
    "/sessions/new",
    "/upload", "/upload/raw",
    "/stt", "/stt/fix", "/tts",
    "/chat/suggest",
    "/client-errors",
    "/notifications/read", "/seen",
    "/push/subscribe", "/push/unsubscribe",
    "/batch",
})

# /sessions/<chat id>[/...]. These words after /sessions/ are routes, not chat ids.
_CHAT_PATH = re.compile(r"^/sessions/([^/]+)(?:/.*)?$")
_NOT_CHAT_IDS = frozenset({"new", "search", "unread-summary", "pin-order"})
# Writes under a chat of their own that a staff member may NOT make.
_CHAT_WRITE_DENY = re.compile(r"^/sessions/[^/]+/(model|project)$")

READ_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})

# Query parameters that name a file or folder of the brain (the /files/* routes and the graph).
PATH_PARAMS = ("path", "dir", "file", "p", "from", "to")


def personal_path_denied(path: str, query_pairs, viewer: str) -> bool:
    """True when a staff request names a personal-notes path of someone else (memory_scope.py): a file or folder under
    `memory/people/<other>`, or `memory/people` itself. Looks at the file routes (`/files/*`, `/brains/<name>/<path>`)
    and at every path-like query parameter, whatever the route."""
    import memory_scope
    names = []
    if path.startswith("/brains/"):
        names.append(path.split("/", 3)[3] if path.count("/") >= 3 else "")
    for key, value in query_pairs or ():
        if key in PATH_PARAMS and value:
            names.append(value)
    return any(not memory_scope.visible(n, viewer) for n in names)


def _under(path: str, prefix: str) -> bool:
    return path == prefix or path.startswith(prefix.rstrip("/") + "/")


def chat_id_in_path(path: str) -> str:
    """The chat id a /sessions/<id>... path names, or "" when the path names no chat."""
    m = _CHAT_PATH.match(path or "")
    if not m or m.group(1) in _NOT_CHAT_IDS:
        return ""
    return m.group(1)


def decide(path: str, method: str) -> Optional[str]:
    """None when a staff session may make this request, else a short machine reason ("read_denied", "write_denied").

    The chat-ownership check is separate (main._auth_guard asks session_owners with chat_id_in_path)."""
    p = path or "/"
    m = (method or "GET").upper()
    if m in READ_METHODS:
        if p in READ_ALLOW_EXACT:
            return None
        if p.startswith("/improvement-") or any(_under(p, d) for d in READ_DENY):
            return "read_denied"
        return None
    if p in WRITE_ALLOW:
        return None
    if chat_id_in_path(p) and not _CHAT_WRITE_DENY.match(p):
        return None
    return "write_denied"


def websocket_allowed(path: str) -> bool:
    """Websockets a staff session may open: the chat socket and the brain graph. Not the Terminal nor live voice."""
    return path in ("/ws", "/ws/graph")


# Dashboard pages a staff member sees. Everything else is left off the rail and refused by navigateTo.
STAFF_PAGES = ("home", "chat", "files", "account")
