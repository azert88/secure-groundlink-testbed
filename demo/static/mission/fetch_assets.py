"""Download the optional assets of Mission control (decision P2-62). The OPERATOR runs this, once, with internet:

    .venv\\Scripts\\python demo\\static\\mission\\fetch_assets.py            (add --list to only print the plan)

1. three.js add-ons (MIT), from the npm package three@0.170.0 only, the version of the three.module.min.js vendored by
   P2-61: OrbitControls and the bloom passes, plus the files they import. Checks, in order, each one fatal:
   the registry names exactly https://registry.npmjs.org/three/-/three-0.170.0.tgz; the tarball matches the
   registry's sha512 integrity; its build/three.module.min.js has the SHA-256 recorded for the vendored copy
   (tests/test_demo_scene.py). Written byte-exact to demo/static/vendor/addons/ (.gitattributes: -text), with
   addons/SHA256SUMS.txt (sha256sum format, plus the tarball URL and integrity) and addons/LICENSE.txt (the package's).
2. NASA images (public domain) and OFL fonts, to demo/static/mission/assets/<name>; URL, zip member, licence, size and
   SHA-256 are appended to assets/SOURCES.txt.

A dropped connection is retried on the same URL (TRIES). Otherwise it
STOPS at the first problem, with the reason and the URL: a URL that fails (HTTP error, no more tries), a file that is not
what it should be (an HTML page instead of a JPEG, ...), a SHA-256 that differs from the one already recorded in
SOURCES.txt (or pinned in ASSETS), an npm check above. There is no replacement source: each file has one URL. Fix the
URL by hand (or ask), then run again. Files already verified are kept, so a run resumes where it stopped.

NASA / font URLs: all downloaded on 2026-12-11. NASA's former server
eoimages.gsfc.nasa.gov no longer answered; the same files are on assets.science.nasa.gov (user decision). Day and
clouds are linked from science.nasa.gov pages; the night URL was inferred from its former path.
Their SHA-256 are not known in advance: the first verified download records it (trust on first use), later runs must
match it. To pin one beforehand, put it in the Asset's sha256 field. Standard library only. Nothing is downloaded when this is imported.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
import posixpath
import re
import sys
import tarfile
import time
import urllib.error
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEST = HERE / "assets"
VENDOR = HERE.parent / "vendor"
UA = "mission-control-asset-fetch/1.0"
MAX_BYTES = 80 * 1024 * 1024             # refuse anything larger (a zip of fonts is a few MB, a texture < 20 MB)
TRIES = 8                                # per URL: NASA's server drops many connections (seen 2026-12-11)
RETRY_WAIT_S = 2                         # times the try number


class FetchError(RuntimeError):
    """Stop: the message says what failed, the URL, and what to do."""


def main_exit_code(e: FetchError) -> int:
    return 2


@dataclass(frozen=True)
class Asset:
    name: str                            # path under assets/ (fixed here, never taken from a download)
    url: str                             # the only source of this file
    licence: str
    member: str | None = None            # regex of the zip member to extract, None = the download itself
    sha256: str | None = None            # expected SHA-256 if known in advance; None = record it on first download


NASA_PD = "NASA Earth Observatory / Visible Earth, public domain (credit NASA)"
NASA = "https://assets.science.nasa.gov/content/dam/science/esd/eo"     # Earth Observatory files since the move
ASSETS = [
    Asset("textures/earth_day.jpg",
          f"{NASA}/images/bmng/bmng-topography-bathymetry/december/world.topo.bathy.200412.3x5400x2700.jpg",
          f"{NASA_PD}: Blue Marble Next Generation, December 2004"),
    Asset("textures/earth_night.jpg",
          f"{NASA}/images/imagerecords/144000/144898/BlackMarble_2016_01deg.jpg",
          f"{NASA_PD}: Black Marble 2016"),
    Asset("textures/earth_clouds.jpg",
          f"{NASA}/content-feature/bluemarble/images/cloud_combined_2048.jpg",
          f"{NASA_PD}: Blue Marble clouds"),
    Asset("fonts/Inter.woff2", "https://github.com/rsms/inter/releases/download/v4.1/Inter-4.1.zip",
          "SIL Open Font License 1.1 (OFL), Inter by Rasmus Andersson", r"(^|/)web/InterVariable\.woff2$"),
    Asset("fonts/Inter-LICENSE.txt", "https://github.com/rsms/inter/releases/download/v4.1/Inter-4.1.zip",
          "SIL Open Font License 1.1 (OFL), Inter licence text", r"(^|/)LICENSE\.txt$"),
    Asset("fonts/JetBrainsMono.woff2",
          "https://github.com/JetBrains/JetBrainsMono/releases/download/v2.304/JetBrainsMono-2.304.zip",
          "SIL Open Font License 1.1 (OFL), JetBrains Mono", r"(^|/)webfonts/JetBrainsMono-Regular\.woff2$"),
    Asset("fonts/JetBrainsMono-OFL.txt",
          "https://github.com/JetBrains/JetBrainsMono/releases/download/v2.304/JetBrainsMono-2.304.zip",
          "SIL Open Font License 1.1 (OFL), JetBrains Mono licence text", r"(^|/)OFL\.txt$"),
]

THREE_VERSION = "0.170.0"
THREE_META = f"https://registry.npmjs.org/three/{THREE_VERSION}"
THREE_TARBALL = f"https://registry.npmjs.org/three/-/three-{THREE_VERSION}.tgz"
THREE_CORE_SHA256 = "08fd7545d13d2c7fb65ab691530a802dafefd638596501854f267d0fb13c39e7"   # P2-61 vendored copy
THREE_ENTRIES = ["controls/OrbitControls.js", "postprocessing/EffectComposer.js", "postprocessing/RenderPass.js",
                 "postprocessing/UnrealBloomPass.js", "postprocessing/OutputPass.js"]    # what scene.js imports


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def utc() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _read_once(url: str, opener) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with opener(req, timeout=60) as r:
        data = r.read(MAX_BYTES + 1)
        size = (getattr(r, "headers", None) or {}).get("Content-Length")
    if size and len(data) < min(int(size), MAX_BYTES + 1):          # read(n) returns a cut file without an error
        raise ConnectionError(f"incomplete: {len(data)} of {size} bytes")
    return data


def _get(url: str, opener, cache: dict, log=print) -> bytes:
    """One URL. A dropped connection is retried on the same URL; an HTTP error (404, ...) stops at once."""
    for n in range(1, TRIES + 1):
        if url in cache:
            break
        try:
            data = _read_once(url, opener)
        except urllib.error.HTTPError as e:
            raise FetchError(f"download failed: HTTP {e.code} {e.reason}\n  URL: {url}") from e
        except Exception as e:                       # noqa: BLE001 - every failure ends in a stop, with the URL
            if n == TRIES:
                raise FetchError(f"download failed after {TRIES} tries: {type(e).__name__}: {e}\n  URL: {url}") from e
            log(f"connection dropped (try {n} of {TRIES}), same URL again in {RETRY_WAIT_S * n} s: {url}")
            time.sleep(RETRY_WAIT_S * n)
            continue
        if len(data) > MAX_BYTES:
            raise FetchError(f"larger than {MAX_BYTES // 2**20} MB, refused\n  URL: {url}")
        cache[url] = data
    return cache[url]


# ------------------------------------------------------------------------------------------- NASA images, OFL fonts
def recorded(dest: Path) -> dict[str, str]:
    """name -> sha256 of the files already listed in SOURCES.txt (the first verified download)."""
    p = dest / "SOURCES.txt"
    out: dict[str, str] = {}
    if p.exists():
        for line in p.read_text(encoding="utf-8").splitlines():
            parts = line.split("\t")
            if len(parts) >= 2 and not line.startswith("#"):
                out.setdefault(parts[0], parts[1])
    return out


def _member(zip_bytes: bytes, pattern: str, url: str) -> tuple[str, bytes]:
    try:
        with zipfile.ZipFile(io.BytesIO(zip_bytes)) as z:
            names = [n for n in z.namelist() if re.search(pattern, n) and ".." not in n.split("/")]
            if not names:
                raise FetchError(f"no member of the zip matches {pattern}\n  URL: {url}")
            return names[0], z.read(names[0])
    except zipfile.BadZipFile as e:
        raise FetchError(f"not a zip file (the URL may serve an HTML page)\n  URL: {url}") from e


def check_kind(name: str, data: bytes) -> str | None:
    """None if the bytes look like the file named, else why not."""
    if name.endswith(".jpg"):
        return None if data[:3] == b"\xff\xd8\xff" else "not a JPEG (the URL may serve an HTML page)"
    if name.endswith(".woff2"):
        return None if data[:4] == b"wOF2" else "not a WOFF2 font"
    if name.endswith(".txt"):
        return None if b"open font license" in data.lower() else "not the OFL licence text"
    return None


def fetch(dest: Path = DEST, assets: list[Asset] = ASSETS, opener=urllib.request.urlopen, log=print) -> list[dict]:
    """Download, check, record. Raises FetchError at the first problem (nothing is written for that file)."""
    dest = Path(dest)
    have = recorded(dest)
    cache: dict[str, bytes] = {}
    results = []
    for a in assets:
        target = dest / a.name
        want = a.sha256 or have.get(a.name)
        if target.exists() and want == sha256(target.read_bytes()):
            results.append({"name": a.name, "status": "present"})
            log(f"present    {a.name}")
            continue
        data = _get(a.url, opener, cache, log)
        member = None
        if a.member:
            member, data = _member(data, a.member, a.url)
        why = check_kind(a.name, data)
        if why:
            raise FetchError(f"{a.name}: {why}\n  URL: {a.url}")
        digest = sha256(data)
        if want and digest != want:
            raise FetchError(f"{a.name}: SHA-256 {digest} differs from the expected {want} "
                             f"({'pinned in ASSETS' if a.sha256 else 'recorded in SOURCES.txt'})\n  URL: {a.url}")
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(target.suffix + ".part")
        tmp.write_bytes(data)
        tmp.replace(target)
        if a.name not in have:
            new = not (dest / "SOURCES.txt").exists()
            with open(dest / "SOURCES.txt", "a", encoding="utf-8") as f:
                if new:
                    f.write("# name\tsha256\tbytes\turl\tzip member\tlicence\tdownloaded (UTC)\n")
                f.write("\t".join([a.name, digest, str(len(data)), a.url, member or "-", a.licence, utc()]) + "\n")
            have[a.name] = digest
        results.append({"name": a.name, "status": "downloaded", "sha256": digest, "bytes": len(data)})
        log(f"downloaded {a.name}  {len(data)} bytes  sha256 {digest}")
    return results


# ------------------------------------------------------------------------------------------- three.js add-ons (npm)
_IMPORT = re.compile(r"""(?:\bfrom\s*|\bimport\s*\(?\s*)['"]([^'"]+)['"]""")


def _addon_closure(read) -> dict[str, bytes]:
    """THREE_ENTRIES and every file they import (relative imports, inside examples/jsm). 'three' is the only bare
    import allowed (served by the importmap)."""
    out: dict[str, bytes] = {}
    todo = list(THREE_ENTRIES)
    while todo:
        rel = todo.pop()
        if rel in out:
            continue
        data = read(rel)
        out[rel] = data
        for spec in _IMPORT.findall(data.decode("utf-8", "replace")):
            if spec == "three":
                continue
            if not spec.startswith("."):
                raise FetchError(f"examples/jsm/{rel} imports '{spec}': only 'three' and relative files are served")
            dep = posixpath.normpath(posixpath.join(posixpath.dirname(rel), spec))
            if dep.startswith("../") or dep.startswith("/"):
                raise FetchError(f"examples/jsm/{rel} imports '{spec}', outside examples/jsm")
            todo.append(dep)
    return out


def fetch_three(vendor: Path = VENDOR, opener=urllib.request.urlopen, log=print,
                core_sha256: str = THREE_CORE_SHA256) -> dict:
    vendor = Path(vendor)
    add = vendor / "addons"
    sums_p = add / "SHA256SUMS.txt"
    if sums_p.exists():
        rows = [ln.split("  ", 1) for ln in sums_p.read_text(encoding="utf-8").splitlines()
                if ln and not ln.startswith("#")]
        if rows and all((add / r).exists() and sha256((add / r).read_bytes()) == h for h, r in rows):
            log(f"present    three.js add-ons ({len(rows)} files, SHA256SUMS.txt verified)")
            return {"status": "present", "files": len(rows)}
    cache: dict[str, bytes] = {}
    try:
        meta = json.loads(_get(THREE_META, opener, cache, log))
    except ValueError as e:
        raise FetchError(f"npm registry answer is not JSON\n  URL: {THREE_META}") from e
    dist = meta.get("dist") or {}
    if meta.get("version") != THREE_VERSION or dist.get("tarball") != THREE_TARBALL:
        raise FetchError(f"npm registry names tarball {dist.get('tarball')!r} for version {meta.get('version')!r}; "
                         f"only {THREE_TARBALL} is accepted\n  URL: {THREE_META}")
    integ = str(dist.get("integrity", ""))
    if not integ.startswith("sha512-"):
        raise FetchError(f"npm registry gives no sha512 integrity for three@{THREE_VERSION}\n  URL: {THREE_META}")
    tgz = _get(THREE_TARBALL, opener, cache, log)
    if base64.b64encode(hashlib.sha512(tgz).digest()).decode() != integ[len("sha512-"):]:
        raise FetchError(f"tarball does not match the registry's sha512 integrity {integ}\n  URL: {THREE_TARBALL}")
    try:
        tar = tarfile.open(fileobj=io.BytesIO(tgz), mode="r:gz")
    except tarfile.TarError as e:
        raise FetchError(f"tarball cannot be read: {e}\n  URL: {THREE_TARBALL}") from e
    with tar:
        def member(path: str) -> bytes:
            try:
                f = tar.extractfile(f"package/{path}")
            except KeyError:
                f = None
            if f is None:
                raise FetchError(f"package/{path} is missing from the tarball\n  URL: {THREE_TARBALL}")
            return f.read()
        core = sha256(member("build/three.module.min.js"))
        if core != core_sha256:
            raise FetchError(f"build/three.module.min.js in the tarball has SHA-256 {core}, not the vendored "
                             f"{core_sha256}: not the same three.js\n  URL: {THREE_TARBALL}")
        files = _addon_closure(lambda rel: member(f"examples/jsm/{rel}"))
        licence = member("LICENSE")
    for rel, data in files.items():                  # write only once every check passed
        t = add / rel
        t.parent.mkdir(parents=True, exist_ok=True)
        tmp = t.with_suffix(".part")
        tmp.write_bytes(data)
        tmp.replace(t)
    (add / "LICENSE.txt").write_bytes(licence)
    head = [f"# three.js add-ons from the npm package three@{THREE_VERSION} (MIT, see LICENSE.txt), {utc()}",
            f"# tarball: {THREE_TARBALL}", f"# integrity (npm registry, verified): {integ}",
            f"# build/three.module.min.js in the tarball: sha256 {core} (= demo/static/vendor/three.module.min.js)",
            "# sha256  path under demo/static/vendor/addons/ (= package/examples/jsm/)"]
    sums_p.write_text("\n".join(head + [f"{sha256(d)}  {r}" for r, d in sorted(files.items())]) + "\n",
                      encoding="utf-8", newline="\n")
    log(f"downloaded three.js add-ons: {len(files)} files, tarball integrity and core SHA-256 verified")
    return {"status": "downloaded", "files": len(files)}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--list", action="store_true", help="print what would be downloaded, download nothing")
    a = ap.parse_args(argv)
    if a.list:
        print(f"three.js add-ons {THREE_ENTRIES} (+ their imports)\n    {THREE_TARBALL}\n    MIT")
        for x in ASSETS:
            print(f"{x.name}\n    {x.url}{f'  (zip member {x.member})' if x.member else ''}\n    {x.licence}")
        return 0
    try:
        fetch_three()
        fetch()
    except FetchError as e:
        print(f"\nSTOPPED: {e}\nNo other source was tried. Check the URL by hand (or ask), fix it in fetch_assets.py, "
              "then run again: files already verified are kept.", file=sys.stderr)
        return main_exit_code(e)
    print("all files verified; restart mission control to use them")
    return 0


if __name__ == "__main__":
    sys.exit(main())
