#!/usr/bin/env bash
# doctor.sh — prove the AI GM install actually works, and fail loudly where it
# does not. Exit 0 only when every required check passes.
#
# Usage: scripts/doctor.sh [--profile NAME] [--foundry-url URL] [--campaign NAME]

set -uo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PROFILE="${PROFILE:-ttrpg}"
FOUNDRY_URL="${FOUNDRY_URL:-http://localhost:30000}"
CAMPAIGN="${CAMPAIGN:-}"
VERBOSE=0

while [ $# -gt 0 ]; do
  case "$1" in
    --profile) PROFILE="$2"; shift 2 ;;
    --foundry-url) FOUNDRY_URL="$2"; shift 2 ;;
    --campaign) CAMPAIGN="$2"; shift 2 ;;
    --verbose) VERBOSE=1; shift ;;
    -h|--help) sed -n '2,9p' "$0"; exit 0 ;;
    *) echo "unknown option: $1" >&2; exit 2 ;;
  esac
done

fails=0
pass() { printf '  \033[32mPASS\033[0m %s\n' "$1"; }
fail() { printf '  \033[31mFAIL\033[0m %s\n' "$1"; fails=$((fails + 1)); }
info() { printf '       %s\n' "$1"; }

echo "AI GM health check"
echo "  profile: $PROFILE"
echo "  foundry: $FOUNDRY_URL"
[ -n "$CAMPAIGN" ] && echo "  campaign: $CAMPAIGN"
echo

# --- Hermes ------------------------------------------------------------------
if command -v hermes >/dev/null 2>&1; then
  pass "hermes on PATH ($(hermes --version 2>/dev/null | head -1))"
else
  fail "hermes not on PATH"
  echo "AI GM check FAILED"; exit 1
fi

if hermes profile show "$PROFILE" >/dev/null 2>&1; then
  pass "profile exists"
else
  fail "profile '$PROFILE' does not exist"
  echo "AI GM check FAILED"; exit 1
fi

ENV_PATH="$(hermes -p "$PROFILE" config env-path 2>/dev/null | tail -1)"

# --- Skills ------------------------------------------------------------------
skill_count="$(hermes -p "$PROFILE" skills list 2>/dev/null | grep -Ec 'ttrpg-|foundry-vtt')"
if [ "$skill_count" -ge 9 ]; then
  pass "doctrine skills registered ($skill_count)"
else
  fail "only $skill_count doctrine skills registered; expected at least 9"
  info "re-run: scripts/install.sh --profile $PROFILE"
fi

# --- Skill sync ---------------------------------------------------------------
if [ -x "$REPO/scripts/sync-skills.sh" ]; then
  if bash "$REPO/scripts/sync-skills.sh" --check --profile "$PROFILE" >/dev/null 2>&1; then
    pass "installed skills match the repo"
  else
    fail "installed skills drifted from the repo"
    info "run: scripts/sync-skills.sh --profile $PROFILE"
  fi
fi

# --- Model -------------------------------------------------------------------
model="$(hermes -p "$PROFILE" config get model.default 2>/dev/null | tail -1)"
if [ -n "$model" ] && [ "$model" != "None" ]; then
  pass "model set ($model)"
else
  fail "no model set for the profile"
  info "run: hermes -p $PROFILE setup"
fi

# --- Secrets -----------------------------------------------------------------
if [ -f "$ENV_PATH" ] && grep -q '^MCP_FOUNDRY_PASSWORD=.\+' "$ENV_PATH"; then
  pass "MCP_FOUNDRY_PASSWORD present"
else
  fail "MCP_FOUNDRY_PASSWORD missing in $ENV_PATH"
fi

# --- MCP config ---------------------------------------------------------------
if hermes -p "$PROFILE" config get mcp_servers.foundry.command >/dev/null 2>&1; then
  pass "Foundry MCP server configured"
else
  fail "Foundry MCP server not configured"
  info "re-run: scripts/install.sh --profile $PROFILE"
fi

# --- Foundry -----------------------------------------------------------------
code="$(curl -s -o /dev/null -w '%{http_code}' --max-time 8 "$FOUNDRY_URL/" 2>/dev/null || echo 000)"
if [ "$code" != "000" ]; then
  pass "Foundry responds (HTTP $code)"
