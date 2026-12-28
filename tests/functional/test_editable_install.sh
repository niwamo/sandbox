#!/usr/bin/env bash
# An editable install (`pip install -e .`) finds the repo's images/.
set -eu

repo=$(cd "$(dirname "$0")/../.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

python3 -m venv "$tmp/venv"
"$tmp/venv/bin/pip" install --quiet -e "$repo"

# in an empty dir, the repo's images/ is the only image root
mkdir "$tmp/cwd"
cd "$tmp/cwd"
unset SANDBOX_IMAGES_DIR
out=$("$tmp/venv/bin/sb" claude --dry-run)

case "$out" in
    *niwamo/claude:latest*) echo "PASS: $0" ;;
    *) echo "FAIL: $0: expected niwamo/claude:latest in: $out" >&2; exit 1 ;;
esac
