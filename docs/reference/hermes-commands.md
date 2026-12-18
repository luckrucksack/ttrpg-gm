# Hermes Commands Reference

## Profile Management

```bash
# List profiles
hermes profile list

# Create profile
hermes profile create NAME

# Delete profile
hermes profile delete NAME

# Switch default profile (persistent)
hermes profile use NAME

# Show current profile
hermes profile current
```

## Running the Gateway

```bash
# Start with specific profile
hermes -p PROFILE

# Start with default profile
hermes

# Start gateway only (no chat)
hermes -p PROFILE gateway start

# Stop gateway
hermes -p PROFILE gateway stop

# Restart gateway
hermes -p PROFILE gateway restart

# Gateway status
hermes -p PROFILE gateway status
```

## Configuration

```bash
# Get value
hermes -p PROFILE config get KEY

# Set value
hermes -p PROFILE config set KEY VALUE

# Set secret (goes to .env)
hermes -p PROFILE config set env.KEY VALUE

# Get all config
hermes -p PROFILE config get
```

### Common Config Keys

| Key | Example |
|-----|---------|
| `model.default` | `deepseek/deepseek-v4.1-flash` |
| `model.provider` | `openrouter` |
| `model.aliases.glm-5.3-flash` | `openrouter/z-ai/glm-5.3-flash` |
| `fallback_providers[0].provider` | `nvidia` |
| `fallback_providers[0].model` | `nvidia/nemotron-3-ultra-550b-a55b` |
| `mcp_servers.foundry.command` | `node` |
| `mcp_servers.foundry.args` | `["/path/to/bridge/dist/index.js"]` |
| `mcp_servers.foundry.cwd` | `/path/to/bridge` |
| `mcp_servers.foundry.env.FOUNDRY_URL` | `http://localhost:30000` |
| `mcp_servers.foundry.env.FOUNDRY_USER` | `mcp-api` |
| `mcp_servers.foundry.env.FOUNDRY_PASSWORD` | `${env:MCP_FOUNDRY_PASSWORD}` |
| `mcp_servers.cozyvtt.command` | `python3` |
| `mcp_servers.cozyvtt.args` | `["/path/to/launch_cozyvtt_mcp.py"]` |
| `mcp_servers.cozyvtt.env.COZYVTT_URL` | `http://localhost:8899` |
| `mcp_servers.cozyvtt.env.COZYVTT_EMAIL` | `admin@email.com` |
| `mcp_servers.cozyvtt.env.COZYVTT_PASSWORD` | `password` |
| `mcp_servers.cozyvtt.env.COZYVTT_CAMPAIGN_ID` | `uuid` |
| `dashboard.sessions` | `legacy` |
| `voice.tts.provider` | `openrouter` |
| `voice.tts.model` | `z-ai/glm-5.3-flash` |

---

## Plugins

```bash
# List installed plugins
hermes -p PROFILE plugins list

# Search catalog
hermes plugins search QUERY

# Install from catalog
hermes -p PROFILE plugins install PLUGIN_NAME [--force] [--enable]

# Install from Git
hermes -p PROFILE plugins install https://github.com/owner/repo.git [--force] [--enable]

# Enable plugin
hermes -p PROFILE plugins enable PLUGIN_NAME

# Disable plugin
hermes -p PROFILE plugins disable PLUGIN_NAME

# Configure plugin
hermes -p PROFILE plugins config PLUGIN_NAME

# Show plugin info
hermes plugins info PLUGIN_NAME
```

### Our Plugins

| Plugin | Purpose | Profile |
|--------|---------|---------|
| `camofox` | Browser automation | ttrpg, bugbear-rodeo |
| `conduit_push` | Phone notifications | ttrpg, bugbear-rodeo |
| `hermes-session-reset-policy` | Auto-reset idle sessions | ttrpg, bugbear-rodeo |
| `google` | Gemini provider | ttrpg, bugbear-rodeo |
| `memory_tencentdb` | TencentDB memory | ttrpg, bugbear-rodeo |
| `web-trafilatura` | Web extraction | ttrpg, bugbear-rodeo |
| `memory-dream-guard` | Memory health check | ttrpg, bugbear-rodeo |
| `hermex-push` | Disabled (duplicate notifications) | — |

---

## Model Selection

```bash
# Interactive model selector
hermes model

# Set default
hermes -p PROFILE config set model.default deepseek/deepseek-v4.1-flash
hermes -p PROFILE config set model.provider openrouter
```

---

## Conduit (Phone Notifications)

```bash
# Call user
hermes -p PROFILE conduit call_user --message "Session ready"

# Watch for events
hermes -p PROFILE conduit watch_report

# Settings
hermes -p PROFILE plugins config conduit_push
```

---

## Debugging

```bash
# Hermes version
hermes --version

# Config path
hermes config path

# Doctor (self-check)
hermes doctor

# Logs
hermes logs errors
hermes logs gateway

# Update Hermes
hermes update

# Post-update check
~/.hermes/bin/post-update-check
```

---

## Environment Variables (Profile .env)

```bash
# ~/.hermes/profiles/PROFILE/.env

# Model APIs
OPENROUTER_API_KEY=sk-...
GEMINI_API_KEY=AIza...
NVIDIA_API_KEY=...
GROQ_API_KEY=...

# Foundry
MCP_FOUNDRY_PASSWORD=...

# CozyVTT
COZYVTT_URL=http://localhost:8899
COZYVTT_EMAIL=admin@email.com
COZYVTT_PASSWORD=...
COZYVTT_CAMPAIGN_ID=...

# TencentDB Memory
TENCENTDB_API_KEY=...
TENCENTDB_GATEWAY_HOST=localhost
TENCENTDB_GATEWAY_PORT=8420

# Conduit
CONDUIT_DEVICE_ID=...
CONDUIT_PUSH_TOKEN=...
```

---

## Common Workflows

### Start a Play Session
```bash
# Foundry
hermes -p ttrpg

# CozyVTT
hermes -p bugbear-rodeo
```

### Pre-Session Health Check
```bash
# Foundry
./scripts/doctor.sh --campaign my-campaign --profile ttrpg

# CozyVTT
./scripts/doctor-cozyvtt.sh my-campaign bugbear-rodeo
```

### Sync Skills After Repo Update
```bash
./scripts/sync-skills.sh --profile ttrpg
./scripts/sync-skills.sh --profile bugbear-rodeo
```

### Advance World Time Between Sessions
```bash
python3 -m worldengine tick my-campaign --by 4h --label "Day 1, evening" --append-ledger
```

### Check World State
```bash
python3 -m worldengine status my-campaign --npc-memory --location "Benthic Morgue"
```

---

## Exit Codes

| Code | Meaning |
|------|---------|
| 0 | Success |
| 1 | General error |
| 2 | Usage error |
| 3 | Config not found |
| 4 | Permission denied |
| 124 | Timeout |
| 130 | Interrupted (Ctrl+C) |