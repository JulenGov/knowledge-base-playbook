#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
OUTPUT_PATH="${1:-${TMPDIR:-/tmp}/graph-kb-demo-snapshot.xml}"

if command -v repomix >/dev/null 2>&1; then
  PACKER=(repomix)
elif command -v npx >/dev/null 2>&1; then
  PACKER=(npx --yes repomix)
else
  echo "Repomix is not installed and npx is unavailable." >&2
  exit 1
fi

"${PACKER[@]}" "$ROOT_DIR" \
  --style xml \
  --output "$OUTPUT_PATH" \
  --include ".github/**,docs/**,src/**,scripts/**,bin/**,assets/**,README.md,LICENSE,NOTICE.md,pyproject.toml,.gitignore,.repomixignore"

LOCAL_PATH_MARKER="$(printf '/%s/' Users)"
WORKSPACE_PATH_MARKER="$(printf '/%s/%s/' Workspace Users)"
ADB_HOST_MARKER="$(printf '%s-' ad b)"
if rg -n -i -P \
  '(dapi[a-z0-9]{20,}|ghp_[a-z0-9]{20,}|github_pat_[a-z0-9_]{20,}|[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\\.[A-Za-z]{2,})' \
  "$OUTPUT_PATH" \
  || rg -n -F -e "$LOCAL_PATH_MARKER" -e "$WORKSPACE_PATH_MARKER" -e "$ADB_HOST_MARKER" "$OUTPUT_PATH"; then
  echo "Snapshot failed the credential/path scan: $OUTPUT_PATH" >&2
  exit 1
fi

echo "Personal snapshot written: $OUTPUT_PATH"
wc -c "$OUTPUT_PATH"
