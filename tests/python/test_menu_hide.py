"""Settings > Menu: the owner hides features the office never uses.

    python tests/run.py menu_hide      (no network)

AI Viet Con brief (priority 2): the menu was crowded with chat apps the office never uses (Discord, Lark, WeChat,
WhatsApp, Slack...). Contract:
1. POST /settings section=menu stores two id lists, cleaned: lower case, no duplicates, nothing that is not an id.
2. Chat, Settings and Account can never be hidden (the owner would lose the way back).
3. GET /settings hands the lists to the dashboard; a later save replaces a list, an absent key keeps it.
4. The dashboard leaves hidden pages off the rail, hidden channels out of the admin channel tabs and out of
   "Add account", and Settings has the card. Hiding never turns anything off.
"""
from _paths import ROOT, SERVER  # noqa: E402,F401
import json
import os
import tempfile

os.environ["JAVIS_STATE_DIR"] = tempfile.mkdtemp(prefix="javis-menuhide-")

from fastapi.testclient import TestClient   # noqa: E402
import config as c   # noqa: E402
import main          # noqa: E402
import menu_hide     # noqa: E402

_fails = []


def check(name, cond):
    print(("ok   " if cond else "FAIL ") + name)
    if not cond:
        _fails.append(name)


cl = TestClient(main.app, base_url="http://127.0.0.1")   # no login on this machine: only a loopback Host may write


def save(data):
    return cl.post("/settings", data={"section": "menu", "data": json.dumps(data)})


r = save({"hidden_pages": ["webhooks", "Logins", "webhooks", "chat", "settings", "account", "../x", 5],
          "hidden_channels": ["discord", "lark", "wechat", "whatsapp", "slack"]})
check("menu section saves", r.status_code == 200)
m = c.read_settings().get("menu") or {}
check("pages cleaned (lower case, no duplicates, no junk)", m.get("hidden_pages") == ["webhooks", "logins"])
check("chat, settings and account can never be hidden",
      not {"chat", "settings", "account"} & set(m.get("hidden_pages") or []))
check("channels stored", m.get("hidden_channels") == ["discord", "lark", "wechat", "whatsapp", "slack"])
got = cl.get("/settings").json().get("menu") or {}
check("GET /settings hands the lists to the dashboard",
      got.get("hidden_pages") == ["webhooks", "logins"] and "discord" in got.get("hidden_channels", []))
save({"hidden_channels": ["discord"]})
m = c.read_settings().get("menu") or {}
check("a later save replaces only the list it names",
      m.get("hidden_channels") == ["discord"] and m.get("hidden_pages") == ["webhooks", "logins"])
save({"hidden_pages": "not a list"})
check("a list that is not a list empties it safely", (c.read_settings().get("menu") or {}).get("hidden_pages") == [])
check("clean_ids caps the list", len(menu_hide.clean_ids([f"p{i}" for i in range(500)])) == menu_hide.MAX_IDS)

# ---------------------------------------------------------------- dashboard wiring
cjs = open(os.path.join(ROOT, "dashboard", "console.js"), encoding="utf-8").read()
rail = cjs[cjs.index("function railGroups()"):cjs.index("function groupLabelOf(")]
check("rail leaves hidden pages out", "railHidden(id)" in rail and "!railHidden(i.id)" in rail)
check("admin channel tabs leave hidden channels out",
      "function shownAdminChannels()" in cjs and "const CH = shownAdminChannels();" in cjs)
check("Settings has the Menu card", 'id="menuHideHost"' in cjs and "renderSettingsCard" in cjs)
check("the rail redraws when the lists change", '"javis:menu-hide"' in cjs)
conv = open(os.path.join(ROOT, "dashboard", "conversations.js"), encoding="utf-8").read()
add = conv[conv.index("async function moThemTK("):][:1500]
check("Add account leaves hidden channel types out", "channelHidden(k.id)" in add)
js = open(os.path.join(ROOT, "dashboard", "menu-hide.js"), encoding="utf-8").read()
check("menu-hide.js never hides chat, settings, account", 'ALWAYS_SHOWN = ["chat", "settings", "account"]' in js)
check("menu-hide.js saves to the menu section", 'fd.append("section", "menu")' in js)
html = open(os.path.join(ROOT, "dashboard", "index.html"), encoding="utf-8").read()
check("menu-hide.js loads before console.js",
      0 < html.index("/static/menu-hide.js") < html.index("/static/console.js"))
for lang in ("vi", "en"):
    d = json.load(open(os.path.join(ROOT, "dashboard", "i18n", f"{lang}.json"), encoding="utf-8"))
    check(f"{lang}.json has the Menu labels", all(d.get(k) for k in ("menuhide.title", "menuhide.desc",
                                                                       "menuhide.pages", "menuhide.channels")))

if _fails:
    raise SystemExit(f"{len(_fails)} check(s) failed")
print("all ok")
