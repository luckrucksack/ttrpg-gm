#!/usr/bin/env bash
# adventure-watch.sh — what the launchd job runs when the inbox changes.
#
# Not a loop and not a timer: launchd watches the directory itself and starts
# this when it changes. Run it by hand any time; it is idempotent, so a second
# run over the same files converts nothing twice.

set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO"

mkdir -p adventures/inbox adventures/done

# The launchd job has no PATH of its own worth trusting.
export PATH="/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin:$PATH"

python3 -m adventurekit inbox \
  --inbox "$REPO/adventures/inbox" \
  --done "$REPO/adventures/done" \
  --build "$REPO/build"
