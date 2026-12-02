"""Resumable held-out download that survives files the SatNOGS server cannot deliver (P2-41). Run by the user.

    .venv\\Scripts\\python data\\holdout_p2\\fetch_robust.py

Same selection, files, manifest and reports as `fetch_holdout.py --full` (it reuses the Phase 1 downloader
functions unchanged), plus:
- a failing file is retried 3 times with backoff 5 s, 15 s, 45 s (on top of the client's own retries);
- if it still fails, the observation is skipped: its folder (partial and complete files, none of them in
  the manifest yet) is deleted, it is recorded as "download_failed" (URL, error, UTC time) in
  data/holdout_p2/download/failures.json, and the next observation is processed.
Reporting rule (not a change of the signed selection rule): an observation that cannot be downloaded is
excluded from the held-out set and reported, with counts per satellite. Failed observations are retried on
every rerun; one that succeeds later is removed from failures.json.
No held-out content is opened: only URLs, paths, sizes and hashes.
"""

from __future__ import annotations

import json
import shutil
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import requests
import yaml

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "data"))
sys.path.insert(0, str(HERE))

import download_satnogs as DS  # noqa: E402  (Phase 1 downloader, unchanged)
from fetch_holdout import merged_config  # noqa: E402

BACKOFF_S = (5, 15, 45)
RETRYABLE = (requests.RequestException, OSError)
FAILURES = HERE / "download" / "failures.json"


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class DownloadFailed(Exception):
    def __init__(self, url: str, error: str):
        super().__init__(f"{url}: {error}")
        self.url, self.error = url, error


class RetryingClient:
    """Proxy around SatnogsClient: download() retried with backoff; everything else delegated."""

    def __init__(self, client, backoff=BACKOFF_S, sleep=time.sleep, log=lambda m: print(m, file=sys.stderr)):
        self._client, self._backoff, self._sleep, self._log = client, tuple(backoff), sleep, log

    def __getattr__(self, name):
        return getattr(self._client, name)

    def download(self, url: str, dest, auth: bool = False):
        for attempt in range(len(self._backoff) + 1):
            try:
                return self._client.download(url, dest, auth)
            except RETRYABLE as e:
                err = f"{type(e).__name__}: {e}"
                Path(str(dest) + ".part").unlink(missing_ok=True)
                if attempt == len(self._backoff):
                    raise DownloadFailed(url, err) from e
                wait = self._backoff[attempt]
                self._log(f"[retry] {url} failed ({err}); retry {attempt + 1}/{len(self._backoff)} in {wait} s")
                self._sleep(wait)


def fetch_observation(client: RetryingClient, o: dict, raw_dir: Path, manifest: dict) -> tuple[dict | None, dict | None]:
    """(stats, None) on success; (None, failure record) after deleting the observation's files."""
    try:
        return DS.download_observation(client, o, raw_dir, manifest), None
    except DownloadFailed as e:
        shutil.rmtree(Path(raw_dir) / str(o["id"]), ignore_errors=True)
        return None, {"obs_id": o["id"], "norad": o["norad_cat_id"], "status": "download_failed",
                      "url": e.url, "error": e.error, "time_utc": utc_now()}


def load_failures(path: Path = FAILURES) -> dict[str, dict]:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def save_failures(failures: dict[str, dict], path: Path = FAILURES) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(failures, indent=1, sort_keys=True), encoding="utf-8")


def main() -> int:
    cfg = merged_config()
    merged = HERE / "config_merged.yaml"
    merged.write_text(yaml.safe_dump(cfg, sort_keys=False), encoding="utf-8")
    api, dl = cfg["satnogs"], cfg["download"]
    base = DS.SatnogsClient(api, cfg["paths"]["api_cache_dir"], token=DS.load_token(api["env_file"], api["token_env_var"]))
    base.network_api = api["network_api"]
    client = RetryingClient(base)
    report_dir = Path(dl["report_dir"])
    report_dir.mkdir(parents=True, exist_ok=True)

    selection = DS.build_selection(client, cfg)
    todo = [o for obs in selection.values() for o in obs]
    raw_dir, manifest_path = Path(dl["raw_dir"]), Path(dl["manifest"])
    manifest = DS.load_manifest(manifest_path)
    failures = load_failures()
    stats = []
    for i, o in enumerate(todo, 1):
        st, fail = fetch_observation(client, o, raw_dir, manifest)
        if fail:
            failures[str(o["id"])] = fail
            save_failures(failures)
            print(f"[B] {i}/{len(todo)} obs {o['id']} ({o['norad_cat_id']}): DOWNLOAD FAILED, skipped ({fail['url']})",
                  file=sys.stderr)
            continue
        DS.append_manifest(manifest_path, st.pop("_new_rows"))
        if failures.pop(str(o["id"]), None):
            save_failures(failures)
        stats.append(st)
        print(f"[B] {i}/{len(todo)} obs {st['obs_id']} ({st['norad']}): {st['n_requests']} requests, "
              f"{st['bytes_downloaded'] / 1e6:.2f} MB, {st['seconds']} s", file=sys.stderr)
    DS.append_data_md(Path(dl["data_md"]), "full", stats)

    per_sat = {str(n): {"selected": len(obs), "downloaded": sum(1 for o in obs if str(o["id"]) not in failures),
                        "download_failed": sum(1 for o in obs if str(o["id"]) in failures)}
               for n, obs in selection.items()}
    report = {"mode": "full", "finished_utc": utc_now(), "observations": stats, "per_satellite": per_sat,
              "download_failed": sorted(failures), "projection_full": DS.project(stats, selection, float(api["min_request_interval_s"]))}
    report["projection_full"]["over_limit"] = report["projection_full"]["total"]["hours"] > dl["max_projected_hours"]
    (report_dir / "full_report.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(json.dumps(per_sat, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
