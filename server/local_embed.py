"""Meaning vectors on this machine (search by meaning, free, no API key, nothing leaves the machine).

Owner brief (2026-12-02): "tìm theo nghĩa (vector), chạy ngay trên máy chủ, không tốn phí". The keyword index only finds
a note that uses the same words as the question; a small embedding model turns text into a vector so "tiền bán hàng"
also finds a note about "doanh thu" (see memory_vectors.py for how the vectors are stored and searched).

It is an OPTIONAL tool (`optional_tools`, card on the Tools page), the same shape as the offline ear (`local_stt`): the
library (fastembed + onnxruntime, ~170 MB) and the model (~220 MB) are downloaded into STATE_DIR when the owner presses
Install, so they survive updates and Docker rebuilds, and nothing changes for installs that never press it. Without it
every search works exactly as before, on keywords.

How it runs: the model lives in a SEPARATE long-lived process (`offline_embed/worker.py`, one JSON line in and out per
request) with the library on its own path, never imported into the server: its numpy/onnxruntime versions cannot clash
with the server's, and the model's memory (~300 MB) is returned when the process exits. The process starts on first use,
and exits after IDLE_S without a request. A question asked while it is still starting is answered by keywords alone
(never made to wait), and the first such question warms the process up for the next one.

`JAVIS_LOCAL_EMBED_MODEL` picks another fastembed model (the default is small and fast; paraphrase-multilingual-mpnet-
base-v2 is stronger and 1 GB). `JAVIS_LOCAL_EMBED=0` turns it off without removing it. Changing the model re-embeds
the records: vectors of another model are ignored, never mixed.
"""
from __future__ import annotations

import json
import os
import queue
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Optional

import localefmt
import winproc
from config import STATE_DIR

ROOT = STATE_DIR / "local-embed"
LIB_DIR = ROOT / "lib"
MODEL_DIR = ROOT / "models"
WORKER = Path(__file__).resolve().parent / "offline_embed" / "worker.py"
DEFAULT_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
MODEL = (os.getenv("JAVIS_LOCAL_EMBED_MODEL") or DEFAULT_MODEL).strip() or DEFAULT_MODEL
INSTALL_TIMEOUT = 1800.0     # ~400 MB over a slow VPS link
START_TIMEOUT = 180.0        # model load; a cold disk on a small VPS takes a while
REQUEST_TIMEOUT = 120.0      # one batch of passages
QUERY_TIMEOUT = 5.0          # one question, asked inside a chat turn: never wait longer than this
IDLE_S = 600.0               # the process exits after this long without a request
SIZE_HINT = "~400 MB"


def describe() -> dict:
    return {
        "id": "local_embed",
        "ten": localefmt.chu("Tìm theo nghĩa (vector)", "Search by meaning (vectors)"),
        "mo_ta": localefmt.chu(
            "Cho AI tìm trong trí nhớ và ghi chú theo ý nghĩa, không chỉ theo từ giống nhau: hỏi \"tiền bán hàng\" cũng "
            "ra ghi chú viết \"doanh thu\". Chạy ngay trên máy này, miễn phí, không gửi gì ra ngoài. Tải về khoảng "
            "400 MB, dùng thêm khoảng 300 MB RAM khi đang tìm. Không cài thì mọi thứ vẫn tìm theo từ khoá như cũ.",
            "Lets the AI search memory and notes by meaning, not only by shared words: asking for \"tiền bán hàng\" also "
            "finds a note that says \"doanh thu\". Runs on this machine, free, nothing leaves it. About 400 MB to "
            "download and about 300 MB of RAM while searching. Without it every search stays on keywords as before."),
        "dung_luong_uoc": SIZE_HINT,
    }


# ─────────────────────────── install / status / remove (the optional_tools contract) ───────────────────────────

def _lib_ready() -> bool:
    return (LIB_DIR / "fastembed").is_dir()


def _model_ready() -> bool:
    try:
        return any(MODEL_DIR.rglob("*.onnx"))
    except OSError:
        return False


def installed() -> bool:
    """Library and model are both on disk: the worker can run."""
    return _lib_ready() and _model_ready()


def enabled() -> bool:
    """Installed, and not switched off with JAVIS_LOCAL_EMBED=0."""
    return os.environ.get("JAVIS_LOCAL_EMBED", "").strip().lower() not in ("0", "false", "no", "off") and installed()


