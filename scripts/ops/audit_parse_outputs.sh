#!/usr/bin/env bash
# Provenance: adapted from patterns in nuthatch by Julen Gamboa.
# Source repository: https://github.com/evoclock/nuthatch

set -euo pipefail

ROOT_DIR="${1:-.}"
cd "$ROOT_DIR"

RAW_DIR="inputs/public_dfe/raw"
PARSED_DIR="outputs/public_dfe/parsed_markdown"
TRIAGE_CSV="outputs/public_dfe/triage_manifest.csv"
SUMMARY_JSON="outputs/public_dfe/parse_summary.json"

[[ -d "$RAW_DIR" ]] || { echo "error: missing $RAW_DIR" >&2; exit 1; }
[[ -d "$PARSED_DIR" ]] || { echo "error: missing $PARSED_DIR" >&2; exit 1; }
[[ -f "$TRIAGE_CSV" ]] || { echo "error: missing $TRIAGE_CSV" >&2; exit 1; }
[[ -f "$SUMMARY_JSON" ]] || { echo "error: missing $SUMMARY_JSON" >&2; exit 1; }

raw_files=$(find "$RAW_DIR" -type f | wc -l | tr -d ' ')
parsed_files=$(find "$PARSED_DIR" -type f -name '*.md' | wc -l | tr -d ' ')
triage_rows=$(( $(wc -l < "$TRIAGE_CSV") - 1 ))
failed_rows=$(awk -F, 'NR>1 && tolower($15)!="true"{c++} END{print c+0}' "$TRIAGE_CSV")

min_size=$(find "$PARSED_DIR" -type f -name '*.md' -exec wc -c {} + | awk 'NR>1 && $2!="total"{if(min==""||$1<min)min=$1} END{print min+0}')
max_size=$(find "$PARSED_DIR" -type f -name '*.md' -exec wc -c {} + | awk 'NR>1 && $2!="total"{if($1>max)max=$1} END{print max+0}')
lt_1kb=$(find "$PARSED_DIR" -type f -name '*.md' -exec wc -c {} + | awk 'NR>1 && $2!="total" && $1<1000{c++} END{print c+0}')

echo "parse_summary_json=$(cat "$SUMMARY_JSON")"
echo "raw_files=$raw_files"
echo "parsed_files=$parsed_files"
echo "triage_rows=$triage_rows"
echo "failed_rows=$failed_rows"
echo "min_parsed_bytes=$min_size"
echo "max_parsed_bytes=$max_size"
echo "parsed_lt_1kb=$lt_1kb"

echo "routes_breakdown:"
awk -F, 'NR>1{c[$11]++} END{for (k in c) print k","c[k]}' "$TRIAGE_CSV" | sort

echo "failed_samples:"
awk -F, 'NR==1{next} tolower($15)!="true"{print $3","$4","$11","$16}' "$TRIAGE_CSV" | head -10
