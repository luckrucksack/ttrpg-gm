#!/usr/bin/env bash
# install-foundry-host.sh — install (or remove) the Foundry host job.
#
# Usage: scripts/install-foundry-host.sh [--remove] [--status] [--check]
#
# The job starts Foundry through bridge/foundry/foundry-host-shim.mjs rather
# than the app's main.js, so the license check sees the host the license was
# signed for even after the Mac is renamed. Installing it from deploy/ keeps
# that argument in one place, and the script proves the result instead of
# printing "installed": the plist it just wrote must name the shim, and the
# server must answer "/" with something other than a redirect to /license.
#
# --check answers the same question without changing anything, for a doctor run.

set -uo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LABEL="com.hermes.foundryvtt"
SRC="$REPO/deploy/$LABEL.plist"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
DOMAIN="gui/$(id -u)"
SHIM="$REPO/bridge/foundry/foundry-host-shim.mjs"
URL="${FOUNDRY_URL:-http://localhost:30000}"

pass() { printf '  \033[32mPASS\033[0m %s\n' "$1"; }
fail() { printf '  \033[31mFAIL\033[0m %s\n' "$1"; fails=$((fails + 1)); }
info() { printf '       %s\n' "$1"; }
fails=0

program_arg() {
  /usr/libexec/PlistBuddy -c 'Print :ProgramArguments:1' "$1" 2>/dev/null || true
}

# 0 licence accepted, 1 refused (redirects to /license), 2 not answering
licence_state() {
  local target
  target="$(curl -s -o /dev/null --max-time 5 -w '%{redirect_url}' "$URL/" 2>/dev/null)" || return 2
  [ -n "$target" ] || return 2
  case "$target" in
    */license) return 1 ;;
    *) return 0 ;;
  esac
}

check() {
  local arg rc status

  if [ ! -f "$PLIST" ]; then
    fail "$LABEL is not installed ($PLIST)"
  else
    arg="$(program_arg "$PLIST")"
    if [ "$arg" = "$SHIM" ]; then
      pass "job starts the shim"
    else
      fail "job starts ${arg:-nothing}; a renamed Mac stops every world launching"
    fi
  fi

  if launchctl print "$DOMAIN/$LABEL" >/dev/null 2>&1; then
    pass "$LABEL is loaded"
  else
    fail "$LABEL is not loaded"
  fi

  rc=0
  licence_state || rc=$?
  case "$rc" in
    0) pass "licence accepted (\"/\" does not redirect to /license)" ;;
    1) fail "licence refused: \"/\" redirects to /license" ;;
    *) fail "Foundry is not answering on $URL" ;;
  esac

  status="$(curl -s --max-time 5 "$URL/api/status" 2>/dev/null || true)"
  [ -n "$status" ] && info "world: $status"

  return "$fails"
}

case "${1:-}" in
  --remove)
    launchctl bootout "$DOMAIN/$LABEL" 2>/dev/null || true
    rm -f "$PLIST"
    echo "removed $LABEL (Foundry will not start again until it is reinstalled)"
    exit 0
    ;;
  --status)
    launchctl print "$DOMAIN/$LABEL" 2>/dev/null | grep -E 'state|pid|program =' | sed 's/^/  /' \
      || echo "$LABEL is not loaded"
    exit 0
    ;;
  --check)
    check
    exit $?
    ;;
  --help|-h)
    sed -n '2,13p' "$0"
    exit 0
    ;;
  "") ;;
  *) echo "unknown option: $1" >&2; exit 2 ;;
esac

[ -f "$SRC" ] || { echo "missing $SRC" >&2; exit 2; }
arg="$(program_arg "$SRC")"
[ "$arg" = "$SHIM" ] || {
  echo "$SRC names $arg, not the shim; refusing to install a job that will fail" >&2
  exit 2
}

mkdir -p "$HOME/Library/LaunchAgents"
cp "$SRC" "$PLIST"

# launchctl bootout returns before launchd has released the label, and a
# bootstrap that lands in that window fails with "Input/output error" and leaves
# Foundry down. Wait for the label to go, then bootstrap with a few retries.
launchctl bootout "$DOMAIN/$LABEL" 2>/dev/null || true
for _ in $(seq 1 20); do
  launchctl print "$DOMAIN/$LABEL" >/dev/null 2>&1 || break
  sleep 0.5
done

loaded=0
for wait in 0 1 2 3; do
  sleep "$wait"
  if launchctl bootstrap "$DOMAIN" "$PLIST" 2>/dev/null; then loaded=1; break; fi
done
if [ "$loaded" -ne 1 ]; then
  echo "$LABEL did not load; Foundry is NOT running." >&2
  echo "retry: launchctl bootstrap $DOMAIN $PLIST" >&2
  exit 2
fi

echo "installed $LABEL"
info "starts: $SHIM"
info "log:    $HOME/.hermes/logs/foundry.log"

# launchd reports "running" while the world is still loading and the port is
# closed, so wait for the server itself, not for the job's state.
for _ in $(seq 1 30); do
  licence_state >/dev/null 2>&1 && break
  sleep 2
done

check
exit $?
