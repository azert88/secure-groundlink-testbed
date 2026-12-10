#!/usr/bin/env bash
# Download dev audio (retries every 5 min while SatNOGS is down), prepare, cross-validate. Resumable.
# Usage, from the repo root:  PY=~/.cache/groundlink-dl/venv/bin/python bash dl/run_all.sh
set -e
PY=${PY:-.venv/bin/python}
for round in $(seq 1 144); do
  echo "== download round $round $(date +%H:%M)"
  "$PY" dl/fetch.py && break
  [ "$round" = 144 ] && { echo "SatNOGS still unavailable after 12 h"; exit 1; }
  sleep 300
done
echo "== prepare $(date +%H:%M)"
"$PY" dl/prep.py --workers 4
echo "== train and evaluate $(date +%H:%M)"
"$PY" -u dl/train_eval.py
echo "== done $(date +%H:%M)"
