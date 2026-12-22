#!/bin/sh
# Swaps in a new Choir Practice.app that the engine already downloaded, checked and put next to the old one.
# usage: update_swap.sh <pid of the old app> <installed app> <new app>
# Started by the window program (a copy of this file in /tmp), which then quits. Log: ~/Library/Logs/Choir Practice/update.log
PID=$1; OLD=$2; NEW=$3
DIR=$(dirname "$OLD"); NAME=$(basename "$OLD" .app)
BAK="$DIR/.$NAME.previous.app"      # the old app, kept until the new one has started once (the new app removes it)
LOGDIR="$HOME/Library/Logs/Choir Practice"; mkdir -p "$LOGDIR"
log() { echo "$(date '+%Y-%m-%d %H:%M:%S') $*" >> "$LOGDIR/update.log"; }
launch() {
  if [ -n "${CHOIR_HOME:-}" ]; then /usr/bin/open -n --env "CHOIR_HOME=$CHOIR_HOME" --env "HOME=$HOME" "$1"   # tests only
  else /usr/bin/open -n "$1"; fi
}
i=0
while kill -0 "$PID" 2>/dev/null && [ "$i" -lt 60 ]; do sleep 0.5; i=$((i+1)); done
if kill -0 "$PID" 2>/dev/null; then log "old app did not quit; nothing changed"; exit 1; fi
if [ ! -d "$NEW" ]; then log "new app missing; reopening old"; launch "$OLD"; exit 1; fi
rm -rf "$BAK"
if ! mv "$OLD" "$BAK"; then log "could not move old app away; nothing changed"; rm -rf "$NEW"; launch "$OLD"; exit 1; fi
if mv "$NEW" "$OLD"; then log "swapped $OLD (old kept as $BAK)"
else mv "$BAK" "$OLD"; log "could not move new app in; old app put back"; fi
launch "$OLD"
