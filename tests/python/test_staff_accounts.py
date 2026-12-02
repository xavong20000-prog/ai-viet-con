"""Staff accounts: one sign-in per office worker, made by the owner (admin).

    python tests/run.py staff_accounts      (no network)

Owner brief (AI Viet Con, priority 1): four people shared the one admin login, so everyone saw every chat and had full
control. Contract checked here:
1. Only the admin, signed in from a browser, creates and manages staff accounts; a staff session and an API token
   cannot. Names are unique and never the admin's; passwords are hashed, never returned.
2. A staff member signs in on the normal sign-in form; /auth/status says role "staff" and lists the pages they see.
3. A staff session reaches no Terminal, Settings write, Models, Plugins or other admin route; reads of the dashboard's
   basics still work.
4. A staff member sees only their own chats: list, search, open, rename, delete. The admin still sees every chat.
5. The chat socket: a staff page cannot act on someone else's chat, and only gets the events of its own chats.
6. Locking, deleting or re-passwording an account signs its devices out; deleted accounts' chats go back to the admin.
7. The staff password file is ignored by git and refused to the AI.
"""
from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio
import json
import os
import subprocess
import tempfile

os.environ["JAVIS_STATE_DIR"] = tempfile.mkdtemp(prefix="javis-staff-")
os.environ["JAVIS_REQUIRE_LOGIN"] = "1"

from fastapi.testclient import TestClient   # noqa: E402
import config as c   # noqa: E402
import main          # noqa: E402
import chat_runtime  # noqa: E402
import secret_guard  # noqa: E402
import session_owners  # noqa: E402
import staff_access  # noqa: E402
import staff_accounts  # noqa: E402

_fails = []


def check(name, cond):
    print(("ok   " if cond else "FAIL ") + name)
    if not cond:
        _fails.append(name)


cfg = c.read_settings()
cfg["auth"] = {"username": "admin", **dict(zip(("password_hash", "salt"), c.hash_password("matkhau123")))}
c.write_settings(cfg)

admin = TestClient(main.app)
r = admin.post("/auth/login", data={"username": "admin", "password": "matkhau123"})
check("admin signs in", r.status_code == 200 and admin.cookies.get("javis_session"))
check("admin status says role admin", admin.get("/auth/status").json().get("role") == "admin")

# ---------------------------------------------------------------- 1. managing accounts
r = admin.post("/staff/create", data={"username": "lan", "password": "lan12345", "display_name": "Chi Lan"})
check("admin creates a staff account", r.status_code == 200 and r.json()["account"]["username"] == "lan")
check("the answer carries no password hash", "password_hash" not in r.text and "salt" not in r.text)
r = admin.post("/staff/create", data={"username": "LAN", "password": "lan12345"})
check("same name in another case is refused", r.status_code == 400 and r.json().get("code") == "taken")
r = admin.post("/staff/create", data={"username": "Admin", "password": "abcdefgh1"})
check("the admin's own name is refused", r.status_code == 400 and r.json().get("code") == "taken")
r = admin.post("/staff/create", data={"username": "hoa", "password": "short"})
check("a short password is refused", r.status_code == 400 and r.json().get("code") == "short_password")
r = admin.post("/staff/create", data={"username": "có dấu", "password": "abcdefgh1"})
check("a name with spaces or accents is refused", r.status_code == 400 and r.json().get("code") == "bad_username")
for bad_name in ("..", ".hidden", "-x", "a/b"):
    r = admin.post("/staff/create", data={"username": bad_name, "password": "abcdefgh1"})
    check(f"name {bad_name!r} is refused (it could climb out of a folder)", r.status_code == 400
          and r.json().get("code") == "bad_username")
r = admin.post("/staff/create", data={"username": "minh", "password": "minh12345"})
check("a second account", r.status_code == 200)
lst = admin.get("/staff").json()
check("admin lists both accounts", [a["username"] for a in lst["accounts"]] == ["lan", "minh"])
raw = (c.STATE_DIR / staff_accounts.FILE_NAME).read_text(encoding="utf-8")
check("passwords are stored hashed", "lan12345" not in raw and "password_hash" in raw)

tok = c.create_api_token("script", "full")
api = TestClient(main.app)
r = api.post("/staff/create", data={"username": "bot", "password": "abcdefgh1"},
             headers={"Authorization": "Bearer " + tok["token"]})
check("an API token cannot create staff accounts", r.status_code == 403)

# ---------------------------------------------------------------- 2. signing in as staff
lan = TestClient(main.app)
r = lan.post("/auth/login", data={"username": "Lan ", "password": "lan12345"})
check("staff signs in on the normal form (name case and spaces ignored)", r.status_code == 200 and r.json().get("ok"))
st = lan.get("/auth/status").json()
check("status says role staff", st.get("role") == "staff" and st.get("username") == "lan")
check("status lists the staff pages", st.get("staff_pages") == list(staff_access.STAFF_PAGES))
check("staff pages leave out terminal, settings, models, plugins",
      not {"terminal", "settings", "models", "plugins"} & set(st["staff_pages"]))
