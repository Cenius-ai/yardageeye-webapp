#!/usr/bin/env bash
# YardageEye - non-interactive end-to-end demo recorded by the platform.
# Usage: bash demo.sh
# Nothing here prompts, needs the network, or touches a real quilt shelf:
# the whole run works against a throwaway store under a temp directory.
set -euo pipefail
cd "$(dirname "$0")"

PY="python3"
APP="yardageeye.py"
WORKDIR="$(mktemp -d)"
export YARDAGEEYE_STORE="$WORKDIR/yardageeye-demo.json"

section() {
    printf '\n\033[1;38;2;79;122;193m== %s ==\033[0m\n' "$1"
}

run() {
    printf '\n$ %s\n' "$*"
    "$@"
}

run_expecting_failure() {
    printf '\n$ %s\n' "$*"
    set +e
    "$@"
    local status=$?
    set -e
    printf '(exit %s)\n' "$status"
}

cleanup() {
    rm -rf "$WORKDIR"
}
trap cleanup EXIT

section "YardageEye - quilt fabric stock, cut lists, restock flags"
run "$PY" "$APP" --version
printf 'demo store: %s\n' "$YARDAGEEYE_STORE"
printf 'run "%s %s --help" at any time for flags and a worked example.\n' "$PY" "$APP"

section "Help first: every command is documented"
run "$PY" "$APP" --help

section "A read never creates the store file"
run "$PY" "$APP" list
if [ -e "$YARDAGEEYE_STORE" ]; then
    printf 'unexpected: list created the store\n'
    exit 1
fi
printf '(no store file was created)\n'

section "Stock the shelf with bolts by colorway"
run "$PY" "$APP" add --colorway "Kona Sky" --yards 3
run "$PY" "$APP" add --colorway "Kona Snow" --yards 1.75
run "$PY" "$APP" add --colorway "Bella Solid Charcoal" --yards 6
run "$PY" "$APP" add --colorway "Grunge Matcha" --yards 0.7 --low 1.5
run "$PY" "$APP" add --colorway "Ruby Star Pindot Cream" --yards 2.25
run "$PY" "$APP" add --colorway "Northcott Toscana Olive" --yards 4.5

section "Case and spelling: one bolt per colorway"
run "$PY" "$APP" add --colorway "kona sky" --yards 2

section "The shelf"
run "$PY" "$APP" list

section "Cut list from block dimensions"
run "$PY" "$APP" cutlist --block 12x12 --grid 2x2 --count 3

section "Cut list with a stock check: OK"
run "$PY" "$APP" cutlist --block 12x12 --grid 2x2 --count 3 --check --colorway "Kona Sky"

section "Cut list with a stock check: SHORT (exit 2 is reserved for this)"
run_expecting_failure "$PY" "$APP" cutlist --block 12x12 --grid 4x4 --count 12 --check --colorway "Grunge Matcha"

section "Cut fabric off a bolt"
run "$PY" "$APP" use --colorway "Kona Sky" --yards 4.5
run_expecting_failure "$PY" "$APP" use --colorway "Kona Sky" --yards 99
run_expecting_failure "$PY" "$APP" use --colorway "Mystery Linen" --yards 1

section "Low-yardage restock flags"
run "$PY" "$APP" low

section "Restock and watch the flag clear"
run "$PY" "$APP" restock --colorway "Grunge Matcha" --yards 4
run "$PY" "$APP" restock --colorway "Kona Sky" --yards 3
run "$PY" "$APP" low

section "Defaults: usable width, seam allowance, low threshold"
run "$PY" "$APP" config
run "$PY" "$APP" config --wof 44 --seam 0.125 --low 3
run "$PY" "$APP" low

section "Bad geometry is a user error (exit 1), never a verdict"
run_expecting_failure "$PY" "$APP" cutlist --block 10x10 --grid 3x3 --count 1
run "$PY" "$APP" cutlist --help

section "Scriptable output: --json"
run "$PY" "$APP" list --json
run "$PY" "$APP" cutlist --block 12x12 --grid 2x2 --count 3 --check --colorway "Kona Sky" --json

section "Exit-code contract"
printf '0  success, or an OK stock verdict\n'
printf '1  user or validation error (nothing written)\n'
printf '2  SHORT stock verdict from cutlist --check\n'
printf '\nTry it yourself:\n'
printf '  python3 %s add --colorway "Kona Sky" --yards 3\n' "$APP"
printf '  python3 %s cutlist --block 12x12 --grid 2x2 --count 3 --check --colorway "Kona Sky"\n' "$APP"
