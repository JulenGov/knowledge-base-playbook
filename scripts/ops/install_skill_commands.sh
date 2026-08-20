#!/usr/bin/env bash
set -euo pipefail

if [[ "${1:-}" != "" ]]; then
  ROOT_DIR="$(cd "$1" && pwd)"
else
  ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
fi
BIN_DIR="${HOME}/.local/bin"

if [[ ! -d "$ROOT_DIR/bin" ]]; then
  echo "Invalid repo path: $ROOT_DIR (missing bin/)" >&2
  exit 1
fi

mkdir -p "$BIN_DIR"

for cmd in network_overview corpus_search community_search community_get document_get related_docs token_econ_report; do
  ln -sfn "$ROOT_DIR/bin/$cmd" "$BIN_DIR/$cmd"
done

for shell_rc in "$HOME/.zshrc" "$HOME/.bashrc"; do
  if [[ -f "$shell_rc" ]] && ! grep -q 'export PATH="$HOME/.local/bin:$PATH"' "$shell_rc"; then
    printf '\nexport PATH="$HOME/.local/bin:$PATH"\n' >> "$shell_rc"
  fi
done

echo "Installed skill commands to $BIN_DIR"
echo "Open a new shell (or run: source ~/.zshrc) to use: corpus_search, community_search, community_get, document_get, network_overview, related_docs, token_econ_report"
