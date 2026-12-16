#!/usr/bin/env bash
# install.sh — set up a Hermes profile as an AI Game Master for a Foundry VTT
# campaign. Idempotent: safe to run again to refresh skills or repair config.
#
# What it does:
#   1. creates the Hermes profile if missing
#   2. installs the doctrine skills and the three runtime skills
#   3. points the profile at your model
#   4. writes the Foundry bridge settings and the secrets it needs
#   5. runs scripts/doctor.sh
#
# It does not create a campaign. Run scripts/new-campaign.sh NAME when you have
# an adventure to run.
#
# It never installs Foundry, never buys modules, and never writes your API key
# to the repository. Secrets go to the profile .env only.

set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PROFILE="${PROFILE:-ttrpg}"
FOUNDRY_URL="${FOUNDRY_URL:-http://localhost:30000}"
FOUNDRY_USERNAME="${FOUNDRY_USERNAME:-mcp-api}"
CAMPAIGN="${CAMPAIGN:--}"
MODEL="${MODEL:-deepseek/deepseek-v4.1-flash}"
PROVIDER="${PROVIDER:-openrouter}"
SKIP_MODEL=0
SKIP_BRIDGE=0
SKIP_DOCTOR=0
NONINTERACTIVE="${NONINTERACTIVE:-0}"

usage() {
  cat <<EOF
Usage: scripts/install.sh [options]

  --profile NAME        Hermes profile to create or repair (default: ttrpg)
  --foundry-url URL     Foundry address (default: http://localhost:30000)
  --foundry-user NAME   Foundry user for the bridge (default: mcp-api)
  --campaign NAME       verify an existing campaign folder (default: none)
  --model SLUG          model slug for the profile (default: deepseek/deepseek-v4.1-flash)
  --provider NAME       model provider (default: openrouter)
  --skip-model          leave the profile's model alone
  --skip-bridge-build   do not run bridge/vendor/setup.sh
  --skip-doctor         skip the final health check
  --non-interactive     never prompt; read secrets from the environment
  -h, --help            this text

Environment for non-interactive runs:
  MCP_FOUNDRY_PASSWORD  password of the Foundry bridge user
  OPENROUTER_API_KEY    provider key, if the profile has none yet
EOF
}

while [ $# -gt 0 ]; do
  case "$1" in
    --profile) PROFILE="$2"; shift 2 ;;
    --foundry-url) FOUNDRY_URL="$2"; shift 2 ;;
    --foundry-user) FOUNDRY_USERNAME="$2"; shift 2 ;;
    --campaign) CAMPAIGN="$2"; shift 2 ;;
    --model) MODEL="$2"; shift 2 ;;
    --provider) PROVIDER="$2"; shift 2 ;;
    --skip-model) SKIP_MODEL=1; shift ;;
    --skip-bridge-build) SKIP_BRIDGE=1; shift ;;
    --skip-doctor) SKIP_DOCTOR=1; shift ;;
    --non-interactive) NONINTERACTIVE=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "unknown option: $1" >&2; usage; exit 2 ;;
  esac
done

step() { printf '\n== %s\n' "$1"; }
die()  { printf 'ERROR: %s\n' "$1" >&2; exit 1; }

[ -d "$REPO/bot/skills" ] || die "run this from a clone of the ttrpg-gm repo"
command -v hermes >/dev/null 2>&1 || die "hermes is not on PATH"
command -v node   >/dev/null 2>&1 || die "node is not on PATH (the Foundry bridge needs Node 18+)"
command -v python3 >/dev/null 2>&1 || die "python3 is not on PATH"

step "Profile: $PROFILE"
if hermes profile show "$PROFILE" >/dev/null 2>&1; then
  echo "profile already exists"
else
  hermes profile create "$PROFILE" --description "AI Game Master (Foundry VTT)" >/dev/null
  echo "profile created"
fi
CONFIG_PATH="$(hermes -p "$PROFILE" config path | tail -1)"
ENV_PATH="$(hermes -p "$PROFILE" config env-path | tail -1)"
PROFILE_DIR="$(dirname "$CONFIG_PATH")"
[ -f "$CONFIG_PATH" ] || die "profile config not found at $CONFIG_PATH"
[ -f "$ENV_PATH" ] || : > "$ENV_PATH"

