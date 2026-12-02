"""Which dashboard features the owner chose to hide (settings.json `menu`).

AI Viet Con runs in a four-person office that never uses most of the chat apps JAVIS OS can connect (Discord, Lark,
WeChat, WhatsApp, Slack...), and the menu was crowded with them. The owner hides what the office does not use in
Settings > Menu. Two lists, both just ids:

- `hidden_pages`: rail pages (the ids of RAIL_ITEMS in dashboard/console.js), left off the side menu.
- `hidden_channels`: channel ids (admin channel tabs and the chatbot channel types), left out of their pickers.

Hiding changes only what the dashboard shows. Nothing is switched off, disconnected or deleted, and a channel that is
already running keeps running. Chat, Settings and Account can never be hidden, or the owner could lock themself out
of the very page that brings items back.
"""
from __future__ import annotations

import re

ALWAYS_SHOWN = ("chat", "settings", "account")
MAX_IDS = 80
_ID_RE = re.compile(r"^[a-z0-9_-]{1,40}$")


def clean_ids(raw, keep_visible=()) -> list:
    """A list of distinct, plausible ids from whatever the dashboard sent; anything else is dropped."""
    if not isinstance(raw, (list, tuple)):
        return []
    out = []
    for x in raw:
        if not isinstance(x, str):
            continue
        s = x.strip().lower()
        if _ID_RE.match(s) and s not in out and s not in keep_visible:
            out.append(s)
        if len(out) >= MAX_IDS:
            break
    return out
