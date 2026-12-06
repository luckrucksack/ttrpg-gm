#!/usr/bin/env bash
# setup.sh — kept for old links. The real installer is install.sh, which creates
# the profile, registers skills, configures the vendored bridge, and verifies it.
set -euo pipefail
exec "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/install.sh" "$@"
