#!/usr/bin/env bash
# doctor-cozyvtt.sh — health check for CozyVTT AI GM setup

set -euo pipefail

CAMPAIGN="${1:-}"
PROFILE="${2:-bugbear-rodeo}"

if [[ -z "$CAMPAIGN" ]]; then
  echo "Usage: $0 CAMPAIGN [PROFILE]"
  echo "Example: $0 test-cozyvtt-campaign bugbear-rodeo"
  exit 1
fi

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CAMPAIGN_DIR="$REPO_ROOT/campaigns/$CAMPAIGN"

echo "CozyVTT AI GM health check"
echo "  profile: $PROFILE"
echo "  campaign: $CAMPAIGN"
echo ""

PASS=0
FAIL=0

check() {
  local name="$1"
  shift
  local cmd="$*"
  if eval "$cmd" >/dev/null 2>&1; then
    echo "  PASS $name"
    PASS=$((PASS + 1))
  else
    echo "  FAIL $name"
    FAIL=$((FAIL + 1))
  fi
}

check "hermes on PATH" command -v hermes
check "profile exists" test -d "$HOME/.hermes/profiles/$PROFILE"
check "model set" hermes -p "$PROFILE" config get model.default

# CozyVTT MCP bridge
check "cozyvtt bridge exists" test -f "$REPO_ROOT/bridge/cozyvtt/launch_cozyvtt_mcp.py"
check "cozyvtt venv exists" test -d "$REPO_ROOT/bridge/cozyvtt/.venv"

# Campaign scaffold
check "campaign dir exists" test -d "$CAMPAIGN_DIR"
check "engine.json present" test -f "$CAMPAIGN_DIR/engine.json"
check "game-system.json present" test -f "$CAMPAIGN_DIR/game-system.json"
check "experiences.jsonl present" test -f "$CAMPAIGN_DIR/experiences.jsonl"
check "location_cards.jsonl present" test -f "$CAMPAIGN_DIR/location_cards.jsonl"
check "offscreen-ledger.md present" test -f "$CAMPAIGN_DIR/offscreen-ledger.md"
check "npc-dossiers.md present" test -f "$CAMPAIGN_DIR/npc-dossiers.md"

# Config checks
check "COZYVTT_URL in profile config" eval "hermes -p \"$PROFILE\" config get mcp_servers.cozyvtt.env.COZYVTT_URL"
check "COZYVTT_EMAIL in profile config" eval "hermes -p \"$PROFILE\" config get mcp_servers.cozyvtt.env.COZYVTT_EMAIL"
check "COZYVTT_PASSWORD in profile config" eval "hermes -p \"$PROFILE\" config get mcp_servers.cozyvtt.env.COZYVTT_PASSWORD"
check "COZYVTT_CAMPAIGN_ID in profile config" eval "hermes -p \"$PROFILE\" config get mcp_servers.cozyvtt.env.COZYVTT_CAMPAIGN_ID"

# CozyVTT reachability (if URL is not placeholder)
COZYVTT_URL=$(hermes -p "$PROFILE" config get mcp_servers.cozyvtt.env.COZYVTT_URL 2>/dev/null || echo "")
if [[ "$COZYVTT_URL" != "http://localhost:8899" && -n "$COZYVTT_URL" ]]; then
  check "CozyVTT responds" curl -sf "$COZYVTT_URL/health"
else
  echo "  SKIP CozyVTT reachability (using placeholder URL)"
fi

# Worldengine
check "worldengine runs" eval "python3 -m worldengine status \"$CAMPAIGN\""

echo ""
if [[ $FAIL -eq 0 ]]; then
  echo "CozyVTT AI GM check PASSED."
  exit 0
else
  echo "CozyVTT AI GM check FAILED ($FAIL failures, $PASS passes)."
  exit 1
fi