step "Skills"
count=0
for f in "$REPO"/bot/skills/*.md; do
  [ -f "$f" ] || continue
  name="$(awk '/^name:[[:space:]]*/{sub(/^name:[[:space:]]*/, ""); gsub(/"/, ""); print; exit}' "$f")"
  [ -n "$name" ] || name="$(basename "$f" .md)"
  dest="$PROFILE_DIR/skills/ttrpg/$name"
  mkdir -p "$dest"
  cp "$f" "$dest/SKILL.md"
  count=$((count + 1))
done
# Directory skills live at bot/skills/<name>/; `packages/` is the legacy layout
# and `references/` is shared prose, not a skill.
for d in "$REPO"/bot/skills/*/; do
  [ -d "$d" ] || continue
  name="$(basename "$d")"
  case "$name" in packages|references) continue ;; esac
  dest="$PROFILE_DIR/skills/ttrpg/$name"
  mkdir -p "$dest"
  cp -R "$d"/. "$dest/"
  count=$((count + 1))
done
echo "installed $count skills into $PROFILE_DIR/skills/ttrpg"

step "Model"
if [ "$SKIP_MODEL" -eq 0 ]; then
  hermes -p "$PROFILE" config set model.provider "$PROVIDER" >/dev/null
  hermes -p "$PROFILE" config set model.default "$MODEL" >/dev/null
  echo "$PROVIDER / $MODEL"
else
  echo "skipped"
fi

step "Secrets and environment"
ensure_kv() {
  key="$1"; value="$2"
  if grep -q "^${key}=" "$ENV_PATH"; then
    echo "  $key already set"
  else
    printf '%s=%s\n' "$key" "$value" >> "$ENV_PATH"
    echo "  $key written"
  fi
}

# no journal cap: drop any inherited or old cap so pages come back whole
if grep -q '^FOUNDRY_JOURNAL_TEXT_LIMIT=' "$ENV_PATH"; then
  grep -v '^FOUNDRY_JOURNAL_TEXT_LIMIT=' "$ENV_PATH" > "$ENV_PATH.tmp" && mv "$ENV_PATH.tmp" "$ENV_PATH"
  echo "  removed FOUNDRY_JOURNAL_TEXT_LIMIT (pages are uncapped)"
fi

if ! grep -q '^MCP_FOUNDRY_PASSWORD=.\+' "$ENV_PATH"; then
  if [ -n "${MCP_FOUNDRY_PASSWORD:-}" ]; then
    ensure_kv MCP_FOUNDRY_PASSWORD "$MCP_FOUNDRY_PASSWORD"
  elif [ "$NONINTERACTIVE" -eq 1 ]; then
    die "MCP_FOUNDRY_PASSWORD is unset; in non-interactive mode set it in the environment"
  else
    printf 'Foundry password for %s (input hidden): ' "$FOUNDRY_USERNAME"
    read -rs pw
    echo
    [ -n "$pw" ] || die "empty password"
    ensure_kv MCP_FOUNDRY_PASSWORD "$pw"
  fi
else
  echo "  MCP_FOUNDRY_PASSWORD already set"
fi

if ! grep -q '^OPENROUTER_API_KEY=.\+' "$ENV_PATH"; then
  if [ -n "${OPENROUTER_API_KEY:-}" ]; then
    ensure_kv OPENROUTER_API_KEY "$OPENROUTER_API_KEY"
  else
    echo "  no OPENROUTER_API_KEY in the profile; run 'hermes -p $PROFILE setup' to add one"
  fi
fi

step "Foundry bridge"
BRIDGE_JS="$REPO/bridge/vendor/foundryvtt-mcp/dist/index.js"
if [ ! -f "$BRIDGE_JS" ]; then
  if [ "$SKIP_BRIDGE" -eq 1 ]; then
    die "bridge build missing and --skip-bridge-build was given"
  fi
  echo "building the vendored bridge (needs network)"
  bash "$REPO/bridge/vendor/setup.sh"
fi
[ -f "$BRIDGE_JS" ] || die "bridge build still missing at $BRIDGE_JS"
NODE_BIN="$(command -v node)"
hermes -p "$PROFILE" config set mcp_servers.foundry.command "$NODE_BIN" >/dev/null
hermes -p "$PROFILE" config set mcp_servers.foundry.args "[\"$BRIDGE_JS\"]" >/dev/null
hermes -p "$PROFILE" config set mcp_servers.foundry.cwd "$REPO/bridge" >/dev/null
hermes -p "$PROFILE" config set mcp_servers.foundry.connect_timeout 30 >/dev/null
hermes -p "$PROFILE" config set mcp_servers.foundry.timeout 120 >/dev/null
hermes -p "$PROFILE" config set mcp_servers.foundry.env.FOUNDRY_URL "$FOUNDRY_URL" >/dev/null
hermes -p "$PROFILE" config set mcp_servers.foundry.env.FOUNDRY_USERNAME "$FOUNDRY_USERNAME" >/dev/null
hermes -p "$PROFILE" config set mcp_servers.foundry.env.FOUNDRY_PASSWORD '${env:MCP_FOUNDRY_PASSWORD}' >/dev/null
hermes -p "$PROFILE" config set mcp_servers.foundry.env.FOUNDRY_WRITE_ENABLED true >/dev/null
echo "bridge configured: $NODE_BIN $BRIDGE_JS"

step "Campaign"
if [ "$CAMPAIGN" = "-" ]; then
  echo "no campaign requested; nothing seeded (scripts/new-campaign.sh NAME when you have one)"
elif [ -d "$REPO/campaigns/$CAMPAIGN" ]; then
  echo "campaign folder exists: campaigns/$CAMPAIGN"
else
  echo "campaign '$CAMPAIGN' does not exist; not seeding it"
  echo "start one when you have an adventure: scripts/new-campaign.sh $CAMPAIGN"
  CAMPAIGN="-"
fi

if [ "$SKIP_DOCTOR" -eq 0 ]; then
  step "Health check"
  if [ "$CAMPAIGN" = "-" ]; then
    bash "$REPO/scripts/doctor.sh" --profile "$PROFILE" --foundry-url "$FOUNDRY_URL"
  else
    bash "$REPO/scripts/doctor.sh" --profile "$PROFILE" --foundry-url "$FOUNDRY_URL" --campaign "$CAMPAIGN"
  fi
fi

cat <<EOF

Next steps:
  1. In Foundry, make a user named '$FOUNDRY_USERNAME' with the Assistant GM role.
  2. Install your adventure module in Foundry (Setup, Add-on Modules).
  3. When you have an adventure: scripts/new-campaign.sh NAME
  4. Start the profile:  hermes -p $PROFILE
  5. Read the module end to end before the first scene.
EOF
