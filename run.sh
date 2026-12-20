#!/bin/sh
set -e
cd "$(dirname "$0")"
PY=${PY:-.venv/bin/python}
$PY src/fetch.py
$PY src/parse.py
$PY src/analyze.py > /dev/null
$PY -m pytest -q tests
