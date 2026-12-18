#!/usr/bin/env bash
# pdf-to-cozyvtt.sh — a published adventure into a CozyVTT campaign, end to end.
#
# Usage: scripts/pdf-to-cozyvtt.sh path/to/adventure.pdf [campaign-name] [game-system] [profile]
#
# This used to be its own pipeline: MarkItDown, then a CozyVTT-flavoured LLM
# prompt, then an MCP import, with its own model id and its own truncation bug.
# It is a wrapper now. The extraction is `adventurekit`'s, shared with the
# Foundry path, so the two tables cannot disagree about what the book said.

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PDF_PATH="${1:-}"
CAMPAIGN_NAME="${2:-}"
GAME_SYSTEM="${3:-deltagreen}"
PROFILE="${4:-bugbear-rodeo}"

if [[ -z "$PDF_PATH" || ! -f "$PDF_PATH" ]]; then
  echo "Usage: $0 path/to/adventure.pdf [campaign-name] [game-system] [profile]"
  echo "Example: $0 ~/adventures/SomeBook.pdf ash-harbour deltagreen bugbear-rodeo"
  exit 2
fi
[[ -n "$CAMPAIGN_NAME" ]] || CAMPAIGN_NAME="$(basename "$PDF_PATH" | sed 's/\.[^.]*$//' | tr '[:upper:] ' '[:lower:]-')"

echo "=== PDF to CozyVTT ==="
echo "  pdf:      $PDF_PATH"
echo "  campaign: $CAMPAIGN_NAME"
echo "  system:   $GAME_SYSTEM"
echo "  profile:  $PROFILE"
echo

echo "[1/4] CozyVTT responding?"
curl -sf http://localhost:8080/health >/dev/null || {
  echo "  CozyVTT is not answering on :8080"
  echo "  start it: scripts/install-cozyvtt.sh"
  exit 1
}
echo "  yes"

echo
echo "[2/4] Campaign scaffold..."
cd "$REPO_ROOT"
./scripts/new-campaign-cozyvtt.sh "$CAMPAIGN_NAME" "$GAME_SYSTEM"

echo
echo "[3/4] Reading the adventure and rendering the import set..."
# One pipeline: source, extract, enrich, render. The CozyVTT backend is a
# backend, not a fork. Cards go to the campaign's npc-voices.md as they do for
# any other table.
python3 -m adventurekit convert "$PDF_PATH" \
  --system "$GAME_SYSTEM" \
  --backend cozyvtt \
  --campaign "$CAMPAIGN_NAME" \
  --name "$CAMPAIGN_NAME"

echo
echo "[4/4] Handing the import plan to the CozyVTT bridge..."
PLAN="$REPO_ROOT/build/$CAMPAIGN_NAME/render/cozyvtt/import-plan.json"
if [[ -f "$PLAN" ]]; then
  echo "  plan: $PLAN"
  echo "  run it with the CozyVTT bridge, then gate the install:"
  echo "    scripts/doctor-cozyvtt.sh $CAMPAIGN_NAME $PROFILE"
else
  echo "  no plan was rendered; see $REPO_ROOT/build/$CAMPAIGN_NAME/GAPS.md"
  exit 1
fi
