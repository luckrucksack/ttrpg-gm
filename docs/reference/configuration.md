# Configuration Reference

Complete reference for all config files in the system.

---

## Hermes Profile Config

`~/.hermes/profiles/PROFILE/config.yaml`

### Structure

```yaml
# Model
model:
  default: deepseek/deepseek-v4.1-flash
  provider: openrouter
  base_url: ''  # Custom endpoint
  aliases:
    glm-5.3-flash: openrouter/z-ai/glm-5.3-flash
  fallback_providers:
    - provider: nvidia
      model: nvidia/nemotron-3-ultra-550b-a55b
    - provider: nous
      model: upstage/solar-mini-4-5:free
  streaming: true
  reasoning_full: false

# Voice
voice:
  voice_chat_mode: chained
  tts:
    provider: openrouter
    model: z-ai/glm-5.3-flash
    openai:
      voice: alloy
  stt:
    provider: local

# Plugins
plugins:
  enabled:
    - camofox
    - conduit_push
    - google
    - hermes-mobile-app-connector
    - hermes-session-reset-policy
    - memory_tencentdb
    - qqbot
    - web-trafilatura
    - weixin
  disabled: []

# MCP Servers
mcp_servers:
  foundry:
    command: node
    args: ["/Users/chriscoon/ttrpg_gm/bridge/vendor/foundryvtt-mcp/dist/index.js"]
    cwd: "/Users/chriscoon/ttrpg_gm/bridge"
    env:
      FOUNDRY_URL: "http://localhost:30000"
      FOUNDRY_USER: "mcp-api"
      FOUNDRY_PASSWORD: "${env:MCP_FOUNDRY_PASSWORD}"
      FOUNDRY_WRITE_ENABLED: "true"
  cozyvtt:
    command: python3
    args: ["/Users/chriscoon/ttrpg_gm/bridge/cozyvtt/launch_cozyvtt_mcp.py"]
    env:
      COZYVTT_URL: "http://localhost:8899"
      COZYVTT_EMAIL: "admin@email.com"
      COZYVTT_PASSWORD: "password"
      COZYVTT_CAMPAIGN_ID: "uuid"

# Dashboard
dashboard:
  basic_auth:
    username: admin
    password: '«redacted»'
    password_hash: '«redacted»'
    session_ttl_seconds: 34560000
  oauth:
    client_id: ''
    portal_url: ''
  public_url: ''
  sessions: legacy
  show_token_analytics: false
  theme: default
  ws_orphan_reap_grace_s: 0
  startup_orphan_sweep: false

# Gateway
gateway:
  api_server:
    max_concurrent_runs: 10
  max_inbound_media_bytes: 134217728
  media_delivery_allow_dirs: []
  message_timestamps:
    enabled: false
  strict: false
  trust_recent_files: true
  trust_recent_files_seconds: 600

# Other
file_read_max_chars: 100000
goals:
  max_turns: 20
group_sessions_per_user: true
_config_version: 59
```

---

## Profile .env (Secrets)

`~/.hermes/profiles/PROFILE/.env`

```bash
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
COZYVTT_MCP_TOOLSETS=core,characters,maps,combat

# TencentDB Memory
TENCENTDB_API_KEY=...
TENCENTDB_GATEWAY_HOST=localhost
TENCENTDB_GATEWAY_PORT=8420

# Conduit
CONDUIT_DEVICE_ID=...
CONDUIT_PUSH_TOKEN=...
```

---

## Campaign Files

All in `campaigns/CAMPAIGN_NAME/` (gitignored).

### engine.json (Worldengine State)

