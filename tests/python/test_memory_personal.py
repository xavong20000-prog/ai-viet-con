"""Shared office memory and each person's own notes. AI Viet Con, owner brief 2026-12-02.

    python tests/run.py memory_personal      (no network)

Contract:
1. memory_scope: `memory/people/<user>/...` is personal, everything else under memory/ is shared; the admin sees all, a
   staff viewer sees shared plus their own folder; `..` and letter case do not get around it; unsafe names get no folder.
2. The memory index never returns a colleague's personal note to a staff viewer (keywords and meaning, core notes,
   graph widening included), while the admin still gets everything.
3. A staff chat's prompt tells the AI where to keep what and not to reveal a colleague's notes; the admin's does not.
4. A staff member cannot read, list, download or search a colleague's personal folder through the Files routes, nor see
   it on the brain graph; they can read their own. The admin can read all.
"""
from _paths import ROOT, SERVER  # noqa: E402,F401
import os
import shutil
import tempfile
from pathlib import Path

STATE = tempfile.mkdtemp(prefix="javis-personal-")
os.environ["JAVIS_STATE_DIR"] = STATE
os.environ["JAVIS_REQUIRE_LOGIN"] = "1"
BRAINS = Path(tempfile.mkdtemp(prefix="javis-personal-brains-"))
os.environ["BRAINS_DIR"] = str(BRAINS)

from fastapi.testclient import TestClient  # noqa: E402
import config as c  # noqa: E402
import main  # noqa: E402
import memory_index  # noqa: E402
import memory_scope  # noqa: E402
import session_owners  # noqa: E402
import staff_accounts  # noqa: E402

_fails = []


def check(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else f"  [{extra}]"))
    if not cond:
        _fails.append(name)


# ---------------------------------------------------------------- 1. memory_scope
m = memory_scope
check("shared path has no owner", m.owner_of_path("memory/facts/a.md") == "")
check("personal path names its owner", m.owner_of_path("memory/people/lan/x.md") == "lan")
check("the folder holding every person is nobody's", m.owner_of_path("memory/people") == "*"
      and not m.visible("memory/people", "lan") and m.visible("memory/people", ""))
check("letter case does not get around it", m.owner_of_path("Memory/People/Lan/x.md") == "lan")
check("'..' does not get around it", m.owner_of_path("memory/people/lan/../minh/x.md") == "minh"
      and not m.visible("memory/people/lan/../minh/x.md", "lan"))
check("a path with a prefix (absolute, brains/<name>/...) is still caught",
      m.owner_of_path("C:/x/brains/B/memory/people/minh/a.md") == "minh")
check("a look-alike folder is shared", m.owner_of_path("memory/peoplex/a.md") == "" and m.owner_of_path("people/lan/a.md") == "")
check("admin sees everything", all(m.visible(p, "") for p in ("memory/people/lan/a.md", "memory/people", "memory/x.md")))
check("staff sees shared and own, never a colleague's",
      m.visible("memory/facts/a.md", "lan") and m.visible("memory/people/lan/a.md", "Lan")
      and not m.visible("memory/people/minh/a.md", "lan"))
check("unsafe names get no folder", m.person_rel("..") == "" and m.person_rel("a/b") == "" and m.person_rel("Lan") == "memory/people/lan")
root = Path(tempfile.mkdtemp(prefix="javis-scope-brain-"))
folder = m.ensure_person_dir(root, "Lan")
check("ensure_person_dir creates the folder inside the brain", folder and folder.is_dir()
      and folder.relative_to(root.resolve()).as_posix() == "memory/people/lan")
check("and refuses an unsafe name", m.ensure_person_dir(root, "..") is None)
block = m.prompt_block("lan", "Chi Lan", "- thich ca phe sua")
check("the prompt note names the personal folder and forbids reading a colleague's",
      "memory/people/lan/" in block and "Never read, quote or summarise" in block and "thich ca phe sua" in block
      and "Chi Lan" in block, block)

