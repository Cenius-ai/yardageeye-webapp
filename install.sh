#!/usr/bin/env bash
# YardageEye setup: install project dependencies, prove the CLI imports, EXIT.
# It never installs system packages, never needs sudo and never starts anything
# long-running. Run with: bash install.sh
set -euo pipefail
cd "$(dirname "$0")"

PYTHON="${PYTHON:-python3}"

echo "==> Python"
"$PYTHON" --version

echo "==> Upgrading pip, setuptools and wheel"
"$PYTHON" -m pip install --upgrade pip setuptools wheel

echo "==> Installing project dependencies (requirements.txt)"
"$PYTHON" -m pip install -r requirements.txt

echo "==> Installing the optional console entry point (pip install -e .)"
if "$PYTHON" -m pip install -e . --no-build-isolation; then
    echo "    the 'yardageeye' command is on PATH (optional: python3 yardageeye.py always works)"
else
    echo "    warning: editable install failed; use: python3 yardageeye.py <command>" >&2
fi

echo "==> Import self-check"
"$PYTHON" -c "import yardageeye"

echo "==> CLI smoke check"
"$PYTHON" yardageeye.py --version
"$PYTHON" yardageeye.py --help > /dev/null

echo
echo "Setup complete. YardageEye needs no store file to start:"
echo "  python3 yardageeye.py list"
echo "  python3 yardageeye.py add --colorway \"Kona Sky\" --yards 3"
echo "Try the full tour with:"
echo "  bash demo.sh"
echo "Run the tests with:"
echo "  python3 -m pytest"
