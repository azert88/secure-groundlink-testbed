"""Retry / skip logic of data/holdout_p2/fetch_robust.py with a fake client (no network, no held-out data)."""

import importlib.util
import sys
from pathlib import Path

import pytest
import requests

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("fetch_robust", ROOT / "data/holdout_p2/fetch_robust.py")
FR = importlib.util.module_from_spec(spec)
sys.modules["fetch_robust"] = FR
spec.loader.exec_module(FR)


class FakeClient:
    """download() fails for urls in `fail` (count per url; -1 = always), leaving a .part like the real client."""

    def __init__(self, fail: dict[str, int]):
        self.fail, self.calls, self.n_network_requests, self.network_api = dict(fail), [], 0, "https://fake/api"

    def download(self, url, dest, auth=False):
        self.calls.append(url)
        self.n_network_requests += 1
        dest = Path(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        if self.fail.get(url, 0) != 0:
            self.fail[url] -= 1
            Path(str(dest) + ".part").write_bytes(b"")
            raise requests.exceptions.ChunkedEncodingError("IncompleteRead(0 bytes read, 256 more expected)")
        dest.write_bytes(url.encode())
        return dest


def obs(i=1):
    return {"id": i, "norad_cat_id": 39444, "ground_station": 7, "start": "2026-11-23T06:00:00Z",
            "end": "2026-11-23T06:10:00Z", "payload": f"u/{i}/audio", "waterfall": f"u/{i}/wf",
            "demoddata": [{"payload_demod": f"u/{i}/d0"}, {"payload_demod": f"u/{i}/d1"}]}


def test_retry_then_success_uses_backoff(tmp_path):
    sleeps = []
    c = FR.RetryingClient(FakeClient({"u/1/d0": 2}), sleep=sleeps.append, log=lambda m: None)
    c.download("u/1/d0", tmp_path / "x")
    assert sleeps == [5, 15]


def test_retry_success_writes(tmp_path):
    sleeps = []
    c = FR.RetryingClient(FakeClient({"u/1/d0": 3}), sleep=sleeps.append, log=lambda m: None)
    d = c.download("u/1/d0", tmp_path / "x")
    assert sleeps == [5, 15, 45] and d.read_bytes() == b"u/1/d0" and not (tmp_path / "x.part").exists()


def test_give_up_after_three_retries(tmp_path):
    sleeps = []
    fake = FakeClient({"u/1/d0": -1})
    c = FR.RetryingClient(fake, sleep=sleeps.append, log=lambda m: None)
    with pytest.raises(FR.DownloadFailed) as e:
        c.download("u/1/d0", tmp_path / "x")
    assert sleeps == [5, 15, 45] and len(fake.calls) == 4
    assert "ChunkedEncodingError" in e.value.error and not (tmp_path / "x.part").exists()


def test_failed_observation_skipped_and_deleted(tmp_path):
    raw, manifest = tmp_path / "raw", {}
    c = FR.RetryingClient(FakeClient({"u/1/d1": -1}), sleep=lambda s: None, log=lambda m: None)
    st, fail = FR.fetch_observation(c, obs(1), raw, manifest)
    assert st is None and not (raw / "1").exists() and manifest == {}
    assert fail["status"] == "download_failed" and fail["url"] == "u/1/d1" and fail["norad"] == 39444
    assert "IncompleteRead" in fail["error"] and fail["time_utc"].endswith("Z")
    st2, fail2 = FR.fetch_observation(c, obs(2), raw, manifest)  # next observation continues normally
    assert fail2 is None and len(st2["_new_rows"]) == 5 and (raw / "2" / "demoddata" / "d1").exists()


def test_failures_roundtrip(tmp_path):
    p = tmp_path / "f.json"
    FR.save_failures({"1": {"status": "download_failed"}}, p)
    assert FR.load_failures(p) == {"1": {"status": "download_failed"}}
