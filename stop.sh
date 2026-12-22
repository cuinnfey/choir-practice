#!/bin/sh
# Stops the app started by ./start.sh. Uses the saved process number, nothing else.
cd "$(dirname "$0")" || exit 1
if [ -f build/choir.pid ]; then
  kill "$(cat build/choir.pid)" 2>/dev/null && echo "Stopped."
  rm -f build/choir.pid
else
  echo "Not running (no build/choir.pid)."
fi
