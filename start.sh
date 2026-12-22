#!/bin/sh
# One command to start Choir Practice:  ./start.sh
# Stop it with Control-C in this window (or ./stop.sh from another window).
cd "$(dirname "$0")" || exit 1

if [ -x .venv/bin/python ]; then
  PY=.venv/bin/python
elif python3 -c "import numpy" 2>/dev/null; then
  PY=python3
else
  echo "First start: setting up a private Python folder (.venv) and installing numpy (about 15 MB)..."
  python3 -m venv .venv || { echo "Could not create .venv. Is Python 3 installed?"; exit 1; }
  .venv/bin/pip install --no-cache-dir -r requirements.txt || { echo "Install failed. Are you online?"; exit 1; }
  PY=.venv/bin/python
fi

mkdir -p build
echo $$ > build/choir.pid
exec "$PY" -m choir_practice "$@"
