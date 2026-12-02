"""Meaning-vector worker. Run by `server/local_embed.py` as a separate process, never imported by the server.

Lives in its own folder on purpose (same reason as offline_ear/): Python puts the script's folder first on `sys.path`,
and `server/` holds modules whose names could shadow a library fastembed needs.

Two modes:
  --install   pip-install fastembed into --lib, then download --model into --model-dir. The LAST stdout line is the
              JSON result (plain progress lines come before it).
  --serve     load the model once and answer requests until stdin closes. One JSON object per line.
                in : {"id": 7, "kind": "passage" | "query", "texts": ["...", ...]}
                out: {"ready": true, "dim": 384, "model": "..."}                      (once, after loading)
                     {"id": 7, "ok": true, "vectors": [[...], ...]}  or  {"id": 7, "ok": false, "error": "..."}
              stdout is the protocol channel only: anything a library prints goes to stderr instead.
"""
import argparse
import json
import os
import subprocess
import sys

PACKAGE = "fastembed>=0.7,<1"


def say(out, **kw):
    out.write(json.dumps(kw, ensure_ascii=False) + "\n")
    out.flush()


def load(lib, model, model_dir, threads=0, offline=False):
    if offline:
        os.environ["HF_HUB_OFFLINE"] = "1"      # serving never touches the network: the install downloaded it
    os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
    os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
    sys.path.insert(0, lib)
    from fastembed import TextEmbedding
    kw = {"model_name": model, "cache_dir": model_dir}
    if threads:
        kw["threads"] = threads
    return TextEmbedding(**kw)


def install(lib, model, model_dir):
    os.makedirs(lib, exist_ok=True)
    os.makedirs(model_dir, exist_ok=True)
    print("Installing " + PACKAGE + " ...", flush=True)
    code = subprocess.call([sys.executable, "-m", "pip", "install", "--no-cache-dir", "--disable-pip-version-check",
                            "--upgrade", "--target", lib, PACKAGE])
    if code != 0:
        say(sys.stdout, ok=False, error=f"pip exited with code {code}")
        return 1
    print("Downloading the meaning model " + model + " ...", flush=True)
    m = load(lib, model, model_dir)
    vec = list(next(iter(m.embed(["xin chào"]))))
    say(sys.stdout, ok=True, dim=len(vec))
    return 0


def _vectors(m, kind, texts):
    fn = getattr(m, "query_embed", None) if kind == "query" else getattr(m, "passage_embed", None)
    it = fn(texts) if fn else m.embed(texts)
    return [[round(float(x), 5) for x in v] for v in it]


def serve(lib, model, model_dir, threads):
    out = sys.stdout
    sys.stdout = sys.stderr
    try:
        m = load(lib, model, model_dir, threads, offline=True)
        dim = len(list(next(iter(m.embed(["xin chào"])))))
    except Exception as e:      # noqa: BLE001 - the parent reads this line, not a traceback
        say(out, ready=False, error=f"{type(e).__name__}: {e}"[:300])
        return 1
    say(out, ready=True, dim=dim, model=model)
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        rid = None
        try:
            req = json.loads(line)
            rid = req.get("id")
            texts = [str(t) for t in (req.get("texts") or [])][:64]
            say(out, id=rid, ok=True, vectors=_vectors(m, str(req.get("kind") or "passage"), texts))
        except Exception as e:  # noqa: BLE001 - one bad request must not end the worker
            say(out, id=rid, ok=False, error=f"{type(e).__name__}: {e}"[:300])
    return 0


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--lib", required=True)
    p.add_argument("--model", required=True)
    p.add_argument("--model-dir", required=True)
    p.add_argument("--install", action="store_true")
    p.add_argument("--serve", action="store_true")
    p.add_argument("--threads", type=int, default=0)
    a = p.parse_args(argv)
    try:
        if a.install:
            return install(a.lib, a.model, a.model_dir)
        if a.serve:
            return serve(a.lib, a.model, a.model_dir, a.threads)
        p.error("use --install or --serve")
    except Exception as e:      # noqa: BLE001
        say(sys.stdout, ok=False, error=f"{type(e).__name__}: {e}"[:300])
        return 1


if __name__ == "__main__":
    sys.exit(main())
