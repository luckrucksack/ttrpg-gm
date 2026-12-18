#!/usr/bin/env bash
# Which python3 to run the pipeline with. Sourced, not executed.
#
# launchd, cron and a fresh login shell do not agree about PATH, and this machine
# has more than one python3 with different packages: Homebrew's 3.15 is first on a
# stock PATH and cannot import pymupdf, while the framework 3.14 further down can.
# A PDF dropped in the watched folder failed under the launchd job while the
# identical command worked by hand, so the interpreter is chosen by the capability
# the pipeline needs rather than by whatever PATH happens to find first.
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

# Echo the first candidate that can import pymupdf. Return 1 if none can, so the
# caller decides whether that is fatal and says so in its own words.
pick_python() {
  local candidate
  while IFS= read -r candidate; do
    [ -x "$candidate" ] || continue
    if "$candidate" -c "import pymupdf" 2>/dev/null; then
      printf '%s' "$candidate"
      return 0
    fi
  done < <(pick_python_candidates)
  return 1
}
