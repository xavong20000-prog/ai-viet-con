"""The AI's own memory search tool (`javis_memory_search`): ask the brain's memory a question, get the notes that answer.

`javis_search_files` only matches words (a regex over file text). This tool searches the memory index
(memory_index.py): the notes under `memory/`, ranked by keywords AND, when the owner installed the meaning search
(local_embed.py), by meaning. It also applies the person rule of memory_scope.py: the answer for a staff member holds
the shared memory and their own notes only, never a colleague's.

Pure formatting plus one shared index object; the hub tool in mcp_hub.py is a thin wrapper.
"""
from __future__ import annotations

import threading
from pathlib import Path

from config import STATE_DIR
from memory_index import MemoryIndex

MAX_RESULTS = 10
_INDEX: MemoryIndex | None = None
_LOCK = threading.Lock()


def index() -> MemoryIndex:
    """One memory index per process, on the same file the adaptive context uses (`memory_index.db` in STATE_DIR)."""
    global _INDEX
    with _LOCK:
        if _INDEX is None or Path(_INDEX.state_dir) != Path(STATE_DIR):
            _INDEX = MemoryIndex(STATE_DIR)
        return _INDEX


def search(brain, query: str, limit: int = 6, viewer: str = "") -> dict:
    """{"mode": "meaning+keywords" | "keywords", "hits": [{path, line, title, score, by_meaning, text}]}."""
    q = str(query or "").strip()
    if not q:
        return {"mode": "keywords", "hits": []}
    n = max(1, min(int(limit or 6), MAX_RESULTS))
    found = index().retrieve(brain, q, limit=n + 3, viewer=viewer, wait_semantic=True)
    hits = []
    for rec in found.records:
        # The always-on core records ride along on every retrieval with a flat score: not an answer to this question.
        if rec.get("always_on") and "semantic_score" not in rec and abs(float(rec.get("retrieval_score") or 0) - 0.92) < 1e-6:
            continue
        refs = rec.get("source_refs") or []
        hits.append({
            "path": str(rec.get("content_ref") or ""),
            "line": f"{rec.get('line_start')}-{rec.get('line_end')}",
            "title": str(rec.get("title") or ""),
            "score": round(float(rec.get("retrieval_score") or 0), 2),
            "by_meaning": "semantic_score" in rec,
            "ref": refs[0] if refs else "",
            "text": str(rec.get("detail") or rec.get("excerpt") or "")[:600],
        })
        if len(hits) >= n:
            break
    mode = "meaning+keywords" if "semantic_vector" in found.stages else "keywords"
    return {"mode": mode, "hits": hits}


def render(result: dict, viewer: str = "") -> str:
    """The answer text the model reads."""
    hits = result.get("hits") or []
    mode = result.get("mode") or "keywords"
    note = "" if mode == "meaning+keywords" else (
        " (keywords only: the meaning search is not installed or not ready yet, so a note that uses other words "
        "may be missed; try other words)")
    if not hits:
        return f"No note in the memory answers this{note}. Try other words, or javis_search_files to read the files."
    scope = "the shared office memory and the person's own notes" if str(viewer or "").strip() else "all memory"
    lines = [f"{len(hits)} note(s) from {scope}, best first, searched by {mode}{note}:"]
    for i, h in enumerate(hits, 1):
        how = "meaning" if h["by_meaning"] else "words"
        lines.append(f"{i}. {h['path']} (lines {h['line']}) - {h['title']} [score {h['score']}, found by {how}]")
        lines.append("   " + h["text"].replace("\n", " "))
    lines.append("Open the file with javis_read_file when you need more than this excerpt.")
    return "\n".join(lines)
