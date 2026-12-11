"""Stand-in for ssh / scp / a local python child in tests/test_mission.py. Never contacts a host, never transmits.

Appends its argv (JSON) to $FAKE_SSH_LOG, then plays the first entry of $FAKE_SSH_SCRIPT (a JSON file: list of
[substring, step]) whose substring occurs in the space-joined argv. Step keys (all optional):
  sleep_before, sleep_after (s), stdout (list of lines), line_delay (s between stdout lines), stderr (list of lines),
  rc (exit code),
  write_after (flag name: write `write` to the path that follows this flag in argv),
  mkdir_last (create the directory named by the last argv item: scp -r stand-in).
No match: exit 0 silently.
"""

import json
import os
import sys
import time
from pathlib import Path

argv = sys.argv[1:]
joined = " ".join(argv)
with open(os.environ["FAKE_SSH_LOG"], "a", encoding="utf-8") as f:
    f.write(json.dumps(argv) + "\n")
script = json.loads(Path(os.environ["FAKE_SSH_SCRIPT"]).read_text(encoding="utf-8"))
step = next((s for sub, s in script if sub in joined), {})
time.sleep(step.get("sleep_before", 0))
for line in step.get("stdout", []):
    print(line, flush=True)
    time.sleep(step.get("line_delay", 0))
for line in step.get("stderr", []):
    print(line, file=sys.stderr, flush=True)
if step.get("write_after"):
    p = Path(argv[argv.index(step["write_after"]) + 1])
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(step["write"], encoding="utf-8")
if step.get("mkdir_last"):
    Path(argv[-1]).mkdir(parents=True, exist_ok=True)
time.sleep(step.get("sleep_after", 0))
sys.exit(step.get("rc", 0))
