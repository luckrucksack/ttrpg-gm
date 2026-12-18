#!/usr/bin/env bash
# install-adventure-watch.sh — install (or remove) the inbox watcher.
#
# Usage: scripts/install-adventure-watch.sh [--remove] [--status]
#
# A launchd WatchPaths job on adventures/inbox: launchd starts the job when the
# directory changes, so there is no timer, no polling and no cron. The job runs
# scripts/adventure-watch.sh, which runs `python3 -m adventurekit inbox`.
#
# The settings it uses are in adventures/inbox.json (and adventures/inbox.local.json,
# which is gitignored). Set the campaign there and the voice cards land in the
# campaign's npc-voices.md.

set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LABEL="com.ttrpg.adventure-inbox"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
DOMAIN="gui/$(id -u)"

case "${1:-}" in
  --remove)
    launchctl bootout "$DOMAIN/$LABEL" 2>/dev/null || true
    rm -f "$PLIST"
    echo "removed $LABEL"
    exit 0
    ;;
  --status)
    if launchctl print "$DOMAIN/$LABEL" >/dev/null 2>&1; then
      echo "$LABEL is loaded"
      launchctl print "$DOMAIN/$LABEL" | grep -E 'state|path|runs' | sed 's/^/  /'
    else
      echo "$LABEL is not loaded"
    fi
    exit 0
    ;;
  --help|-h)
    sed -n '2,13p' "$0"
    exit 0
    ;;
  "") ;;
  *) echo "unknown option: $1" >&2; exit 2 ;;
esac

mkdir -p "$REPO/adventures/inbox" "$REPO/adventures/done" "$HOME/Library/LaunchAgents"

cat > "$PLIST" <<PLIST_END
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>$LABEL</string>
  <key>ProgramArguments</key>
  <array>
    <string>/bin/bash</string>
    <string>$REPO/scripts/adventure-watch.sh</string>
  </array>
  <key>WatchPaths</key>
  <array>
    <string>$REPO/adventures/inbox</string>
  </array>
  <key>RunAtLoad</key>
  <true/>
  <key>ThrottleInterval</key>
  <integer>30</integer>
  <key>StandardOutPath</key>
  <string>$REPO/adventures/watch.log</string>
  <key>StandardErrorPath</key>
  <string>$REPO/adventures/watch.log</string>
</dict>
</plist>
PLIST_END

launchctl bootout "$DOMAIN/$LABEL" 2>/dev/null || true
launchctl bootstrap "$DOMAIN" "$PLIST"
echo "installed $LABEL"
echo "  watches: $REPO/adventures/inbox"
echo "  runs:    $REPO/scripts/adventure-watch.sh"
echo "  log:     $REPO/adventures/watch.log"
echo "  status:  scripts/install-adventure-watch.sh --status"
