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

# A python.org framework interpreter on macOS trusts no CA store of its own, so
# every HTTPS call from a launchd context fails with CERTIFICATE_VERIFY_FAILED
# while the same code works in a shell. Point it at the bundle the system ships.
# `adventurekit.llm` also resolves this itself; this line covers anything else
# the job may run.
if [ -z "${SSL_CERT_FILE:-}" ] && [ -f /etc/ssl/cert.pem ]; then
  export SSL_CERT_FILE=/etc/ssl/cert.pem
fi

# launchd's environment is not the shell's, and `python3` on a stock PATH is not
# always one that can read a PDF. The resolver tests for the capability and the
# chosen interpreter goes in the log, so a conversion that could not read the
# book is never something you have to guess at.
# shellcheck source=pick-python.sh
. "$REPO/scripts/pick-python.sh"

PY="$(pick_python || true)"
if [ -z "$PY" ]; then
  echo "adventure-watch: no python3 here can import pymupdf, so a PDF cannot be read." >&2
  echo "adventure-watch: install it into one of these:" >&2
  pick_python_candidates | sed 's/^/  /' >&2
  echo "adventure-watch:   <python> -m pip install --user pymupdf" >&2
  exit 1
fi

echo "adventure-watch: $PY ($("$PY" -V 2>&1))"

"$PY" -m adventurekit inbox \
  --inbox "$REPO/adventures/inbox" \
  --done "$REPO/adventures/done" \
  --build "$REPO/build"