def _size(p: Path) -> int:
    n = 0
    try:
        for f in p.rglob("*"):
            if f.is_file():
                n += f.stat().st_size
    except OSError:
        pass
    return n


def _doc_mb(n: int) -> str:
    return f"{n / 1024 / 1024:.0f} MB" if n else ""


def status(d: dict, job: dict) -> dict:
    """Fill the card fields of `optional_tools.trang_thai` for this tool."""
    if job.get("dang_chay"):
        tt, why = "dang_cai", localefmt.chu("Đang tải về, việc này mất vài phút.", "Downloading, this takes a few minutes.")
    elif installed():
        tt = "san_sang"
        why = localefmt.chu(f"Sẵn sàng, mô hình {MODEL}.", f"Ready, model {MODEL}.")
        if not enabled():
            why = localefmt.chu("Đã cài nhưng đang tắt bằng JAVIS_LOCAL_EMBED=0.", "Installed but switched off by JAVIS_LOCAL_EMBED=0.")
    elif ROOT.exists():
        tt, why = "chua_cai", localefmt.chu("Bản tải về chưa đủ (thiếu thư viện hoặc mô hình). Bấm cài lại.",
                                            "The download is incomplete (library or model missing). Install again.")
    else:
        tt, why = "chua_cai", localefmt.chu("Chưa cài. AI vẫn tìm trí nhớ theo từ khoá, chưa hiểu theo nghĩa.",
                                            "Not installed. The AI still searches memory by keywords, not by meaning.")
    d.update({"trang_thai": tt, "ly_do": why, "go_duoc": ROOT.exists() and not job.get("dang_chay"),
              "duong_dan": str(ROOT) if ROOT.exists() else "",
              "dung_luong": _doc_mb(_size(ROOT)) if ROOT.exists() else ""})
    return d


def install_command() -> tuple:
    """(argv, cwd, env, timeout, error when Python cannot run) for `optional_tools._chay_tai`."""
    ROOT.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env["HF_HUB_DISABLE_TELEMETRY"] = "1"
    env["PYTHONNOUSERSITE"] = "1"
    env["HF_HOME"] = str(ROOT / "hf")      # the Docker user's home may not be writable; STATE_DIR is
    return ([sys.executable, "-s", str(WORKER), "--install", "--lib", str(LIB_DIR), "--model", MODEL,
             "--model-dir", str(MODEL_DIR)],
            str(ROOT), env, INSTALL_TIMEOUT,
            localefmt.chu("Không chạy được Python để cài bộ tìm theo nghĩa.", "Python could not be run to install the meaning search."))


def remove() -> dict:
    if not ROOT.exists():
        return {"ok": False, "error": localefmt.chu("Bộ tìm theo nghĩa chưa được cài.", "The meaning search is not installed.")}
    shutdown()
    shutil.rmtree(ROOT, ignore_errors=True)
    return {"ok": True}


# ─────────────────────────── the worker process ───────────────────────────

def _threads() -> int:
    """Leave one core to the server (same rule as the offline ear). JAVIS_LOCAL_EMBED_THREADS overrides."""
    try:
        n = int(os.environ.get("JAVIS_LOCAL_EMBED_THREADS") or 0)
    except ValueError:
        n = 0
    return n if n > 0 else max(1, (os.cpu_count() or 2) - 1)


