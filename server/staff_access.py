"""What a staff session may reach. Pure functions, decided per request in main._auth_guard.

First brief (staff accounts): each worker has their own account and sees only their own chats; the owner (admin)
keeps everything. Owner decision of 2026-12-02: "nhân viên bị tước nhiều tuỳ chọn quá, hãy mở hết ra". So the
restricted areas are now AREAS the admin can open or close for staff on the Account page, and the default is
EVERYTHING OPEN. Two things stay shut whatever the admin ticks, and one is a separate switch:

- ALWAYS_DENY: managing staff, the admin's password and 2FA, API tokens, the security log and the admin's devices.
  Opening these would let a staff member take over the admin account.
- Chats stay private (each person sees only their own) unless the admin ticks "staff may see each other's chats"
  (`see_all_chats`). Whatever shows every chat at once (export, import, backup) is open only with that switch.

Rules, in order, for a request of a staff session:
1. ALWAYS_DENY paths: refused.
2. A path of an AREA: allowed when the area is open (and, for an area that shows every chat, `see_all_chats` is on).
   `write_only` areas (Settings, file editing) only gate writes: reading Settings is how the dashboard draws itself
   (GET /settings already masks every key) and reading files is the Files page.
3. Any other read: allowed. Any other write: refused unless its path is in WRITE_ALLOW (chatting, their own chats,
   attachments, voice, notifications) or names one of their own chats. A route added later is therefore refused for
   staff until someone decides otherwise, which is the safe way round.

What opening an area means is said plainly on the Account page: with Terminal or Settings open a staff member can read
other people's data and the API keys, so it is only safe when the people who get it are trusted.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable, Optional

READ_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


@dataclass(frozen=True)
class Area:
    id: str
    vi: str                      # label on the Account page
    en: str
    prefixes: tuple              # paths (whole segments) of this area
    pages: tuple = ()            # dashboard rail pages that belong to it
    write_only: bool = False     # closing it only refuses writes
    reads: tuple = ()            # extra GET prefixes refused while it is closed (for a write_only area)
    shows_all_chats: bool = False  # opens only together with see_all_chats


AREAS = (
    Area("terminal", "Dòng lệnh (Terminal) và Lập trình", "Terminal and Coding",
         ("/terminal", "/ws/terminal", "/coding"), ("terminal", "coding")),
    Area("settings", "Cài đặt (ghi)", "Settings (changes)",
         ("/settings", "/profile", "/pet", "/branding", "/avatars", "/ui", "/notify", "/push", "/tls-check"),
         ("settings",), write_only=True),
    Area("models", "Mô hình AI và đăng nhập các hãng AI", "Models and AI provider sign-ins",
         ("/claude", "/grok", "/antigravity", "/plan-accounts", "/oauth", "/provider", "/providers", "/openrouter",
          "/ollama-local", "/model", "/routing", "/runtime", "/plan-limits"), ("models",)),
    Area("plugins", "Công cụ (Plugins) và Store", "Plugins and the Store",
         ("/plugins", "/packs", "/tools", "/ext"), ("plugins", "packs")),
    Area("connections", "Kết nối, đăng nhập web và GitHub", "Connections, web sign-ins and GitHub",
         ("/mcp", "/connect", "/logins", "/github"), ("mcp", "logins")),
    Area("channels", "Kênh chat, chatbot và hội thoại khách", "Chat channels, chatbots and customer conversations",
         ("/channels", "/chatbots", "/conversations", "/telegram", "/zalo-bot", "/slack", "/whatsapp", "/discord",
          "/lark", "/messenger", "/threads", "/zalo-oa", "/wechat", "/zalo", "/inbox"),
         ("channels", "conversations"), shows_all_chats=True),
    Area("assistants", "Cộng sự, nhóm, kỹ năng và dự án", "Assistants, teams, skills and projects",
         ("/agents", "/skills", "/workflows", "/teams", "/projects", "/capability"),
         ("workspace", "teams", "skills")),
    Area("tasks", "Nhiệm vụ, nhắc hẹn, tự học và webhook", "Tasks, reminders, self-learning and webhooks",
         ("/kanban", "/my-tasks", "/reminders", "/loops", "/loop", "/learn", "/auto-learning", "/tasks", "/jobs",
          "/watch", "/schedules", "/background", "/viec", "/webhooks", "/resonance", "/goals", "/goal-requests",
          "/notifications", "/slash", "/memory"), ("tasks", "webhooks", "learn")),
    Area("files_edit", "Sửa, xoá, tải lên file và bộ não", "Editing, deleting and uploading files and brains",
         ("/files", "/brains", "/brain", "/vault", "/ingest-upload", "/image", "/lint", "/javis"),
         (), write_only=True),
    Area("share", "Link chia sẻ", "Share links", ("/share", "/s"), ("share",)),
    Area("usage", "Mức dùng và chi phí", "Usage and cost", ("/usage",), ("usage",)),
    Area("system", "Hệ thống: cập nhật, tự khởi động, tên miền, truy cập từ xa", "System: updates, autostart, domain, remote access",
         ("/update", "/autostart", "/remote-access", "/domain", "/health", "/diag", "/incidents", "/sentinel",
          "/cache-keepwarm", "/version", "/changelog", "/improvement-contexts", "/improvement-experiments",
          "/improvement-policy", "/improvement-targets", "/improvement-loops", "/improvement-trials",
          "/improvement-candidates", "/improvement-activations", "/improvement-routing", "/improvement-agent-procedures",
          "/improvement-agent-bundles", "/improvement-team-pins", "/improvement-team-trials", "/improvement-governance",
          "/improvement-imports", "/improvement-bundles", "/improvement-canaries", "/improvement-contracts"), ("logs",)),
    Area("data", "Xuất, nhập và sao lưu dữ liệu (kèm mọi cuộc chat)", "Export, import and backup (with every chat)",
         ("/export", "/import", "/backup", "/brains/export", "/brains/import", "/improvement-export"), (),
         shows_all_chats=True),
)
AREA_BY_ID = {a.id: a for a in AREAS}

# Never opened to staff, whatever the admin ticks: taking over the admin account.
ALWAYS_DENY = ("/staff", "/auth/tokens", "/auth/security", "/auth/2fa", "/auth/reset-help", "/auth/disable",
               "/auth/password", "/auth/setup", "/auth/sessions",
               # Whole-folder downloads and brain-wide Markdown scans would carry a colleague's personal notes
               # (memory_scope.py); a single file is still downloaded through /files/download.
               "/files/zip", "/files/mdindex", "/files/md-hong")

# Reads under an area that the chat screen makes on every load: each only says whether something works or lists
# names, so a closed area still answers them (refusing only filled the console with errors).
READ_ALLOW_EXACT = frozenset({
    "/connect/health", "/remote-access/status", "/domain/status", "/teams/unread", "/provider/models",
    "/resonance/agents", "/health", "/version", "/app-version", "/plan-limits", "/background", "/runtime/muc",
    "/ui/order", "/pet/menu", "/skills", "/agents", "/agents/unread", "/workflows", "/projects",
})
# Reads of whole sub-trees that are needed to draw the dashboard shell for every account.
READ_ALLOW_PREFIX = ("/files/list", "/files/read", "/files/raw", "/files/search", "/files/resolve", "/files/download",
                     "/files/tree-prefs", "/brains", "/graph", "/vault/check", "/s/")

# Writes a staff session may always make (chatting and the like). Exact paths, plus the chat paths below.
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
# Writes under a chat of their own that a staff member may NOT make (they change the admin's model choices).
_CHAT_WRITE_DENY = re.compile(r"^/sessions/[^/]+/(model|project)$")

# Query parameters that name a file or folder of the brain (the /files/* routes and the graph).
PATH_PARAMS = ("path", "dir", "file", "p", "from", "to")

BASE_PAGES = ("home", "chat", "files", "account")


@dataclass(frozen=True)
class Policy:
    """What the admin allowed staff. `closed`: ids of areas shut for staff. `see_all_chats`: staff see each other's
    chats. The default is everything open and chats private."""
    closed: frozenset = frozenset()
    see_all_chats: bool = False

    def area_open(self, area_id: str) -> bool:
        a = AREA_BY_ID.get(area_id)
        if a is None or area_id in self.closed:
            return False
        return self.see_all_chats or not a.shows_all_chats


DEFAULT_POLICY = Policy()


def policy_from_settings(cfg) -> Policy:
    """The Policy stored in settings.json under `staff_access` (anything unreadable means the default)."""
    raw = (cfg or {}).get("staff_access") if isinstance(cfg, dict) else None
    if not isinstance(raw, dict):
        return DEFAULT_POLICY
    closed = raw.get("closed")
    ids = frozenset(str(x) for x in closed if str(x) in AREA_BY_ID) if isinstance(closed, (list, tuple)) else frozenset()
    return Policy(closed=ids, see_all_chats=bool(raw.get("see_all_chats")))


def clean_closed(raw) -> list:
    """A list of known area ids from whatever the dashboard sent."""
    if not isinstance(raw, (list, tuple)):
        return []
    out = []
    for x in raw:
        s = str(x or "").strip()
        if s in AREA_BY_ID and s not in out:
            out.append(s)
    return out


def pages_for(policy: Policy) -> list:
    """Rail pages a staff member sees: the basics plus the pages of every open area."""
    pages = list(BASE_PAGES)
    for a in AREAS:
        if policy.area_open(a.id):
            pages.extend(p for p in a.pages if p not in pages)
    return pages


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


def area_of(path: str) -> Optional[Area]:
    """The area a path belongs to (longest matching prefix wins), or None."""
    best, best_len = None, -1
    for a in AREAS:
        for pre in a.prefixes:
            if _under(path, pre) and len(pre) > best_len:
                best, best_len = a, len(pre)
    return best


def chat_id_in_path(path: str) -> str:
    """The chat id a /sessions/<id>... path names, or "" when the path names no chat."""
    m = _CHAT_PATH.match(path or "")
    if not m or m.group(1) in _NOT_CHAT_IDS:
        return ""
    return m.group(1)


def decide(path: str, method: str, policy: Policy = DEFAULT_POLICY) -> Optional[str]:
    """None when a staff session may make this request, else a short machine reason.

    The chat-ownership check is separate (main._auth_guard asks session_owners with chat_id_in_path)."""
    p = path or "/"
    m = (method or "GET").upper()
    is_read = m in READ_METHODS
    if any(_under(p, d) for d in ALWAYS_DENY) and not (p in WRITE_ALLOW and not is_read):
        return "admin_only"
    if p in WRITE_ALLOW and not is_read:
        return None
    area = area_of(p)
    # What shows every chat at once is decided first: it opens only with the "see each other's chats" switch.
    if area is not None and area.shows_all_chats and p not in READ_ALLOW_EXACT:
        return None if policy.area_open(area.id) else "area_closed"
    if is_read and (p in READ_ALLOW_EXACT or any(p.startswith(x) for x in READ_ALLOW_PREFIX)):
        return None
    if area is not None:
        if area.write_only and is_read and not any(_under(p, r) for r in area.reads):
            return None
        return None if policy.area_open(area.id) else "area_closed"
    if is_read:
        return None
    if chat_id_in_path(p) and not _CHAT_WRITE_DENY.match(p):
        return None
    return "write_denied"


def websocket_allowed(path: str, policy: Policy = DEFAULT_POLICY) -> bool:
    """Websockets a staff session may open: the chat socket and the brain graph always; the Terminal when its area is
    open; live voice only when staff may see every chat (it posts into chats without the per-chat check)."""
    if path in ("/ws", "/ws/graph"):
        return True
    if path == "/ws/terminal":
        return policy.area_open("terminal")
    if path == "/ws/voice-live":
        return policy.see_all_chats
    return False
