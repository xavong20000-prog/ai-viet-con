"""Search the memory by meaning (vectors), free, on this machine. AI Viet Con, owner brief 2026-12-02.

    python tests/run.py memory_semantic      (no network: a fake fastembed library stands in for the real model)

Contract:
1. Not installed: nothing changes. Retrieval is keywords only, the tool says so, the Tools page offers the install.
2. The meaning search is the third optional tool, installed like the offline ear, in its own folder with its own worker.
3. memory_vectors: vectors are stored length-1, searched best first, below a floor they are noise, a viewer's hidden
   notes are skipped, vectors of notes that no longer exist are dropped, another model's vectors are ignored.
4. With the library and model on disk (here a fake one): the REAL worker process answers, a cold question is never made
   to wait (it falls back to keywords and warms the worker), and the notes get their vectors in the background.
5. End to end: a question that shares no word with the note ("tien ban hang") finds the note about "doanh thu", keywords
   alone do not, and the answer says it was found by meaning.
6. The AI has a tool for it (javis_memory_search), owner-only so a customer's bot cannot read the office notes.
"""
from _paths import ROOT, SERVER  # noqa: E402,F401
import os
import shutil
import tempfile
import time
import unicodedata
from pathlib import Path

STATE = tempfile.mkdtemp(prefix="javis-semantic-")
os.environ["JAVIS_STATE_DIR"] = STATE

import local_embed      # noqa: E402
import memory_index     # noqa: E402
import memory_search    # noqa: E402
import memory_vectors   # noqa: E402
import optional_tools as ot  # noqa: E402

_fails = []


def check(name, cond, extra=""):
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else f"  [{extra}]"))
    if not cond:
        _fails.append(name)


# ---------------------------------------------------------------- a small brain
BRAIN = Path(tempfile.mkdtemp(prefix="javis-semantic-brain-")) / "brain"
NOTES = {
    "memory/facts/doanh-thu.md": "# Doanh thu\n\nDoanh thu thang 10 dat 450 trieu dong, tang 12% so voi thang truoc.\n",
    "memory/facts/khach-an.md": "# Khach hang An\n\nAnh An thich nhan bao gia qua Zalo vao buoi sang.\n",
    "memory/facts/nghi-phep.md": "# Nghi phep\n\nNhan vien gui don xin nghi phep truoc 3 ngay cho quan ly.\n",
    "memory/facts/wifi.md": "# Wifi\n\nMat khau wifi van phong dan o cua phong hop.\n",
}
for rel, text in NOTES.items():
    p = BRAIN / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")

# ---------------------------------------------------------------- 1. not installed
Q = "tien ban"      # shares no word (not even inside one) with the revenue note
check("not installed -> not enabled", not local_embed.enabled() and not local_embed.installed())
idx = memory_index.MemoryIndex(Path(STATE))
found = idx.retrieve(BRAIN, Q)
check("not installed -> keywords only, no semantic stage", "semantic_vector" not in found.stages)
check("not installed -> a question with other words finds nothing about revenue",
      not any("doanh-thu" in r["content_ref"] for r in found.records if not r.get("always_on")))
res = memory_search.search(BRAIN, Q)
check("the tool says it searched by keywords only", res["mode"] == "keywords"
      and "keywords only" in memory_search.render(res))
check("query_vector is None and does not start anything", local_embed.query_vector("xin chao") is None
      and not local_embed._W.alive())

# ---------------------------------------------------------------- 2. optional tool
ids = [d["id"] for d in ot.danh_sach()]
check("the Tools page lists the meaning search as the third tool", ids == ["browser", "local_ear", "local_embed"], ids)
check("remove with nothing installed says so", ot.go("local_embed")["ok"] is False)
card = ot.trang_thai("local_embed")
check("its card says not installed, with a size hint and both languages",
      card["trang_thai"] == "chua_cai" and card.get("dung_luong_uoc") and local_embed.describe()["ten"], card)
argv = ot._lenh_cai("local_embed")[0]
check("install runs its own worker in install mode into STATE_DIR",
      "--install" in argv and str(local_embed.LIB_DIR) in argv
      and argv[2].endswith(os.path.join("offline_embed", "worker.py")), argv)
check("the worker sits alone in its folder (no server module can shadow a library)",
      sorted(p.name for p in local_embed.WORKER.parent.iterdir() if p.suffix == ".py") == ["worker.py"])

# ---------------------------------------------------------------- 3. memory_vectors
import sqlite3  # noqa: E402

