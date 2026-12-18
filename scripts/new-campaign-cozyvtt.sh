#!/usr/bin/env bash
# new-campaign-cozyvtt.sh — scaffold a CozyVTT campaign for the AI GM
# Usage: ./scripts/new-campaign-cozyvtt.sh CAMPAIGN_NAME [GAME_SYSTEM]

set -euo pipefail

CAMPAIGN_NAME="${1:-}"
GAME_SYSTEM="${2:-delta-green}"

if [[ -z "$CAMPAIGN_NAME" ]]; then
  echo "Usage: $0 CAMPAIGN_NAME [GAME_SYSTEM]"
  echo "Example: $0 my-campaign delta-green"
  exit 1
fi

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CAMPAIGN_DIR="$REPO_ROOT/campaigns/$CAMPAIGN_NAME"
GAME_SYSTEM_FILE="$REPO_ROOT/templates/cozyvtt/game-systems/$GAME_SYSTEM.json"

if [[ ! -f "$GAME_SYSTEM_FILE" ]]; then
  echo "Game system not found: $GAME_SYSTEM_FILE"
  echo "Available systems:"
  ls "$REPO_ROOT/templates/cozyvtt/game-systems/" 2>/dev/null || echo "  (none)"
  exit 1
fi

if [[ -d "$CAMPAIGN_DIR" ]]; then
  echo "Campaign already exists: $CAMPAIGN_DIR"
  exit 1
fi

echo "Creating campaign: $CAMPAIGN_NAME (game system: $GAME_SYSTEM)"

mkdir -p "$CAMPAIGN_DIR"

# Copy the game system package to the campaign for reference
cp "$GAME_SYSTEM_FILE" "$CAMPAIGN_DIR/game-system.json"

# Create the worldengine engine.json (shared with Foundry version)
cat > "$CAMPAIGN_DIR/engine.json" <<'ENGINE'
{
  "schema": 1,
  "campaign": "__CAMPAIGN_NAME__",
  "clock": {
    "at": "1970-01-01T00:00:00Z",
    "label": "Session 0, start"
  },
  "settings": {
    "freeze_after_breaks": 3
  },
  "scene_breaks": 0,
  "flags": {},
  "actors": {},
  "events": [],
  "log": [],
  "convergence": []
}
ENGINE

# Substitute campaign name and game system
sed -i '' "s/__CAMPAIGN_NAME__/$CAMPAIGN_NAME/g" "$CAMPAIGN_DIR/engine.json"
sed -i '' "s/__GAME_SYSTEM__/$GAME_SYSTEM/g" "$CAMPAIGN_DIR/engine.json"

# Create experience store (empty - one JSON object per line)
: > "$CAMPAIGN_DIR/experiences.jsonl"

# Create location cards (empty - one JSON object per line)
: > "$CAMPAIGN_DIR/location_cards.jsonl"

# Create offscreen ledger
cat > "$CAMPAIGN_DIR/offscreen-ledger.md" <<'LEDGER'
# Offscreen Ledger — Campaign: __CAMPAIGN_NAME__

*Created by new-campaign-cozyvtt.sh*

## Standing rules

- NPCs who witness something report it to whoever employs them, at a realistic delay.
- The world does not wait for the player. Advance this ledger at every scene break.
- When the GM bot authors an event or flag, it is recorded in the experience store and the location card for that place.

## Nothing from before the first scene is canon

LEDGER

sed -i '' "s/__CAMPAIGN_NAME__/$CAMPAIGN_NAME/g" "$CAMPAIGN_DIR/offscreen-ledger.md"

# Create NPC dossiers index
cat > "$CAMPAIGN_DIR/npc-dossiers.md" <<'DOSSIERS'
# NPC Dossiers — Campaign: __CAMPAIGN_NAME__

*This file indexes Foundry/CozyVTT journal IDs for significant NPCs. The GM bot reads these before voicing NPCs.*

| NPC | CozyVTT Character ID | Game System | Dossier Status |
|-----|---------------------|-------------|----------------|
| (add NPCs as they appear) | | __GAME_SYSTEM__ | |

DOSSIERS

sed -i '' "s/__CAMPAIGN_NAME__/$CAMPAIGN_NAME/g" "$CAMPAIGN_DIR/npc-dossiers.md"
sed -i '' "s/__GAME_SYSTEM__/$GAME_SYSTEM/g" "$CAMPAIGN_DIR/npc-dossiers.md"

# Create a README for the campaign
cat > "$CAMPAIGN_DIR/README.md" <<'README'
# Campaign: __CAMPAIGN_NAME__

**Game System:** __GAME_SYSTEM__  
**VTT:** CozyVTT (self-hosted)  
**AI GM:** Hermes Agent + cozyvtt-mcp bridge

## Structure

- `engine.json` — Worldengine state (clock, actors, events, convergence)
- `game-system.json` — Delta Green game system package (copied from template)
- `experiences.jsonl` — NPC experience store (append-only)
- `location_cards.jsonl` — Per-location memory cards
- `offscreen-ledger.md` — GM's offscreen narrative ledger
- `npc-dossiers.md` — Index of NPC character IDs in CozyVTT

## Quick Start

1. Start CozyVTT: `docker compose -f /path/to/CozyVTT/docker-compose.yml up -d`
2. Complete setup wizard, create admin user
3. Import game system: Admin → Game Systems → Import `game-system.json`
4. Create campaign in CozyVTT, note the campaign UUID
5. Set `COZYVTT_CAMPAIGN_ID` in `~/.hermes/profiles/bugbear-rodeo/.env`
6. Start Hermes: `hermes -p bugbear-rodeo`

## Worldengine Commands

```bash
# Check status
python3 -m worldengine status __CAMPAIGN_NAME__

# Advance clock
python3 -m worldengine tick __CAMPAIGN_NAME__ --by 4h --label "Day 1, evening" --append-ledger

# Add experience
python3 -m worldengine experience add __CAMPAIGN_NAME__ "NPC Name" "Summary" --type direct --consequence medium

# Show location card
python3 -m worldengine location show __CAMPAIGN_NAME__ "Location Name"
```

README

sed -i '' "s/__CAMPAIGN_NAME__/$CAMPAIGN_NAME/g" "$CAMPAIGN_DIR/README.md"
sed -i '' "s/__GAME_SYSTEM__/$GAME_SYSTEM/g" "$CAMPAIGN_DIR/README.md"

echo "Campaign created at: $CAMPAIGN_DIR"
echo ""
echo "Next steps:"
echo "  1. Start CozyVTT (see README.md in campaign dir)"
echo "  2. Import game-system.json in CozyVTT Admin → Game Systems"
echo "  3. Create campaign in CozyVTT, get its UUID"
echo "  4. Update ~/.hermes/profiles/bugbear-rodeo/.env with COZYVTT_CAMPAIGN_ID"
echo "  5. Run: hermes -p bugbear-rodeo"