# ---------------------------------------------------------------- 2. the index
BRAIN = BRAINS / "Brain Default"
FILES = {
    "memory/facts/chung.md": "# Gia ban\n\nBang gia san pham cho khach hang cua van phong, cap nhat thang nay.\n",
    "memory/people/lan/ke-hoach-lan.md": "# Ke hoach cua Lan\n\nLan du dinh xin nghi phep thang sau de ve que, bang gia khong doi.\n",
    "memory/people/minh/ke-hoach-minh.md": "# Ke hoach cua Minh\n\nMinh dang xin viec o cong ty khac, bang gia la ly do chinh.\n",
    "memory/people/lan/identity.md": "---\nalways_on: true\n---\n# Lan\n\nLan lam ke toan.\n",
}
for rel, text in FILES.items():
    p = BRAIN / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
idx = memory_index.MemoryIndex(Path(STATE))


def refs(found):
    return sorted({r["content_ref"] for r in found.records})


admin = refs(idx.retrieve(BRAIN, "bang gia", limit=12))
check("the admin finds everyone's notes", {"memory/facts/chung.md", "memory/people/lan/ke-hoach-lan.md",
                                           "memory/people/minh/ke-hoach-minh.md"} <= set(admin), admin)
lan = refs(idx.retrieve(BRAIN, "bang gia", limit=12, viewer="lan"))
check("Lan finds the shared note and her own, never Minh's",
      "memory/facts/chung.md" in lan and "memory/people/lan/ke-hoach-lan.md" in lan
      and not any("minh" in r for r in lan), lan)
minh = refs(idx.retrieve(BRAIN, "bang gia", limit=12, viewer="minh"))
check("Minh finds his own and not Lan's", "memory/people/minh/ke-hoach-minh.md" in minh
      and not any("people/lan" in r for r in minh), minh)
core = refs(idx.retrieve(BRAIN, "xin chao", limit=12, viewer="minh"))
check("another person's always-on note is not handed to Minh", not any("people/lan" in r for r in core), core)
core = refs(idx.retrieve(BRAIN, "xin chao", limit=12, viewer="lan"))
check("...but Lan's own always-on note is", "memory/people/lan/identity.md" in core, core)

import memory_search  # noqa: E402

res = memory_search.search(BRAIN, "xin nghi phep", viewer="minh")
check("the search tool for Minh shows nothing of Lan's leave plan",
      not any("people/lan" in h["path"] for h in res["hits"]), res)
res = memory_search.search(BRAIN, "xin nghi phep", viewer="lan")
check("the search tool for Lan shows her own note", any("people/lan/ke-hoach-lan.md" in h["path"] for h in res["hits"]), res)
text = memory_search.render(res, "lan")
check("the answer text says whose notes it covers", "shared office memory and the person's own notes" in text, text)

# ---------------------------------------------------------------- 3. the prompt of a staff chat
cfg = c.read_settings()
cfg["auth"] = {"username": "admin", **dict(zip(("password_hash", "salt"), c.hash_password("matkhau123")))}
c.write_settings(cfg)
staff_accounts.create("lan", "lan12345", "Chi Lan")
staff_accounts.create("minh", "minh12345", "Anh Minh")
session_owners.claim("sess-of-lan", "lan")
prompt = main.build_system_prompt("Brain Default", session_id="sess-of-lan")
check("a staff chat's prompt carries the personal/shared note",
      "PERSONAL AND SHARED MEMORY" in prompt and "memory/people/lan/" in prompt and "Chi Lan" in prompt)
check("...without a word about a colleague", "minh" not in prompt.split("PERSONAL AND SHARED MEMORY", 1)[1][:1500].lower())
check("...and Lan's folder now exists", (BRAIN / "memory" / "people" / "lan").is_dir())
check("the admin's chat prompt has no such note",
      "PERSONAL AND SHARED MEMORY" not in main.build_system_prompt("Brain Default", session_id="sess-of-admin"))