class _Worker:
    def __init__(self):
        self.lock = threading.RLock()          # start / stop / the pending table
        self.call_lock = threading.Lock()      # one request at a time: the worker is single-threaded
        self.proc: Optional[subprocess.Popen] = None
        self.ready = threading.Event()
        self.dim = 0
        self.error = ""
        self.pending: dict = {}
        self.seq = 0
        self.last_use = 0.0
        self.starting = False

    def alive(self) -> bool:
        p = self.proc
        return bool(p) and p.poll() is None

    def is_ready(self) -> bool:
        return self.alive() and self.ready.is_set()

    def start(self, wait: float = 0.0) -> bool:
        """Start the process if it is not running; with `wait` > 0 block until the model is loaded. True = ready."""
        with self.lock:
            if not self.alive():
                self._spawn()
        if wait > 0 and self.alive():
            self.ready.wait(wait)
        return self.is_ready()

    def _spawn(self) -> None:
        self.ready.clear()
        self.error = ""
        self.dim = 0
        env = dict(os.environ)
        env["PYTHONNOUSERSITE"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        env["HF_HOME"] = str(ROOT / "hf")
        try:
            self.proc = subprocess.Popen(
                [sys.executable, "-s", str(WORKER), "--serve", "--lib", str(LIB_DIR), "--model", MODEL,
                 "--model-dir", str(MODEL_DIR), "--threads", str(_threads())],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
                encoding="utf-8", bufsize=1, env=env, cwd=str(ROOT), creationflags=winproc.no_window())
        except OSError as e:
            self.proc = None
            self.error = f"{type(e).__name__}: {e}"[:200]
            return
        self.last_use = time.time()
        threading.Thread(target=self._read, args=(self.proc,), daemon=True, name="local-embed-reader").start()
        threading.Thread(target=self._reap, args=(self.proc,), daemon=True, name="local-embed-reaper").start()

    def _read(self, proc) -> None:
        try:
            for line in proc.stdout:
                try:
                    obj = json.loads(line)
                except ValueError:
                    continue
                if "ready" in obj:
                    if obj.get("ready"):
                        self.dim = int(obj.get("dim") or 0)
                        self.ready.set()
                    else:
                        self.error = str(obj.get("error") or "the worker could not load the model")[:200]
                    continue
                with self.lock:
                    q = self.pending.pop(obj.get("id"), None)
                if q is not None:
                    q.put(obj)
        except (OSError, ValueError):
            pass
        finally:                                  # the process ended: nobody is waiting for an answer any more
            if self.proc is proc:
                self.ready.clear()
            with self.lock:
                waiting, self.pending = list(self.pending.values()), {}
            for q in waiting:
                q.put({"ok": False, "error": "the embedding process ended"})

    def _reap(self, proc) -> None:
        while proc.poll() is None:
            time.sleep(15)
            if time.time() - self.last_use > IDLE_S:
                self.stop(proc)
                return

    def stop(self, proc=None) -> None:
        with self.lock:
            p = proc or self.proc
            if p is None:
                return
            try:
                if p.stdin:
                    p.stdin.close()
            except OSError:
                pass
            try:
                p.wait(timeout=3)
            except subprocess.TimeoutExpired:
                winproc.kill_tree(p.pid)
            if self.proc is p:
                self.proc = None
                self.ready.clear()

    def call(self, texts: list, kind: str, timeout: float) -> Optional[list]:
        """Vectors for `texts`, or None when the process is not ready or failed."""
        if not self.is_ready():
            return None
        with self.call_lock:
            with self.lock:
                self.seq += 1
                rid = self.seq
                q: queue.Queue = queue.Queue()
                self.pending[rid] = q
            self.last_use = time.time()
            try:
                self.proc.stdin.write(json.dumps({"id": rid, "kind": kind, "texts": texts}, ensure_ascii=False) + "\n")
                self.proc.stdin.flush()
                obj = q.get(timeout=timeout)
            except (OSError, ValueError, queue.Empty, AttributeError):
                with self.lock:
                    self.pending.pop(rid, None)
                return None
            self.last_use = time.time()
        return obj.get("vectors") if obj.get("ok") else None


_W = _Worker()


def ready() -> bool:
    """The model is loaded and answering (a question can use it right now)."""
    return enabled() and _W.is_ready()


def warm() -> None:
    """Start the worker in the background so the next question can use it. Never blocks, never raises."""
    if not enabled() or _W.alive():
        return
    threading.Thread(target=lambda: _W.start(), daemon=True, name="local-embed-warm").start()


def start_and_wait(timeout: float = START_TIMEOUT) -> bool:
    """Start the worker and wait for the model. For background indexing, never for a chat turn."""
    return enabled() and _W.start(timeout)


def model_name() -> str:
    return MODEL


def query_vector(text: str) -> Optional[list]:
    """The vector of one question, or None when it cannot be had right now (not installed, still starting, failed).

    Never waits for the model to load: a chat turn must not be held up. The first call that finds the worker cold
    starts it, so the next question is answered by meaning."""
    if not enabled() or not str(text or "").strip():
        return None
    if not _W.is_ready():
        warm()
        return None
    out = _W.call([str(text)[:1000]], "query", QUERY_TIMEOUT)
    return out[0] if out else None


def embed_passages(texts: list) -> Optional[list]:
    """Vectors for notes being indexed, or None. Waits for the model: only called from the background indexer."""
    if not texts or not enabled():
        return None
    if not _W.start(START_TIMEOUT):
        return None
    return _W.call([str(t) for t in texts], "passage", REQUEST_TIMEOUT)


def shutdown() -> None:
    _W.stop()