```json
{
  "schema": 1,
  "campaign": "my-campaign",
  "clock": {
    "at": "2017-03-07T20:00:00Z",
    "label": "Day 1, evening autopsy"
  },
  "settings": {
    "freeze_after_breaks": 3
  },
  "scene_breaks": 2,
  "flags": {
    "feds_asking_water": {
      "value": true,
      "note": "Potter heard from Hayes"
    }
  },
  "actors": {
    "Dr. Lora Ghent": {
      "kind": "npc",
      "state": "ACTIVE",
      "where": "Benthic Morgue",
      "wants": "Complete autopsy, report to Benthic",
      "next": "File preliminary report",
      "tick_count": 2,
      "last_tick": "2017-03-07T20:00:00Z",
      "last_tick_break": 2,
      "notes": [
        "2017-03-07T19:00: Performs autopsy on the Benthic victim...",
        "2017-03-07T20:00: Autopsy reveals the victim's lungs..."
      ]
    }
  },
  "events": [
    {
      "id": "ev-0001",
      "actor": "Dr. Lora Ghent",
      "kind": "scheduled",
      "text": "Performs autopsy on the Benthic victim, notes unusual organ displacement",
      "at": "2017-03-07T18:00:00Z",
      "owed": true,
      "payoff": "Player sees autopsy report",
      "status": "fired",
      "fired_at": "2017-03-07T19:00:00Z",
      "apply": {}
    }
  ],
  "log": [
    {
      "seq": 1,
      "at": "2017-03-07T19:00:00Z",
      "label": "Day 1, evening",
      "kind": "fire",
      "actor": "Dr. Lora Ghent",
      "event": "ev-0001",
      "text": "Performs autopsy on the Benthic victim..."
    }
  ],
  "convergence": [
    {
      "id": "cv-0001",
      "actor": "Dr. Lora Ghent",
      "payoff": "Player sees autopsy report",
      "created_at": "2017-03-07T19:00:00Z",
      "status": "pending"
    }
  ]
}
```

### experiences.jsonl (NPC Memories)

One JSON per line (append-only):

```json
{"npc":"Dr. Lora Ghent","scene_break":2,"session":1,"clock_at":"2017-03-07T20:00:00Z","clock_label":"Day 1, evening autopsy","type":"direct","summary":"Autopsy reveals the victim's lungs were replaced with gill-like tissue","event_id":"ev-0001","consequence":"high","source":"gm","location":"Benthic Morgue"}
{"npc":"Sheriff Potter","scene_break":2,"session":1,"clock_at":"2017-03-07T20:00:00Z","clock_label":"Day 1, evening autopsy","type":"hearsay","summary":"Heard from Deputy Hayes that the feds are asking about the water supply","event_id":null,"consequence":"high","source":"reaction","location":"Sheriff's Office","flag_name":"feds_asking_water"}
```

### location_cards.jsonl (Per-Place Memories)

```json
{"location":"Benthic Morgue","entries":[{"clock_at":"2017-03-07T19:00:00Z","clock_label":"Day 1, evening","scene_break":1,"type":"direct","consequence":"medium","npc":"Dr. Lora Ghent","summary":"Performs autopsy on the Benthic victim, notes unusual organ displacement","event_id":"ev-0001"},{"clock_at":"2017-03-07T20:00:00Z","clock_label":"Day 1, evening autopsy","scene_break":2,"type":"direct","consequence":"high","npc":"Dr. Lora Ghent","summary":"Autopsy reveals the victim's lungs were replaced with gill-like tissue","event_id":"ev-0002"}],"last_scene_break":2,"last_clock_at":"2017-03-07T20:00:00Z"}
```

### offscreen-ledger.md (GM's Narrative Log)

```markdown
# Offscreen Ledger — Campaign: my-campaign

## Standing rules
- NPCs who witness something report it at realistic delay.
- The world does not wait for the player. Advance this ledger at every scene break.

## Day 1, evening (2017-03-07T19:00)
- **Dr. Lora Ghent**: Performs autopsy on the Benthic victim, notes unusual organ displacement

## Day 1, evening autopsy (2017-03-07T20:00)
- **Dr. Lora Ghent**: Autopsy reveals the victim's lungs were replaced with gill-like tissue
```

### npc-dossiers.md (NPC Journal Index)

