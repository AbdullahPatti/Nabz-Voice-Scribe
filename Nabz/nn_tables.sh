#!/bin/bash
# Score every note run, then print the Nabz-Note tables (dev = Hadi, test = Merab + Nouman) and phone estimates.
# Usage: bash nn_tables.sh dev|test  run_tag:size ...   (size for phone_estimate.py: 0.8b, 2b, 4b-q40, ...)
cd "$(dirname "$0")"
PY=.venv/Scripts/python.exe
G=$1; shift
A=avx2_ft-s250-q8_ur_t4; B=avx2_base-q8_ur_t4
$PY score_note.py > /dev/null 2>&1
$PY drug_check.py > /dev/null 2>&1
for spec in "$@"; do est+=("${A}__${spec}"); done
$PY rerun_tables.py e2e --group "$G" --witness $B --runs $(for s in "$@"; do echo "${A}__${s%%:*}"; done)
$PY phone_estimate.py --runs "${est[@]}"
