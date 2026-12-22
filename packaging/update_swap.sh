#!/bin/sh
# Swaps in a new Choir Practice.app that the engine already downloaded, checked and put next to the old one,
# then waits for the new app to say it really started. If it does not, the old app is put back.
# usage: update_swap.sh <pid of the old app> <installed app> <new app>
# Started by the window program (a copy of this file in /tmp), which then quits. Log: ~/Library/Logs/Choir Practice/update.log
PID=$1; OLD=$2; NEW=$3
DIR=$(dirname "$OLD"); NAME=$(basename "$OLD" .app)
BAK="$DIR/.$NAME.previous.app"      # the old app, kept until the new one has started (removed here, or by the engine later)
FAILED="$DIR/.$NAME.failed.app"
LOGDIR="$HOME/Library/Logs/Choir Practice"; mkdir -p "$LOGDIR"
MARK="$LOGDIR/started"              # written by the new engine after its page has loaded and /api/state has answered
NOTICE="$LOGDIR/rollback_notice.txt" # read by the old app after a rollback and shown on its page
WAIT=${CHOIR_SWAP_WAIT:-60}         # seconds to wait for the marker (the variable exists for tests)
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
if [ -e "$BAK" ]; then log "could not remove the old backup; nothing changed"; rm -rf "$NEW"; launch "$OLD"; exit 1; fi
rm -f "$MARK"
if ! mv "$OLD" "$BAK"; then log "could not move old app away; nothing changed"; rm -rf "$NEW"; launch "$OLD"; exit 1; fi
if mv "$NEW" "$OLD"; then touch "$BAK"; log "swapped $OLD (old kept as $BAK)"
else mv "$BAK" "$OLD"; log "could not move new app in; old app put back"; launch "$OLD"; exit 1; fi
launch "$OLD"
i=0
while [ ! -f "$MARK" ] && [ "$i" -lt $((WAIT * 2)) ]; do sleep 0.5; i=$((i+1)); done
if [ -f "$MARK" ]; then rm -rf "$BAK"; log "new app started; old backup removed"; exit 0; fi
log "new app did not report started within ${WAIT}s; putting the old version back"
pkill -f "$OLD/Contents/"; sleep 2; pkill -9 -f "$OLD/Contents/"
rm -rf "$FAILED"
if mv "$OLD" "$FAILED" && mv "$BAK" "$OLD"; then
  rm -rf "$FAILED"
  echo "The update did not work, so I put your old version back." > "$NOTICE"
  log "old version put back"
else
  [ -d "$OLD" ] || mv "$FAILED" "$OLD"
  log "could not put the old version back; it is kept as $BAK"
fi
launch "$OLD"
