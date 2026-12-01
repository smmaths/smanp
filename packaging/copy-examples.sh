#!/usr/bin/env bash
# Copy sample models into DEST (all *.smanp and examples/SuperDecisions/**).
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=/dev/null
source "$SCRIPT_DIR/common.sh"

DEST="${1:?Usage: copy-examples.sh DEST_DIR}"
ROOT="$(repo_root)"
SRC="$ROOT/examples"

mkdir -p "$DEST"
# Top-level .smanp packages
shopt -s nullglob
for f in "$SRC"/*.smanp; do
  cp -f "$f" "$DEST/"
done
shopt -u nullglob

# SuperDecisions import corpus (.sdmod + LICENSE + README)
if [[ -d "$SRC/SuperDecisions" ]]; then
  mkdir -p "$DEST/SuperDecisions"
  cp -a "$SRC/SuperDecisions/." "$DEST/SuperDecisions/"
fi

echo "Examples → $DEST"
find "$DEST" -type f | wc -l | awk '{print $1 " files"}'
