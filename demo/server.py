"""Local read-only demo UI (standard library http.server, bound to 127.0.0.1).

    python -m demo.server [--port 8765]          then open http://127.0.0.1:8765/

Shows files already written by detect.run (demo/out/), the link simulation (demo/sessions/, written by
demo/record_link_sim.py = scenarios of bench.demo_link --sim), out/bench/sessions.jsonl and
eval/out/holdout_p2/report.md. Two actions only: run detect.run on a capture already on disk (separate process,
receive side), and replay a recorded session (in the browser). It never transmits: it does not import bench.tx_play,
bench.pluto or any SDR library, and it never reads data/holdout_p2/. Works without hardware or network.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from demo import model as M  # noqa: E402

STATIC = Path(__file__).resolve().parent / "static" / "index.html"
# The only other files served (fixed allow-list, no path from the request reaches the file system).
ASSETS = {"/scene.js": ("scene.js", "text/javascript"), "/scene-model.js": ("scene-model.js", "text/javascript"),
          "/vendor/three.module.min.js": ("vendor/three.module.min.js", "text/javascript")}
DETECT_TIMEOUT_S = 3600
_job = threading.Lock()


def lock_status() -> tuple[bool, str] | None:
    """Signed-model check of detect.run (pinned Ed25519 key), in a child process so the server stays light."""
    try:
        p = subprocess.run([sys.executable, "-c", "import json,sys; sys.path.insert(0,'.'); from detect.run import "
                            "verify_models; print(json.dumps(verify_models()))"], cwd=ROOT, capture_output=True,
                           text=True, timeout=120)
        ok, msg = json.loads(p.stdout.strip().splitlines()[-1])
        return bool(ok), msg
    except Exception as e:                                   # noqa: BLE001 - shown as is in the status bar
        return None if isinstance(e, FileNotFoundError) else (False, f"lock check failed: {type(e).__name__}")


def receiver_status(root: Path = ROOT / "out" / "bench") -> dict:
    """Latest reception capture (bench.rx_capture, rx_*.sigmf-meta) only; TX files (tx_*) and others are never shown."""
    metas = sorted((p for p in root.glob("**/rx_*.sigmf-meta") if p.name.startswith("rx_")),
                   key=lambda p: p.stat().st_mtime) if root.is_dir() else []
    if not metas:
        return {"last_capture": None, "utc": None}
    p = metas[-1]
    return {"last_capture": (p.relative_to(ROOT) if ROOT in p.parents else p).as_posix(),
            "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(p.stat().st_mtime))}


def index(lock: tuple[bool, str] | None) -> dict:
    tx = M.tx_sessions()
    st = M.status(tx, None, lock)
    st["receiver"] = receiver_status()
    meta = M.session_meta()
    return {"sessions": [m["name"] for m in meta], "session_meta": meta, "default_session": M.default_session(meta),
            "detect": M.list_detect(), "captures": M.list_captures(),
            "tx_sessions": tx, "holdout": M.holdout_summary(), "status": st}


def session(name: str) -> dict | None:
    if name not in M.list_sessions():
        return None
    return M.link_view(json.loads((M.SESSIONS_DIR / name).read_text(encoding="utf-8")))


def detect(name: str) -> dict | None:
    if name not in M.list_detect():
        return None
    res = json.loads((M.DETECT_DIR / name).read_text(encoding="utf-8"))
    sp = M.DETECT_DIR / name.replace(".json", ".spectrum.json")
    return M.detect_view(res, json.loads(sp.read_text(encoding="utf-8")) if sp.exists() else None, M.capture_mode(name))


def run_detect(capture: str) -> tuple[int, dict]:
    if capture not in {c["id"] for c in M.list_captures()}:
        return 400, {"error": "unknown capture (only folders listed by the UI)"}
    if not _job.acquire(blocking=False):
        return 409, {"error": "a detection is already running"}
    try:
        p = subprocess.run([sys.executable, "-m", "demo.detect_capture", "--obs-dir", capture], cwd=ROOT,
                           capture_output=True, text=True, timeout=DETECT_TIMEOUT_S)
        if p.returncode != 0:
            return 500, {"error": (p.stderr.strip().splitlines() or ["detect failed"])[-1]}
        return 200, json.loads(p.stdout.strip().splitlines()[-1])
    except subprocess.TimeoutExpired:
        return 504, {"error": f"detect.run exceeded {DETECT_TIMEOUT_S} s"}
    finally:
        _job.release()


class Handler(BaseHTTPRequestHandler):
    lock = None

    def _send(self, code: int, body, ctype: str = "application/json") -> None:
        data = body if isinstance(body, bytes) else json.dumps(body, default=str).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):  # noqa: N802
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        if u.path in ("/", "/index.html"):
            return self._send(200, STATIC.read_bytes(), "text/html")
        if u.path in ASSETS:
            name, ctype = ASSETS[u.path]
            return self._send(200, (STATIC.parent / name).read_bytes(), ctype)
        if u.path == "/api/index":
            return self._send(200, index(Handler.lock))
        if u.path in ("/api/session", "/api/detect"):
            v = (session if u.path == "/api/session" else detect)(q.get("name", ""))
            return self._send(200, v) if v is not None else self._send(404, {"error": "not found"})
        return self._send(404, {"error": "not found"})

    def do_POST(self):  # noqa: N802
        if urlparse(self.path).path != "/api/run-detect":
            return self._send(404, {"error": "not found"})
        # another web page can POST to 127.0.0.1: JSON forces a preflight we never answer, Host stops DNS rebinding
        if (self.headers.get_content_type() != "application/json"
                or self.headers.get("Host", "").split(":")[0] not in ("127.0.0.1", "localhost")):
            return self._send(403, {"error": "request refused"})
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0)) or 0) or b"{}")
        except ValueError:
            return self._send(400, {"error": "bad JSON"})
        code, res = run_detect(str(body.get("capture", "")))
        return self._send(code, res)

    def log_message(self, fmt, *args):  # quieter console
        sys.stderr.write("demo: " + fmt % args + "\n")


def make_server(port: int = 8765, check_lock: bool = True) -> ThreadingHTTPServer:
    Handler.lock = lock_status() if check_lock else None
    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Local read-only demo UI")
    ap.add_argument("--port", type=int, default=8765)
    a = ap.parse_args(argv)
    srv = make_server(a.port)
    print(f"demo UI: http://127.0.0.1:{a.port}/  (read-only, nothing is transmitted; Ctrl-C to stop)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
