#!/usr/bin/env bash
set -e

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"

echo "=============================================================================="
echo "Student Academic Performance & Course Recommendation System"
echo "MySQL DBMS Mini-Project (24CS520 / 24CS58L) - SJCE Mysuru"
echo "=============================================================================="
echo
echo "Starting Flask web presentation server on http://localhost:5000 ..."
echo "Press Ctrl+C in this terminal to stop the server."
echo

if command -v xdg-open >/dev/null 2>&1; then
    xdg-open "http://localhost:5000" >/dev/null 2>&1 &
elif command -v open >/dev/null 2>&1; then
    open "http://localhost:5000" >/dev/null 2>&1 &
fi

python "${SCRIPT_DIR}/app.py"
