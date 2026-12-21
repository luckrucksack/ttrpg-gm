#!/usr/bin/env bash
# Which python3 to run the pipeline with. Sourced, not executed.
#
# launchd, cron and a fresh login shell do not agree about PATH, and this machine
# has more than one python3 with different packages: Homebrew's 3.15 is first on a
# stock PATH and cannot import pymupdf, while the framework 3.14 further down can.
# A PDF dropped in the watched folder failed under the launchd job while the
# identical command worked by hand, so the interpreter is chosen by the
# capabilities the pipeline needs rather than by whatever PATH happens to find
# first.
#
# Two capabilities, because each failure is quiet in its own way:
#
#   pymupdf     without it the book cannot be opened, and the intake says so
#   TLS trust   without it every model call fails with CERTIFICATE_VERIFY_FAILED,
#               the extraction records the gaps, and the run reports success with
#               nothing in it. A python.org framework interpreter ships no CA
#               bundle until `pip install certifi` puts one where its own default
#               path already points.
#
# The TLS probe reads the interpreter's trust store rather than calling the
# network, so an offline machine still converts.
#
# Set ADVENTUREKIT_PYTHON to override the search.

pick_python_candidates() {
  printf '%s\n' \
    "${ADVENTUREKIT_PYTHON:-}" \
    "$(command -v python3 2>/dev/null || true)" \
    /usr/local/bin/python3 \
    /opt/homebrew/bin/python3 \
    "$HOME/.local/bin/python3" | grep -v '^$'
}

# Which capability a candidate is missing, for a refusal that names the gap rather
# than the symptom. Empty output means it has both.
pick_python_gaps() {
  local candidate="$1" gaps=""
  "$candidate" -c "import pymupdf" 2>/dev/null || gaps="$gaps cannot-read-pdfs"
  "$candidate" -c "import ssl, sys; sys.exit(0 if ssl.create_default_context().cert_store_stats().get('x509_ca') else 1)" \
    2>/dev/null || gaps="$gaps has-no-tls-trust-store"
  printf '%s' "${gaps# }"
}

# Echo the first candidate that can do both. Return 1 if none can, so the caller
# decides whether that is fatal and says so in its own words.
pick_python() {
  local candidate
  while IFS= read -r candidate; do
    [ -x "$candidate" ] || continue
    if [ -z "$(pick_python_gaps "$candidate")" ]; then
      printf '%s' "$candidate"
      return 0
    fi
  done < <(pick_python_candidates)
  return 1
}
