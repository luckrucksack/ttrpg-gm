#!/usr/bin/env bash
# install-cozyvtt.sh — one-shot installer for CozyVTT AI GM path
# Run from the ttrpg-gm repo root: ./scripts/install-cozyvtt.sh

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
COZYVTT_DIR="$HOME/CozyVTT"

echo "=== CozyVTT AI GM Installer ==="
echo "Repo: $REPO_ROOT"
echo "CozyVTT will be installed to: $COZYVTT_DIR"
echo ""

# 1. Check prerequisites
echo "Checking prerequisites..."
for cmd in git docker node python3; do
  if ! command -v "$cmd" >/dev/null 2>&1; then
    echo "  ✗ $cmd not found — please install it first"
    exit 1
  else
    echo "  ✓ $cmd found"
  fi
done

# Clone CozyVTT if needed
if [[ ! -d "$COZYVTT_DIR" ]]; then
  echo ""
  echo "Cloning CozyVTT..."
  git clone https://github.com/CheekyChinchilla/CozyVTT.git "$COZYVTT_DIR"
else
  echo ""
  echo "CozyVTT already exists at $COZYVTT_DIR, pulling latest..."
  git -C "$COZYVTT_DIR" pull
fi

# 3. Generate .env if missing
ENV_FILE="$COZYVTT_DIR/.env"
if [[ ! -f "$ENV_FILE" ]]; then
  echo ""
  echo "Generating CozyVTT .env..."
  cp "$COZYVTT_DIR/.env.example" "$ENV_FILE"
  DB_PASS=$(openssl rand -hex 16)
  SESS_SECRET=$(openssl rand -hex 32)
  sed -i '' "s/DATABASE_PASSWORD=.*/DATABASE_PASSWORD=$DB_PASS/" "$ENV_FILE"
  sed -i '' "s/SESSION_SECRET=.*/SESSION_SECRET=$SESS_SECRET/" "$ENV_FILE"
  sed -i '' "s|CORS_ORIGIN=.*|CORS_ORIGIN=http://localhost:8080|" "$ENV_FILE"
  # Use non-standard ports to avoid conflicts with existing services on 80/443
  echo "HTTP_PORT=8080" >> "$ENV_FILE"
  echo "HTTPS_PORT=8443" >> "$ENV_FILE"
  echo "  ✓ .env generated with random secrets"
else
  echo ""
  echo "  .env already exists, skipping generation"
fi

# 4. Start CozyVTT
echo ""
echo "Starting CozyVTT (this pulls images on first run, may take 2-3 minutes)..."
cd "$COZYVTT_DIR"
/usr/local/bin/docker compose up -d

# 5. Wait for health
echo ""
echo "Waiting for CozyVTT to be healthy..."
for i in {1..60}; do
  if curl -sf http://localhost:8080/health >/dev/null 2>&1; then
    echo "  ✓ CozyVTT is up at http://localhost:8080"
    break
  fi
  sleep 2
  if [[ $i -eq 60 ]]; then
    echo "  ✗ Timed out waiting for CozyVTT. Check 'docker compose logs' in $COZYVTT_DIR"
    exit 1
  fi
done

# 6. Create Hermes profile
echo ""
echo "Creating Hermes profile 'bugbear-rodeo'..."
if ! hermes profile list | grep -q bugbear-rodeo; then
  hermes profile create bugbear-rodeo
else
  echo "  Profile already exists"
fi

# 7. Prompt for Gemini API key
echo ""
echo "=== NEXT STEPS (manual) ==="
echo ""
echo "1. Open http://localhost:8080 in your browser"
echo "   → Complete the CozyVTT setup wizard"
echo "   → Create your admin account (email + password)"
echo ""
echo "2. In CozyVTT Admin → Game Systems → Import Game System"
echo "   → Upload: $REPO_ROOT/templates/cozyvtt/game-systems/delta-green.json"
echo ""
echo "3. Create a campaign in CozyVTT (any name, select Delta Green)"
echo "   → Open the campaign, copy the UUID from the URL:"
echo "     http://localhost:8080/campaign/<UUID>/table"
echo ""
echo "4. Run this to configure Hermes (replace placeholders):"
echo ""
cat <<'EOF'
hermes -p bugbear-rodeo config set env.OPENROUTER_API_KEY "YOUR_OPENROUTER_KEY"
hermes -p bugbear-rodeo config set mcp_servers.cozyvtt.env.COZYVTT_URL "http://localhost:8080"
hermes -p bugbear-rodeo config set mcp_servers.cozyvtt.env.COZYVTT_EMAIL "your@email.com"
hermes -p bugbear-rodeo config set mcp_servers.cozyvtt.env.COZYVTT_PASSWORD "your-cozyvtt-password"
hermes -p bugbear-rodeo config set mcp_servers.cozyvtt.env.COZYVTT_CAMPAIGN_ID "YOUR_CAMPAIGN_UUID"
EOF
echo ""
echo "5. Get an OpenRouter key at https://openrouter.ai/keys"
echo "   The model runs there. The free tier is enough to try it."
echo "   (The CozyVTT email and password are the admin account you just made.)"
echo ""
echo "6. Then run:"
echo "   cd $REPO_ROOT"
echo "   ./scripts/sync-skills.sh --profile bugbear-rodeo"
echo "   ./scripts/new-campaign-cozyvtt.sh my-campaign delta-green"
echo "   ./scripts/doctor-cozyvtt.sh my-campaign bugbear-rodeo"
echo ""
echo "7. Play:"
echo "   hermes -p bugbear-rodeo"
echo ""
echo "=== Full interactive wizard: open $REPO_ROOT/docs/setup-wizard.html in your browser ==="