bad = TestClient(main.app)
r = bad.post("/auth/login", data={"username": "lan", "password": "wrong-pass"})
check("wrong staff password is refused", r.status_code == 401)

# ---------------------------------------------------------------- 3. what a staff session may reach
for method, path in (("get", "/terminal/status"), ("post", "/terminal/close"), ("post", "/settings"),
                     ("post", "/plugins/toggle"), ("get", "/plugins"), ("post", "/provider/openai-compat/connect"),
                     ("get", "/staff"), ("post", "/staff/create"), ("get", "/auth/tokens"), ("post", "/auth/tokens"),
                     ("get", "/auth/security"), ("post", "/auth/password"), ("post", "/auth/disable"),
                     ("get", "/logins"), ("post", "/update"), ("post", "/files/write"), ("post", "/mcp/add"),
                     ("get", "/conversations"), ("post", "/sessions/pin-order")):
    r = getattr(lan, method)(path)
    check(f"staff {method.upper()} {path} -> refused", r.status_code == 403 and r.json().get("staff_forbidden"))
for path in ("/settings", "/config", "/auth/status", "/sessions"):
    check(f"staff can still read {path}", lan.get(path).status_code == 200)
gs = lan.get("/settings").json()
check("settings read by staff carries no key", all(not str(v).startswith(("sk-", "gsk_"))
                                                     for v in (gs.get("model") or {}).values() if isinstance(v, str)))

# ---------------------------------------------------------------- 4. own chats only
store = main.get_store()
admin_chat = store.create_session(brain="brain", engine="cli", title="admin secret plan")
store.append_message(admin_chat, "user", "ke hoach bi mat cua admin")
r = lan.post("/sessions/new", data={"brain": "brain", "channel": "agent:javis-core"})
lan_chat = r.json().get("id")
check("staff opens a new chat, it becomes theirs", r.status_code == 200 and session_owners.owner_of(lan_chat) == "lan")
store.append_message(lan_chat, "user", "ghi chu cua lan ve bi mat")
minh = TestClient(main.app)
minh.post("/auth/login", data={"username": "minh", "password": "minh12345"})
minh_chat = minh.post("/sessions/new", data={"brain": "brain", "channel": "agent:javis-core"}).json().get("id")

ids = lambda resp: {s.get("id") for s in resp.json().get("sessions", [])}  # noqa: E731
check("staff list has their own chat", lan_chat in ids(lan.get("/sessions?channel=agent:javis-core")))
check("staff list hides the admin's and the other staff's chats",
      not ({admin_chat, minh_chat} & ids(lan.get("/sessions?limit=200"))
           | {admin_chat, minh_chat} & ids(lan.get("/sessions?channel=agent:javis-core"))))
check("admin list still has every chat", {admin_chat}.issubset(ids(admin.get("/sessions?limit=200"))))
hits = lan.get("/sessions/search", params={"q": "bi mat"}).json()["results"]
check("staff search finds only their own chat", {h["session_id"] for h in hits} == {lan_chat})
hits = admin.get("/sessions/search", params={"q": "bi mat"}).json()["results"]
check("admin search finds both", {admin_chat, lan_chat} <= {h["session_id"] for h in hits})
check("staff cannot open the admin's chat", lan.get(f"/sessions/{admin_chat}").status_code == 403)
check("staff cannot open another staff member's chat", lan.get(f"/sessions/{minh_chat}").status_code == 403)
check("staff opens their own chat", lan.get(f"/sessions/{lan_chat}").status_code == 200)
check("staff cannot rename the admin's chat",
      lan.post(f"/sessions/{admin_chat}/rename", data={"title": "x"}).status_code == 403)
check("staff cannot delete the admin's chat", lan.post(f"/sessions/{admin_chat}/delete").status_code == 403
      and store.get_session(admin_chat))
check("staff renames their own chat", lan.post(f"/sessions/{lan_chat}/rename", data={"title": "cua lan"}).status_code == 200)
check("staff cannot switch their chat's model", lan.post(f"/sessions/{lan_chat}/model").status_code == 403)
check("admin opens the staff member's chat", admin.get(f"/sessions/{lan_chat}").status_code == 200)
hits = [{"session_id": admin_chat}, {"session_id": lan_chat}, {"session_id": minh_chat}]
check("recall in a staff chat quotes only that person's chats",
      main.recall_for_chat_owner(hits, lan_chat) == [{"session_id": lan_chat}])
check("recall in the admin's chat keeps every chat", len(main.recall_for_chat_owner(hits, admin_chat)) == 3)
check("the chat turn filters recall by owner",
      "_hits = recall_for_chat_owner(_hits, conv_sid)" in open(os.path.join(SERVER, "main.py"), encoding="utf-8").read())
unread = lan.get("/sessions/unread-summary").json()
check("staff unread counts never count other people's chats",
      all(v == 0 for k, v in unread.items() if isinstance(v, int) and not isinstance(v, bool)))

