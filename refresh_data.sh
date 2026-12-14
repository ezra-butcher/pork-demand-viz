#!/usr/bin/env bash
# Daily cron script: re-pull the USDA LMR pork cutout reports and FRED series and
# replace data/data.json when the new file passes basic checks. LM_PK602 (daily)
# publishes every trading day and the weekly reports on Mondays/Fridays, so a
# daily run picks up each release by the next morning. A full pull takes a few
# minutes (about 100 datamart requests).
#
# Runs relative to the repo checkout it lives in and logs to ~/logs (no crontab
# redirect needed; never redirect into /var/log from a user crontab). Example:
#   30 5 * * * /path/to/repo/refresh_data.sh
#
# No restart: serve.py reads data.json on every request.
#
# Defaults assume Podman (aliased as docker), which requires the fully qualified
# localhost/ image name and --pull=never for local-only images.

set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
IMAGE="${PORK_DEMAND_IMAGE:-localhost/pork-demand-viz:latest}"
DATA_DIR="$REPO_DIR/data"
OUT="$DATA_DIR/data.json"
NEW="$DATA_DIR/data_new.json"

LOG_DIR="${REFRESH_LOG_DIR:-$HOME/logs}"
mkdir -p "$LOG_DIR" "$DATA_DIR"
exec > >(tee -a "$LOG_DIR/pork-demand-viz-refresh.log") 2>&1

# One run at a time: a manual run during the cron window must not collide
exec 9>"$DATA_DIR/.refresh.lock"
if ! flock -n 9; then
    echo "[$(date -Iseconds)] Another refresh is already running, exiting"
    exit 0
fi

echo "[$(date -Iseconds)] Fetching pork cutout data"
rm -f "$NEW"
docker run --rm --pull=never \
    -v "$DATA_DIR:/app/data:rw" \
    "$IMAGE" \
    python build_data.py data/data_new.json

# Sanity checks: every source present with at least as many rows as before, and
# the CPI/population series non-empty. A failed check keeps the old file.
python3 - "$OUT" "$NEW" <<'EOF'
import json, sys
old_path, new_path = sys.argv[1], sys.argv[2]
new = json.load(open(new_path))
for k in ("cpi", "pop"):
    if not new.get(k):
        sys.exit(f"check failed: {k} is empty")
try:
    old = json.load(open(old_path))
except FileNotFoundError:
    old = {"sources": {}}
for name, rows in old["sources"].items():
    got = len(new["sources"].get(name, []))
    if got < len(rows):
        sys.exit(f"check failed: {name} has {got} rows, previously {len(rows)}")
for name, rows in new["sources"].items():
    if not rows:
        sys.exit(f"check failed: {name} is empty")
    was = len(old["sources"].get(name, []))
    print(f"  {name}: {len(rows)} rows (+{len(rows) - was}), latest {rows[-1][0]}")
EOF

if [[ -f "$OUT" ]] && cmp -s <(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); d.pop("built"); print(json.dumps(d, sort_keys=True))' "$OUT") \
                            <(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); d.pop("built"); print(json.dumps(d, sort_keys=True))' "$NEW"); then
    rm -f "$NEW"
    echo "[$(date -Iseconds)] No new data, nothing to do"
    exit 0
fi

# Same directory, so the rename is atomic: a request never sees a partial file
mv -f "$NEW" "$OUT"
echo "[$(date -Iseconds)] data.json updated"