db = sqlite3.connect(":memory:")
db.row_factory = sqlite3.Row
db.executescript("""CREATE TABLE memory_records(record_id TEXT PRIMARY KEY, scope TEXT, title TEXT, content_ref TEXT,
                    excerpt TEXT);""")
memory_vectors.ensure_schema(db)
for rid, ref in (("a", "memory/facts/a.md"), ("b", "memory/people/lan/b.md"), ("c", "memory/facts/c.md"),
                 ("d", "memory/facts/d.md")):
    db.execute("INSERT INTO memory_records VALUES(?,?,?,?,?)", (rid, "s", rid.upper(), ref, "text " + rid))
check("pending lists every record with no vector", len(memory_vectors.pending(db, "s", "m1")) == 4)
memory_vectors.store(db, "m1", [("a", [3, 0, 0]), ("b", [2, 2, 0]), ("c", [0, 5, 0]), ("d", [1, 0.1, 0])])
check("stored vectors are length 1", abs(sum(x * x for x in memory_vectors.unpack(
    db.execute("SELECT vec FROM memory_vectors WHERE record_id='a'").fetchone()[0])) - 1.0) < 1e-5)
hits = memory_vectors.search(db, "s", "m1", [1, 0, 0])
check("search is best first and drops noise below the floor",
      [h[0] for h in hits] == ["a", "d", "b"] and all(h[1] >= memory_vectors.MIN_COSINE for h in hits), hits)
hits = memory_vectors.search(db, "s", "m1", [1, 0, 0], allow=lambda ref: "people/lan" not in ref)
check("a viewer's hidden notes are skipped", [h[0] for h in hits] == ["a", "d"], hits)
check("vectors of another model are ignored", memory_vectors.search(db, "s", "other", [1, 0, 0]) == [])
check("pending counts per model", memory_vectors.count_pending(db, "s", "m1") == 0
      and memory_vectors.count_pending(db, "s", "other") == 4)
db.execute("DELETE FROM memory_records WHERE record_id='c'")
check("prune drops vectors of notes that are gone", memory_vectors.prune(db) == 1)
check("cosine maps to a 0..1 retrieval score", memory_vectors.cosine_to_score(0.33) == 0.2
      and memory_vectors.cosine_to_score(0.9) == 0.98 and 0.2 < memory_vectors.cosine_to_score(0.5) < 0.98)

# ---------------------------------------------------------------- 4. a fake library and model on disk, the real worker
FAKE = '''
import unicodedata

AXES = [("doanh thu tien ban hang revenue sales dong trieu"),
        ("zalo lien he kenh bao gia"),
        ("nghi phep om don"),
        ("wifi mat khau internet"),
        ("quang cao ads ngan sach")]


def fold(s):
    s = unicodedata.normalize("NFD", s.lower())
    return "".join(c for c in s if unicodedata.category(c) != "Mn").replace("\\u0111", "d")


def vec(text):
    words = fold(text).split()
    v = [0.0] * len(AXES) + [0.001]          # the last axis is a constant, so an unrelated text has no direction
    for i, group in enumerate(AXES):
        v[i] += sum(1 for w in words if w in group.split())
    return v


class TextEmbedding:
    def __init__(self, model_name, cache_dir=None, threads=None):
        self.model_name = model_name

    def embed(self, texts):
        return [vec(t) for t in texts]

    passage_embed = embed
    query_embed = embed
'''
lib = local_embed.LIB_DIR / "fastembed"
lib.mkdir(parents=True, exist_ok=True)
(lib / "__init__.py").write_text(FAKE, encoding="utf-8")
mdl = local_embed.MODEL_DIR / "fake" / "model.onnx"
mdl.parent.mkdir(parents=True, exist_ok=True)
mdl.write_bytes(b"x")
check("library and model on disk -> installed and enabled", local_embed.installed() and local_embed.enabled())
check("its card says ready", ot.trang_thai("local_embed")["trang_thai"] == "san_sang")
os.environ["JAVIS_LOCAL_EMBED"] = "0"
check("JAVIS_LOCAL_EMBED=0 switches it off without removing it", local_embed.installed() and not local_embed.enabled())
del os.environ["JAVIS_LOCAL_EMBED"]

check("a cold question is not made to wait: no vector yet", local_embed.query_vector("tien ban hang") is None)
t0 = time.time()
while not local_embed.ready() and time.time() - t0 < 60:
    time.sleep(0.2)