# ---------------------------------------------------------------- 5. the chat socket
with lan.websocket_connect("/ws") as ws:
    hello = ws.receive_json()
    check("staff socket opens", hello.get("type") == "hello")
    ws.send_json({"session_id": admin_chat, "message": "doc giup toi", "client_msg_id": "m1"})
    got = [ws.receive_json() for _ in range(3)]
    kinds = [g.get("type") for g in got]
    check("message into the admin's chat is refused", kinds == ["chat_ack", "error", "turn_done"]
          and got[0].get("rejected") is True)
    check("and nothing was written to that chat",
          all("doc giup toi" not in str(m.get("content")) for m in store.get_messages(admin_chat)))
try:
    with lan.websocket_connect("/ws/terminal") as ws:
        ws.receive_text()
    check("staff cannot open the Terminal socket", False)
except Exception:
    check("staff cannot open the Terminal socket", True)


async def _fanout():
    rt = chat_runtime.ChatRuntime()
    seen = {"admin": [], "staff": []}

    async def w_admin(e):
        seen["admin"].append(e.get("session_id"))

    async def w_staff(e):
        seen["staff"].append(e.get("session_id"))
    rt.add_client("a", w_admin)
    rt.add_client("s", w_staff, can_see=lambda sid: sid == lan_chat)
    for sid in (admin_chat, lan_chat, ""):
        await rt.publish({"type": "status", "session_id": sid})
    await asyncio.sleep(0.05)
    return seen


seen = asyncio.run(_fanout())
check("admin page gets every chat's events", seen["admin"] == [admin_chat, lan_chat, ""])
check("staff page gets only its own chat's events (and chat-less ones)", seen["staff"] == [lan_chat, ""])

# ---------------------------------------------------------------- 6. lock, password, delete
r = lan.post("/auth/staff-password", data={"current_password": "wrong", "password": "newpass123"})
check("staff password change needs the current password", r.status_code == 401)
r = lan.post("/auth/staff-password", data={"current_password": "lan12345", "password": "newpass123"})
check("staff changes their own password", r.status_code == 200 and lan.get("/auth/status").json().get("role") == "staff")
check("the new password works", staff_accounts.verify("lan", "newpass123") is not None)

admin.post("/staff/update", data={"username": "lan", "disabled": "1"})
check("locking signs the staff member out", lan.get("/sessions").status_code == 401)
r = TestClient(main.app).post("/auth/login", data={"username": "lan", "password": "newpass123"})
check("a locked account cannot sign in", r.status_code == 401)
admin.post("/staff/update", data={"username": "lan", "disabled": "0"})
lan.post("/auth/login", data={"username": "lan", "password": "newpass123"})
check("unlocked, they sign in again", lan.get("/sessions").status_code == 200)
admin.post("/staff/password", data={"username": "lan", "password": "reset12345"})
check("admin resetting the password signs them out", lan.get("/sessions").status_code == 401)

minh_tok = minh.cookies.get("javis_session")
r = admin.post("/staff/delete", data={"username": "minh"})
check("admin deletes an account", r.status_code == 200 and r.json().get("chats_returned") == 1)
check("its sessions end", not c.valid_session(minh_tok))
check("its chat goes back to the admin", session_owners.owner_of(minh_chat) == "" and store.get_session(minh_chat))
check("staff list shrinks", [a["username"] for a in admin.get("/staff").json()["accounts"]] == ["lan"])

# ---------------------------------------------------------------- 7. secrets stay secret
check("secret_guard refuses the staff file to the AI", ".staff_accounts.json" in secret_guard._ALWAYS)
for p in ("server/.staff_accounts.json", "server/session_owners.json"):
    ign = subprocess.run(["git", "check-ignore", "-q", p], cwd=ROOT, capture_output=True).returncode == 0
    check(f"git ignores {p}", ign)
docker = open(os.path.join(ROOT, ".dockerignore"), encoding="utf-8").read()
check("Docker ignores the staff files", "server/.staff_accounts.json" in docker and "server/session_owners.json" in docker)

# ---------------------------------------------------------------- dashboard wiring
cjs = open(os.path.join(ROOT, "dashboard", "console.js"), encoding="utf-8").read()
check("rail hides pages a staff member may not open", "function pageOk(id)" in cjs and "!pageOk(id)" in cjs)
check("Account page has the staff card and the staff page",
      "renderAdminCard" in cjs and "renderStaffAccount" in cjs)
html = open(os.path.join(ROOT, "dashboard", "index.html"), encoding="utf-8").read()
check("staff-ui.js loads before console.js", 0 < html.index("/static/staff-ui.js") < html.index("/static/console.js"))
for lang in ("vi", "en"):
    d = json.load(open(os.path.join(ROOT, "dashboard", "i18n", f"{lang}.json"), encoding="utf-8"))
    check(f"{lang}.json has the staff labels", all(d.get(k) for k in ("staff.head", "staff.create", "staff.me_head")))

if _fails:
    raise SystemExit(f"{len(_fails)} check(s) failed")
print("all ok")