```markdown
# NPC Dossiers — Campaign: my-campaign

| NPC | CozyVTT Character ID | Game System | Dossier Status |
|-----|---------------------|-------------|----------------|
| Dr. Lora Ghent | abc123... | delta-green | READY |
| Sheriff Potter | def456... | delta-green | READY |
```

---

## Delta Green Game System (CozyVTT)

`templates/cozyvtt/game-systems/delta-green.json`

Key sections:
- `sheet.sections`: Identity, Attributes, Resources, Bonds, Motivations, Disorders, Skills (37), Gear, Weapons, Notes, GM Notes
- `creatures.sections`: NPC/monster template
- `table`: HP tracking, initiative, conditions
- `lookups.san_loss`: SAN loss categories
- `presets`: FBI Agent, Intelligence Officer, Medical Examiner

---

## locations.txt (Campaign Location Seeds)

`templates/campaign/locations.txt`

```
# One location per line. Lines starting with # are comments.
# Used by: python3 -m worldengine location prep CAMPAIGN --from-file templates/campaign/locations.txt

Benthic Morgue
Sheriff's Office
Town Diner
Reservoir
Malmstrom AFB
Water Treatment Plant
Jacob Farm
Hollow Farms
```

---

## Scripts Config

### install.sh

```bash
# Options
--profile PROFILE       # Hermes profile to configure (default: ttrpg)
--model MODEL           # Model to use (default: deepseek/deepseek-v4.1-flash)
--provider PROVIDER     # Model provider (default: openrouter)
--foundry-url URL       # Foundry URL (default: http://localhost:30000)
--foundry-user USER     # Foundry MCP user (default: mcp-api)
--skip-skills           # Don't sync skills
--skip-doctor           # Don't run doctor check
```

### new-campaign.sh

```bash
./scripts/new-campaign.sh CAMPAIGN_NAME
# Creates campaign scaffold in campaigns/CAMPAIGN_NAME/
```

### new-campaign-cozyvtt.sh

```bash
./scripts/new-campaign-cozyvtt.sh CAMPAIGN_NAME [GAME_SYSTEM]
# Default game system: delta-green
```

### sync-skills.sh

```bash
./scripts/sync-skills.sh --profile PROFILE
# Copies bot/skills/ to ~/.hermes/profiles/PROFILE/skills/ttrpg/
```

### doctor.sh / doctor-cozyvtt.sh

```bash
./scripts/doctor.sh --campaign CAMPAIGN [--profile PROFILE]
./scripts/doctor-cozyvtt.sh CAMPAIGN [PROFILE]
# Run health checks, exit 0 on PASS, 1 on FAIL
```

---

## GitHub Actions CI

`.github/workflows/ci.yml`

```yaml
name: CI
on: [push, pull_request]
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - name: Set up Python
        uses: actions/setup-python@v5
        with:
          python-version: '3.11'
      - name: Install deps
        run: pip install -e .[dev]
      - name: Run tests
        run: python -m unittest discover -s tests
      - name: Run doctor (Foundry)
        run: ./scripts/doctor.sh --campaign test-campaign --profile ttrpg || true
      - name: Run doctor (CozyVTT)
        run: ./scripts/doctor-cozyvtt.sh test-campaign bugbear-rodeo || true
```

---

## MkDocs Config

`mkdocs.yml` — see the actual file for the full nav structure. Key settings:

```yaml
site_name: TTRPG-GM — AI Game Master for Published Adventures
theme:
  name: material
  palette:
    - scheme: slate
      primary: teal
      accent: light-green
    - scheme: default
      primary: teal
      accent: green
markdown_extensions:
  - admonition
  - pymdownx.details
  - pymdownx.superfences
  - pymdownx.tabbed
  - pymdownx.tasklist
nav:
  - Home: index.md
  - Quick Start: ...
  - Architecture: ...
  - Game Systems: ...
  - Operations: ...
  - Development: ...
  - Reference: ...
  - Philosophy: philosophy.md
  - License: license.md
```