else
  fail "Foundry not reachable at $FOUNDRY_URL"
fi

# --- Bridge ------------------------------------------------------------------
if [ -x "$REPO/bridge/check.sh" ] || [ -f "$REPO/bridge/check.sh" ]; then
  out="$(HERMES_PROFILE_ENV="$ENV_PATH" FOUNDRY_URL="$FOUNDRY_URL" bash "$REPO/bridge/check.sh" 2>&1)"
  if [ $? -eq 0 ]; then
    pass "$(printf '%s\n' "$out" | grep -o 'bridge live.*' | head -1)"
  else
    fail "bridge check failed"
    [ "$VERBOSE" -eq 1 ] && printf '%s\n' "$out" | sed 's/^/       /'
  fi
else
  fail "bridge/check.sh missing"
fi

# --- World reader -------------------------------------------------------------
if node "$REPO/bridge/foundry/read-world.cjs" list journals >/dev/null 2>&1; then
  pass "world reader works (journals readable from the world data)"
else
  fail "world reader cannot list journals"
fi

# --- Adventure pipeline -------------------------------------------------------
# PDF in, importable module out. The pipeline checks its own install (PDF reader,
# node, the pack writer, the Foundry library it needs, the extraction key, both
# backends, an IR round trip); this line is the gate, not a summary of it.
if [ -f "$REPO/adventurekit/__main__.py" ]; then
  # Same interpreter choice the watcher makes. `python3` on a stock PATH is not
  # always one that can read a PDF, and this gate is the one that would notice.
  # shellcheck source=pick-python.sh
  . "$REPO/scripts/pick-python.sh"
  AK_PY="$(pick_python || true)"
  # The key lives in the profile's .env. The pipeline takes that path from the
  # environment; resolving which profile is this script's job, not the library's.
  AK_ENV="${ADVENTUREKIT_ENV_FILE:-$ENV_PATH}"
  if [ -z "$AK_PY" ]; then
    fail "no python3 here can import pymupdf"
    info "install it: python3 -m pip install --user pymupdf"
    printf '%s\n' "$(pick_python_candidates)" | sed 's/^/       tried /'
  elif out="$(cd "$REPO" && ADVENTUREKIT_ENV_FILE="$AK_ENV" "$AK_PY" -m adventurekit doctor 2>&1)"; then
    pass "adventure pipeline ready ($(printf '%s\n' "$out" | tail -1))"
  else
    fail "adventure pipeline not ready"
    printf '%s\n' "$out" | sed 's/^/       /'
  fi
else
  fail "adventurekit missing from the repo"
fi

# --- Campaign ----------------------------------------------------------------
if [ -n "$CAMPAIGN" ]; then
  d="$REPO/campaigns/$CAMPAIGN"
  missing=0
  for f in README.md gm-notes.md timeline.md offscreen-ledger.md scenario.yaml npc-voices.md npc-dossiers.md play-state.json engine.json; do
    [ -f "$d/$f" ] || missing=$((missing + 1))
  done
  if [ -d "$d" ] && [ "$missing" -eq 0 ]; then
    pass "campaign scaffold present"
  else
    fail "campaign scaffold incomplete at $d"
  fi

  # Location cards — ensure they exist for every adventure location
  if [ -f "$d/locations.txt" ]; then
    loc_count=$(grep -c '^[^#]' "$d/locations.txt" 2>/dev/null || echo 0)
    card_file="$d/location_cards.jsonl"
    if [ -f "$card_file" ]; then
      card_loc_count=$(wc -l < "$card_file" 2>/dev/null || echo 0)
      if [ "$card_loc_count" -ge "$loc_count" ]; then
        pass "location cards present ($card_loc_count cards for $loc_count locations)"
      else
        fail "location cards incomplete ($card_loc_count of $loc_count locations)"
        info "run: python3 -m worldengine location prep $CAMPAIGN --from-file $d/locations.txt"
      fi
    else
      fail "location cards missing; expected $loc_count locations"
      info "run: python3 -m worldengine location prep $CAMPAIGN --from-file $d/locations.txt"
    fi
  fi
fi

echo
if [ "$fails" -eq 0 ]; then
  echo "AI GM check PASSED."
  exit 0
else
  echo "AI GM check FAILED: $fails problem(s)."
  exit 1
fi
