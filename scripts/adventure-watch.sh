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

# The pipeline reads its extraction key from the environment. This install keeps
# it in the Hermes profile's .env, and which profile that is is a fact about this
# machine, so it is named here, in the consumer, rather than in the library. Point
# ADVENTUREKIT_ENV_FILE elsewhere to use a different key file.
export ADVENTUREKIT_ENV_FILE="${ADVENTUREKIT_ENV_FILE:-$HOME/.hermes/profiles/ttrpg/.env}"

# launchd's environment is not the shell's, and `python3` on a stock PATH is not
# always one that can read a PDF. The resolver tests for the capability and the
# chosen interpreter goes in the log, so a conversion that could not read the
# book is never something you have to guess at.
# shellcheck source=pick-python.sh
. "$REPO/scripts/pick-python.sh"

PY="$(pick_python || true)"
if [ -z "$PY" ]; then
  echo "adventure-watch: no python3 here can both read a PDF and verify a certificate." >&2
  echo "adventure-watch: what each candidate is missing:" >&2
  while IFS= read -r candidate; do
    [ -x "$candidate" ] || continue
    printf '  %-32s %s\n' "$candidate" "$(pick_python_gaps "$candidate")" >&2
  done < <(pick_python_candidates)
  echo "adventure-watch:   <python> -m pip install --user pymupdf certifi" >&2
  exit 1
fi

echo "adventure-watch: $PY ($("$PY" -V 2>&1))"

"$PY" -m adventurekit inbox \
  --inbox "$REPO/adventures/inbox" \
  --done "$REPO/adventures/done" \
  --build "$REPO/build"
