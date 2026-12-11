"""Demo UI schematic scene (demo/static/scene.js, scene-model.js, vendored three.js): served from a fixed allow-list,
offline (no external URL), driven only by the journal rows of the recorded sessions (counts equal the journal)."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from demo import model as M
from demo import server as S

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "demo" / "static"
THREE = STATIC / "vendor" / "three.module.min.js"
THREE_SHA256 = "08fd7545d13d2c7fb65ab691530a802dafefd638596501854f267d0fb13c39e7"   # three@0.170.0, build/three.module.min.js


def _text(name: str) -> str:
    return (STATIC / name).read_text(encoding="utf-8")


def test_vendored_three_is_pinned_and_self_contained():
    data = THREE.read_bytes()
    assert hashlib.sha256(data).hexdigest() == THREE_SHA256
    assert b'"170"' in data                                         # REVISION of three 0.170.0
    assert not re.search(rb"(^|[;\n])\s*import[\s{*]", data)          # no import statement: one file, nothing fetched
    assert (STATIC / "vendor" / "THREE_LICENSE.txt").read_text(encoding="utf-8").startswith("The MIT License")


def test_page_and_scene_reference_no_external_url():
    for name in ("index.html", "scene.js", "scene-model.js"):
        assert not re.search(r"https?://", _text(name)), name
    srcs = re.findall(r'<script[^>]*\ssrc="([^"]+)"', _text("index.html"))
    assert srcs == ["/scene.js"] and all(s in S.ASSETS for s in srcs)
    assert re.findall(r'from "([^"]+)"|import\("([^"]+)"\)', _text("scene.js")) == [("./scene-model.js", ""), ("", "./vendor/three.module.min.js")]


def test_assets_served_from_allow_list_only(tmp_path, monkeypatch):
    monkeypatch.setattr(M, "SESSIONS_DIR", tmp_path)
    srv = S.make_server(0, check_lock=False)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        for path in ("/scene.js", "/scene-model.js", "/vendor/three.module.min.js"):
            r = urllib.request.urlopen(base + path)
            assert r.status == 200 and r.headers["Content-Type"].startswith("text/javascript")
        assert hashlib.sha256(urllib.request.urlopen(base + "/vendor/three.module.min.js").read()).hexdigest() == THREE_SHA256
        for path in ("/vendor/THREE_LICENSE.txt", "/vendor/../server.py", "/static/index.html", "/demo/server.py",
                     "/scene.js/../../server.py", "/vendor/three.module.js"):
            with pytest.raises(urllib.error.HTTPError) as e:
                urllib.request.urlopen(base + path)
            assert e.value.code == 404, path
    finally:
        srv.shutdown()
        srv.server_close()


def test_scene_page_features():
    html, js = _text("index.html"), _text("scene.js")
    for needle in ('id="scene-box"', 'id="btn-scene"', 'SCENE_ON = QS.get("scene") !== "0"', "window.SCENE.update(window.SCENE_LAST)",
                   'replaying: TIMER !== null', '$("scene-box").hidden = true; $("btn-scene").hidden = true;',
                   '<script type="module" src="/scene.js"></script>', "body.present { height:100vh; overflow:hidden;"):
        assert needle in html, needle
    for needle in ("schematic, not to scale", "RF chain: tested separately,<br>see Results", "No frame in this scenario's journal",
                   "make2D(", 'QS.get("scene2d") !== "1"', "webglcontextlost", "renderer.dispose()", "setAnimationLoop(null)",
                   '"UDP over Wi-Fi<br>no radio"', '"simulated, no radio"'):
        assert needle in js, needle
    # The RF chain is drawn apart from the frame path: no route point uses the RF coordinates.
    route = js[js.index("function route("):js.index("function along(")]
    assert "rf" not in route


NODE = shutil.which("node")
CHECK = r"""
import { pathToFileURL } from "node:url"
import { readFileSync } from "node:fs"
const m = await import(pathToFileURL(process.argv[2]).href)
const views = JSON.parse(readFileSync(process.argv[3], "utf8")), out = []
for (const v of views) for (const s of v.scenarios) {
  const tl = m.buildTimeline(s, v.mode)
  const steps = s.journal.map((_, k) => m.stateAt(tl, k + 1).counts.received)
  out.push({ counts: tl.counts, matches: tl.matchesSummary, network: tl.network, steps,
             kinds: tl.events.map((e) => e.kind), origins: tl.events.map((e) => e.origin),
             empty: tl.slots.filter((x) => x.state === "empty").length, filled: tl.slots.filter((x) => x.state === "filled").length })
}
console.log(JSON.stringify(out))
"""


@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_scene_model_follows_the_recorded_journal(tmp_path):
    names = M.list_sessions()
    assert names, "no recorded session in demo/sessions/"
    views = [M.link_view(json.loads((M.SESSIONS_DIR / n).read_text(encoding="utf-8"))) for n in names]
    (tmp_path / "views.json").write_text(json.dumps(views), encoding="utf-8")
    (tmp_path / "check.mjs").write_text(CHECK, encoding="utf-8")
    res = subprocess.run([NODE, str(tmp_path / "check.mjs"), str(STATIC / "scene-model.js"), str(tmp_path / "views.json")],
                         capture_output=True, text=True, timeout=120)
    assert res.returncode == 0, res.stderr
    got = iter(json.loads(res.stdout))
    expect_kind = {"bad_tag": "forged", "replay": "replayed", "rollback": "replayed"}
    for v in views:
        for s in v["scenarios"]:
            g, rows = next(got), s["journal"]
            rej: dict[str, int] = {}
            for r in rows:
                if not r["accepted"]:
                    rej[r["verdict"]] = rej.get(r["verdict"], 0) + 1
            assert g["counts"] == {"received": len(rows), "accepted": sum(r["accepted"] for r in rows),
                                   "missing": sum(r["missing"] for r in rows), "rejected": rej}
            assert g["matches"] is True                                   # journal counts == stored summary of the session
            assert (g["counts"]["received"], g["counts"]["accepted"], g["counts"]["missing"]) == (s["received"], s["accepted"], s["missing"])
            assert g["network"] == v["mode"].startswith("NETWORK")
            assert g["steps"] == list(range(1, len(rows) + 1))           # one packet per journal row, in order
            assert g["kinds"] == ["accepted" if r["accepted"] else expect_kind.get(r["verdict"], "stopped") for r in rows]
            assert g["origins"] == ["attacker" if r["source"] == "attacker" else "satellite" for r in rows]
            assert g["empty"] == s["missing"] and g["filled"] == s["accepted"]   # missing frame: empty slot, no packet
