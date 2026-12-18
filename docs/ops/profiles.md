# Profiles & Switching

Hermes profiles are isolated AI instances. Each has its own config, skills, memory, and Conduit notifications.

---

## Profile Model

```
┌─────────────────────────────────────────────────────────────────┐
│                        HERMES INSTALL                           │
│  ~/.hermes/hermes-agent/  (shared code, updated by `hermes update`)│
└────────────────────────────┬────────────────────────────────────┘
                             │
        ┌────────────────────┼────────────────────┐
        ▼                    ▼                    ▼
┌───────────────┐    ┌───────────────┐    ┌───────────────┐
│   PROFILE     │    │   PROFILE     │    │   PROFILE     │
│   ttrpg       │    │   bugbear-    │    │   ssdi        │
│               │    │   rodeo       │    │               │
│ ~/.hermes/    │    │ ~/.hermes/    │    │ ~/.hermes/    │
│ profiles/     │    │ profiles/     │    │ profiles/     │
│ ttrpg/        │    │ bugbear-      │    │ ssdi/         │
│   config.yaml │    │   rodeo/      │    │   config.yaml │
│   .env        │    │   config.yaml │    │   .env        │
│   skills/     │    │   .env        │    │   skills/     │
│   memory/     │    │   skills/     │    │   memory/     │
└───────────────┘    └───────────────┘    └───────────────┘
```

**Profiles share nothing.** Separate gateway processes, separate memory DBs, separate Conduit sessions.

---

## Our Profiles

| Profile | Purpose | VTT | Model |
|---------|---------|-----|-------|
| `ttrpg` | Main play profile | Foundry VTT | DeepSeek V3 via OpenRouter |
| `bugbear-rodeo` | Free VTT play | CozyVTT | DeepSeek V3 via OpenRouter (Gemini for embeddings) |
| `extremophilia-actual-play` | Legacy (being phased out) | Foundry VTT | — |
| `ssdi` | SSDI advocacy bot | — | DeepSeek V3 via OpenRouter |
| `daily-briefing` | 7am voice briefing | — | DeepSeek V3 via OpenRouter |
| `music` | DJ/mashup bot | — | — |
| `machinery` | Infrastructure | — | — |
| `research` | Research assistant | — | — |

---

## Switching Profiles

### CLI
```bash
# List profiles
hermes profile list

# Switch for this command
hermes -p ttrpg
hermes -p bugbear-rodeo

# Switch default for shell session
export HERMES_PROFILE=ttrpg
hermes  # uses ttrpg
```

### Desktop App
Click the profile dropdown in the top bar → select profile.

---

## Creating a Profile

```bash
# Create new profile
hermes profile create my-profile

# It starts with defaults. Configure:
hermes -p my-profile config set model.default deepseek/deepseek-v4.1-flash
hermes -p my-profile config set model.provider openrouter
# ... add API keys, MCP servers, etc.

# Sync skills
./scripts/sync-skills.sh --profile my-profile
```

---

## Profile Config Locations

| File | Purpose |
|------|---------|
| `~/.hermes/profiles/PROFILE/config.yaml` | Main config (model, voice, plugins, MCP servers) |
| `~/.hermes/profiles/PROFILE/.env` | Secrets (API keys, passwords) — **never commit** |
| `~/.hermes/profiles/PROFILE/skills/` | Copied doctrine skills |
| `~/.hermes/profiles/PROFILE/memory/` | TencentDB memory (per-profile) |

---

## Config Commands

```bash
# Get a value
hermes -p PROFILE config get model.default

# Set a value
hermes -p PROFILE config set model.default deepseek/deepseek-v4.1-flash
hermes -p PROFILE config set mcp_servers.cozyvtt.env.COZYVTT_URL "http://localhost:8080"

# Set secret (stored in .env)
hermes -p PROFILE config set env.OPENROUTER_API_KEY "sk-..."

# List all config
hermes -p PROFILE config get
```

---

## Secrets Management

**Never put secrets in config.yaml.** Use `.env`:

```bash
# ~/.hermes/profiles/ttrpg/.env
# Model
OPENROUTER_API_KEY=sk-...
# Virtual tabletop
MCP_FOUNDRY_PASSWORD=supersecret
COZYVTT_PASSWORD=...
```

The `config.yaml` references them:
```yaml
model:
  provider: openrouter
env:
  OPENROUTER_API_KEY: "${env:OPENROUTER_API_KEY}"
mcp_servers:
  foundry:
    env:
      FOUNDRY_PASSWORD: "${env:MCP_FOUNDRY_PASSWORD}"
```

---

## Profile-Specific Skills

```bash
# Sync skills to a specific profile
./scripts/sync-skills.sh --profile bugbear-rodeo
```

Each profile gets its own copy of the repo's `bot/skills/`. Changes to one profile's skills don't affect others.

---

## Backups

```bash
# Backup a profile
tar -czf ~/backups/hermes-profile-ttrpg-$(date +%F).tar.gz ~/.hermes/profiles/ttrpg/

# Restore
tar -xzf ~/backups/hermes-profile-ttrpg-2026-12-17.tar.gz -C ~/.hermes/profiles/
```

---

## Deleting a Profile

```bash
# Stop gateway first
hermes -p PROFILE gateway stop

# Delete profile directory
rm -rf ~/.hermes/profiles/PROFILE

# Remove from profile list
hermes profile list  # should not show it
```

---

## Profile vs Project vs Bot

| Concept | What It Is |
|---------|------------|
| **Profile** | Isolated Hermes instance (config, skills, memory, gateway, Conduit) |
| **Project** | Working directory for `code_execution` tool (just a `cwd` setting) |
| **Bot** | A profile running a gateway (the process you chat with) |

**There is no nesting.** Profiles are the only isolation boundary. Use multiple profiles for multiple "modes" (play vs dev vs admin).