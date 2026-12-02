"""Meaning vectors for the memory index (search by meaning, not only by words).

The keyword index (memory_index.py) finds "doanh thu" only where the note says "doanh thu". A vector search finds a
note that says "tien ban hang" too, because both sentences mean nearly the same thing. Each memory record gets a
small vector (a list of ~384 numbers) from a local embedding model (`local_embed.py`, free, runs on this machine);
a question gets one the same way, and the records whose vectors point the same way are the answer.

Storage: one table in the same SQLite file as the keyword index, `memory_vectors(record_id, model, dim, vec)`.
`record_id` already hashes the record's text, so a vector stays valid until the text changes, and a changed text is a
new record with no vector yet (it gets one in the background). A vector made by another model is ignored, never mixed.

Search is a plain loop over the vectors of one brain: an office brain has a few thousand records, a dot product of 384
numbers takes ~20 microseconds, so even 20,000 records answer in well under a second with no extra library (the
server itself does not need numpy). Vectors are length-1, so the dot product IS the cosine.
"""
from __future__ import annotations

import heapq
import math
from array import array
from operator import mul
from typing import Callable, Iterable, Optional

SCHEMA = """
CREATE TABLE IF NOT EXISTS memory_vectors(
    record_id TEXT PRIMARY KEY, model TEXT NOT NULL, dim INTEGER NOT NULL, vec BLOB NOT NULL
);
"""
# Below this cosine a hit is noise for the models we use (paraphrase-multilingual MiniLM: related text 0.5 and up,
# unrelated 0.0 to 0.25). Tunable in one place.
MIN_COSINE = 0.33
EMBED_CHARS = 1000      # how much of a record's text is sent to the model (it reads ~128 to 512 tokens anyway)


def ensure_schema(db) -> None:
    db.executescript(SCHEMA)


def normalize(vec: Iterable[float]) -> array:
    a = array("f", (float(x) for x in vec))
    n = math.sqrt(sum(x * x for x in a))
    if n > 0:
        for i in range(len(a)):
            a[i] /= n
    return a


def pack(vec: Iterable[float]) -> bytes:
    return normalize(vec).tobytes()


def unpack(blob: bytes) -> array:
    a = array("f")
    a.frombytes(blob)
    return a


def dot(a: array, b: array) -> float:
    return sum(map(mul, a, b)) if len(a) == len(b) else 0.0


def record_text(title: str, excerpt: str) -> str:
    """What a record is embedded as: its heading, then the start of its text."""
    return (str(title or "").strip() + "\n" + str(excerpt or "").strip())[:EMBED_CHARS].strip()


def pending(db, scope: str, model: str, limit: int = 64) -> list:
    """Records of `scope` that have no vector from `model` yet: [(record_id, text)]."""
    rows = db.execute(
        "SELECT r.record_id, r.title, r.excerpt FROM memory_records r "
        "LEFT JOIN memory_vectors v ON v.record_id=r.record_id AND v.model=? "
        "WHERE r.scope=? AND v.record_id IS NULL LIMIT ?", (model, scope, int(limit))).fetchall()
    return [(r["record_id"], record_text(r["title"], r["excerpt"])) for r in rows]


def count_pending(db, scope: str, model: str) -> int:
    return int(db.execute(
        "SELECT COUNT(*) FROM memory_records r LEFT JOIN memory_vectors v ON v.record_id=r.record_id AND v.model=? "
        "WHERE r.scope=? AND v.record_id IS NULL", (model, scope)).fetchone()[0])


def count_ready(db, scope: str, model: str) -> int:
    return int(db.execute(
        "SELECT COUNT(*) FROM memory_vectors v JOIN memory_records r ON r.record_id=v.record_id "
        "WHERE r.scope=? AND v.model=?", (scope, model)).fetchone()[0])


def store(db, model: str, items: Iterable[tuple]) -> int:
    """Save [(record_id, vector)]. Returns how many were written."""
    n = 0
    with db:
        for record_id, vec in items:
            v = normalize(vec)
            db.execute("INSERT OR REPLACE INTO memory_vectors(record_id, model, dim, vec) VALUES(?,?,?,?)",
                       (record_id, model, len(v), v.tobytes()))
            n += 1
    return n


def prune(db) -> int:
    """Drop vectors of records that no longer exist (the note changed or was deleted)."""
    with db:
        cur = db.execute("DELETE FROM memory_vectors WHERE record_id NOT IN (SELECT record_id FROM memory_records)")
    return cur.rowcount or 0


def search(db, scope: str, model: str, qvec: Iterable[float], limit: int = 12,
           allow: Optional[Callable[[str], bool]] = None, min_cosine: float = MIN_COSINE) -> list:
    """The records of `scope` closest in meaning to `qvec`: [(record_id, cosine)] best first.

    `allow(content_ref)` hides records the viewer may not see (personal notes of someone else)."""
    q = normalize(qvec)
    best: list = []
    cur = db.execute(
        "SELECT v.record_id, v.vec, v.dim, r.content_ref FROM memory_vectors v "
        "JOIN memory_records r ON r.record_id=v.record_id WHERE r.scope=? AND v.model=?", (scope, model))
    for row in cur:
        if allow is not None and not allow(row["content_ref"]):
            continue
        if row["dim"] != len(q):
            continue
        c = dot(q, unpack(row["vec"]))
        if c < min_cosine:
            continue
        if len(best) < limit:
            heapq.heappush(best, (c, row["record_id"]))
        elif c > best[0][0]:
            heapq.heapreplace(best, (c, row["record_id"]))
    return [(rid, c) for c, rid in sorted(best, reverse=True)]


def cosine_to_score(c: float) -> float:
    """Map a cosine to the 0..1 retrieval score the cascade uses (0.33 -> 0.2, 0.75 and up -> 0.98)."""
    return round(min(0.98, 0.2 + 0.78 * max(0.0, min(1.0, (c - MIN_COSINE) / 0.42))), 4)