# ---------------------------------------------------------------- 4. files and graph
adm = TestClient(main.app)
adm.post("/auth/login", data={"username": "admin", "password": "matkhau123"})
lan_c = TestClient(main.app)
lan_c.post("/auth/login", data={"username": "lan", "password": "lan12345"})
minh_c = TestClient(main.app)
minh_c.post("/auth/login", data={"username": "minh", "password": "minh12345"})
B = "Brain Default"


def get(client, route, **params):
    return client.get(route, params={"brain": B, **params})


r = get(minh_c, "/files/read", path="memory/people/lan/ke-hoach-lan.md")
check("Minh cannot read Lan's note", r.status_code == 403 and r.json().get("reason") == "not_your_notes", r.text[:120])
r = get(minh_c, "/files/read", path="memory/people/minh/ke-hoach-minh.md")
check("Minh reads his own note", r.status_code == 200 and "Minh" in r.text, r.status_code)
r = get(minh_c, "/files/read", path="memory/people/minh/../lan/ke-hoach-lan.md")
check("'..' does not get Minh into Lan's folder", r.status_code == 403, r.status_code)
r = get(minh_c, "/files/read", path="Memory/People/Lan/ke-hoach-lan.md")
check("a different letter case does not either", r.status_code == 403, r.status_code)
for route in ("/files/list", "/files/raw", "/files/download", "/files/resolve"):
    r = get(minh_c, route, path="memory/people/lan")
    check(f"{route} on Lan's folder is refused for Minh", r.status_code == 403, r.status_code)
r = get(minh_c, "/files/list", path="memory/people")
check("Minh cannot list the folder that holds everyone's folders", r.status_code == 403, r.status_code)
r = minh_c.get(f"/brains/{B}/memory/people/lan/ke-hoach-lan.md")
check("the old /brains/<name>/<path> link is guarded too", r.status_code == 403, r.status_code)
r = get(minh_c, "/files/zip", path="memory")
check("a whole-folder zip is not offered to staff", r.status_code == 403, r.status_code)
r = get(adm, "/files/read", path="memory/people/lan/ke-hoach-lan.md")
check("the admin reads Lan's note", r.status_code == 200 and "Lan" in r.text, r.status_code)
r = get(lan_c, "/files/search", q="xin nghi phep")
paths = [i["path"] for i in r.json().get("items", [])]
check("Lan's file search finds her note", any("people/lan/ke-hoach-lan.md" in p for p in paths), paths)
r = get(minh_c, "/files/search", q="xin nghi phep")
paths = [i["path"] for i in r.json().get("items", [])]
check("Minh's file search never lists Lan's note", not any("people/lan" in p for p in paths), paths)
r = get(adm, "/files/search", q="xin nghi phep")
check("the admin's file search finds it", any("people/lan" in i["path"] for i in r.json().get("items", [])))

g_adm = adm.get("/graph", params={"source": "brain"})
g_minh = minh_c.get("/graph", params={"source": "brain"})
nodes_adm = [n.get("path", "") for n in g_adm.json().get("nodes", [])]
nodes_minh = [n.get("path", "") for n in g_minh.json().get("nodes", [])]
check("the admin's graph has Lan's note", any("people/lan" in p for p in nodes_adm), nodes_adm[:6])
check("Minh's graph has his own note", any("people/minh" in p for p in nodes_minh), [p for p in nodes_minh if "people" in p])
check("...and none of Lan's", not any("people/lan" in p for p in nodes_minh), [p for p in nodes_minh if "people/lan" in p])
check("the graph answers carry different ETags per person", g_adm.headers.get("etag") != g_minh.headers.get("etag"))

# ---------------------------------------------------------------- dashboard + docs wiring
gj = open(os.path.join(SERVER, "routes", "graph.py"), encoding="utf-8").read()
check("the live graph socket skips hidden notes", "memory_scope.visible((node or {}).get" in gj)

shutil.rmtree(STATE, ignore_errors=True)
shutil.rmtree(BRAINS, ignore_errors=True)
if _fails:
    raise SystemExit(f"{len(_fails)} check(s) failed")
print("all ok")
