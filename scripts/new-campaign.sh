#!/usr/bin/env bash
# new-campaign.sh — scaffold a campaign folder when you actually have an
# adventure to run. The installer never does this for you.
#
# Usage: scripts/new-campaign.sh NAME

set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
NAME="${1:-}"

if [ -z "$NAME" ]; then
  echo "usage: scripts/new-campaign.sh NAME" >&2
  exit 2
fi
case "$NAME" in
  *[!a-z0-9_-]*) echo "campaign name must be lowercase letters, digits, - or _" >&2; exit 2 ;;
esac

DEST="$REPO/campaigns/$NAME"
if [ -d "$DEST" ]; then
  echo "campaign already exists: $DEST"
  exit 1
fi

mkdir -p "$DEST"
for f in "$REPO"/templates/campaign/*; do
  sed "s/{{CAMPAIGN}}/$NAME/g" "$f" > "$DEST/$(basename "$f")"
done

( cd "$REPO" && python3 -m playkit brief "$DEST/scenario.yaml" >/dev/null ) \
  && echo "play state initialized: $DEST/play-state.json"
( cd "$REPO" && python3 -m worldengine init "$NAME" --label "Day 1" >/dev/null ) \
  && echo "world engine initialized: $DEST/engine.json"

# Prep location cards from the adventure's location list
if [ -f "$DEST/locations.txt" ]; then
  ( cd "$REPO" && python3 -m worldengine location prep "$NAME" --from-file "$DEST/locations.txt" >/dev/null ) \
    && echo "location cards prepped: $DEST/location_cards.jsonl"
fi

cat <<EOF
Campaign scaffolded: $DEST

Next:
  1. Install the adventure module in Foundry.
  2. Read it end to end; fill gm-notes.md and scenario.yaml.
  3. Set the clock in timeline.md and start offscreen-ledger.md.
  4. scripts/doctor.sh --profile <profile> --campaign $NAME
EOF
