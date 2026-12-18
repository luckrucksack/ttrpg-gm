#!/usr/bin/env bash
# pdf-to-cozyvtt.sh — fully automated PDF adventure → CozyVTT import
# Usage: ./scripts/pdf-to-cozyvtt.sh path/to/adventure.pdf [campaign-name] [game-system]

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PDF_PATH="${1:-}"
CAMPAIGN_NAME="${2:-$(basename "$PDF_PATH" .pdf | tr ' ' '-' | tr '[:upper:]' '[:lower:]')}"
GAME_SYSTEM="${3:-delta-green}"
PROFILE="${4:-bugbear-rodeo}"

if [[ -z "$PDF_PATH" || ! -f "$PDF_PATH" ]]; then
  echo "Usage: $0 path/to/adventure.pdf [campaign-name] [game-system] [profile]"
  echo "Example: $0 ~/adventures/Extremophilia.pdf extremophilia delta-green bugbear-rodeo"
  exit 1
fi

echo "=== PDF → CozyVTT Automated Import ==="
echo "PDF: $PDF_PATH"
echo "Campaign: $CAMPAIGN_NAME"
echo "Game System: $GAME_SYSTEM"
echo "Profile: $PROFILE"
echo ""

# 1. Check prerequisites
echo "[1/7] Checking prerequisites..."
for cmd in hermes python3 markitdown; do
  if ! command -v "$cmd" >/dev/null 2>&1; then
    echo "  ✗ $cmd not found"
    exit 1
  fi
  echo "  ✓ $cmd found"
done

# Check CozyVTT is running
if ! curl -sf http://localhost:8080/health >/dev/null 2>&1; then
  echo "  ✗ CozyVTT not responding on :8080"
  echo "  Start it: cd ~/CozyVTT && docker compose up -d"
  exit 1
fi
echo "  ✓ CozyVTT responding"

# 2. Create campaign scaffold
echo ""
echo "[2/7] Creating campaign scaffold..."
cd "$REPO_ROOT"
./scripts/new-campaign-cozyvtt.sh "$CAMPAIGN_NAME" "$GAME_SYSTEM"

# 3. Run MarkItDown extraction
echo ""
echo "[3/7] Extracting PDF text via MarkItDown..."
EXTRACT_DIR="$REPO_ROOT/pipeline/output/$CAMPAIGN_NAME"
mkdir -p "$EXTRACT_DIR"
markitdown "$PDF_PATH" > "$EXTRACT_DIR/raw.md" 2>/dev/null
CHAR_COUNT=$(wc -c < "$EXTRACT_DIR/raw.md")
echo "  Extracted $CHAR_COUNT characters"

# 4. LLM extraction (structured data)
echo ""
echo "[4/7] Running LLM extraction..."
cd "$REPO_ROOT"
python3 -m pipeline.ingest_cozyvtt "$EXTRACT_DIR/raw.md" "$CAMPAIGN_NAME" "$GAME_SYSTEM" "$EXTRACT_DIR"

# 5. Import into CozyVTT via MCP
echo ""
echo "[5/7] Importing into CozyVTT via MCP..."
python3 -m pipeline.import_cozyvtt "$CAMPAIGN_NAME" "$PROFILE" "$EXTRACT_DIR"

# 6. Run doctor check
echo ""
echo "[6/7] Running health check..."
./scripts/doctor-cozyvtt.sh "$CAMPAIGN_NAME" "$PROFILE"

# 7. Summary
echo ""
echo "[7/7] Complete!"
echo ""
echo "Campaign ready: $CAMPAIGN_NAME"
echo "To play: hermes -p $PROFILE"
echo ""
echo "Campaign data: $REPO_ROOT/campaigns/$CAMPAIGN_NAME/"
echo "Extracted data: $EXTRACT_DIR/"