check("...and it warmed the worker for the next one", local_embed.ready())
qv = local_embed.query_vector(Q)
check("the worker answers with a vector", qv is not None and len(qv) == 6 and qv[0] > 1, qv)
vs = local_embed.embed_passages(["doanh thu thang 10", "mat khau wifi"])
check("a batch of passages comes back in order", vs is not None and len(vs) == 2 and vs[0][0] > vs[0][3]
      and vs[1][3] > vs[1][0], vs)

# ---------------------------------------------------------------- 5. end to end
idx2 = memory_index.MemoryIndex(Path(STATE))
idx2.retrieve(BRAIN, "xin chao")           # rebuilds the keyword index and kicks the background embedding
t0 = time.time()
while time.time() - t0 < 60:
    st = idx2.vector_status(BRAIN)
    if st["enabled"] and st["pending"] == 0 and st["ready"] >= 4:
        break
    time.sleep(0.3)
st = idx2.vector_status(BRAIN)
check("the notes got their vectors in the background", st["enabled"] and st["pending"] == 0 and st["ready"] >= 4, st)

found = idx2.retrieve(BRAIN, Q, wait_semantic=True)
top = [r for r in found.records if not r.get("always_on")]
check("a question sharing no word with the note finds it by meaning",
      bool(top) and "doanh-thu" in top[0]["content_ref"] and "semantic_vector" in found.stages, [t["content_ref"] for t in top])
check("the hit carries its cosine", top and top[0].get("semantic_score", 0) > 0.5, top[:1])
found = idx2.retrieve(BRAIN, "internet cong ty mat khau la gi", wait_semantic=True)
top = [r for r in found.records if not r.get("always_on")]
check("another question finds the wifi note", bool(top) and "wifi" in top[0]["content_ref"])

res = memory_search.search(BRAIN, Q)
check("the tool finds the revenue note and says by meaning",
      res["mode"] == "meaning+keywords" and res["hits"] and "doanh-thu" in res["hits"][0]["path"]
      and res["hits"][0]["by_meaning"], res)
text = memory_search.render(res)
check("the answer text names the file, the lines and how it was found",
      "memory/facts/doanh-thu.md" in text and "found by meaning" in text and "searched by meaning+keywords" in text, text)
check("an unrelated question returns no hit rather than noise",
      memory_search.search(BRAIN, "thoi tiet hom nay the nao")["hits"] == [])

# a note that changes gets a new vector; the old one is dropped
(BRAIN / "memory/facts/doanh-thu.md").write_text("# Doanh thu\n\nDoanh thu thang 11 dat 500 trieu dong.\n", encoding="utf-8")
idx2.retrieve(BRAIN, "xin chao")
t0 = time.time()
while time.time() - t0 < 60 and idx2.vector_status(BRAIN)["pending"]:
    time.sleep(0.3)
idx2.retrieve(BRAIN, "xin chao")
db2 = idx2._conn()
check("a changed note is re-embedded and the stale vector is pruned",
      idx2.vector_status(BRAIN)["pending"] == 0
      and db2.execute("SELECT COUNT(*) FROM memory_vectors").fetchone()[0] == db2.execute(
          "SELECT COUNT(*) FROM memory_records").fetchone()[0])

# ---------------------------------------------------------------- 6. the AI's tool
hub = open(os.path.join(SERVER, "mcp_hub.py"), encoding="utf-8").read()
import mcp_hub  # noqa: E402
check("the hub offers javis_memory_search", 'add("javis_memory_search"' in hub and "_memory_search" in hub)
check("it is owner-only: a customer's bot never reads the office memory", "javis_memory_search" in mcp_hub.OWNER_ONLY_TOOLS)
check("it asks for the chat's owner so a staff chat is limited to their notes",
      "session_owners.owner_of(sid)" in hub and "viewer" in hub)
cjs = open(os.path.join(ROOT, "dashboard", "console.js"), encoding="utf-8").read()
check("the Tools page draws an icon for it", 'local_embed: "search"' in cjs)

# ---------------------------------------------------------------- removing it
r = ot.go("local_embed")
check("remove stops the worker and deletes its folder", r.get("ok") is True and not local_embed.ROOT.exists()
      and not local_embed._W.alive())

local_embed.shutdown()
shutil.rmtree(STATE, ignore_errors=True)
if _fails:
    raise SystemExit(f"{len(_fails)} check(s) failed")
print("all ok")
