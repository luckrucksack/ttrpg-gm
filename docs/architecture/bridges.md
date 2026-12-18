# MCP Bridges — Connecting Hermes to the VTT

Two bridges, same tool interface. The GM engine doesn't care which VTT you use.

---

## Bridge Comparison

| Aspect | Foundry Bridge | CozyVTT Bridge |
|--------|----------------|----------------|
| **VTT** | Foundry VTT (proprietary, $50) | CozyVTT (AGPLv3, free) |
| **MCP Server** | `foundryvtt-mcp` (patched) | `cozyvtt-mcp` |
| **Protocol** | MCP over stdio | MCP over stdio |
| **Auth** | Foundry user `mcp-api` + password | CozyVTT personal API key (email/password) |
| **Tools** | 32 (journals, actors, items, scenes, dice, combat) | 41 (characters, maps, tokens, dice, combat, fog) |
| **Game Systems** | Foundry modules (system-specific) | JSON packages (system-agnostic) |
| **Hosting** | Node.js server on :30000 | Docker (Postgres + Node + React) |

---

## Foundry Bridge

### Installation

```bash
# Done by ./scripts/install.sh --profile ttrpg
cd ~/ttrpg_gm/bridge
./vendor/setup.sh  # regenerates patched build
```

### Patched Features

The vendor build adds:
- Full journal page reads (`FOUNDRY_JOURNAL_TEXT_LIMIT=20000`)
- `delete_journal_entry` tool
- Classic LevelDB support for actor/item reads

### Required Foundry Setup

1. Create user `mcp-api` with **Assistant GM** role
2. Set password (stored in `MCP_FOUNDRY_PASSWORD` env)
3. Enable module `foundryvtt-mcp` in Foundry
4. Foundry runs on `http://localhost:30000` (default)

### Hermes Profile Config

```yaml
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
```

### Available Tools (32)

| Category | Tools |
|----------|-------|
| **Actors** | `search_actors`, `get_actor_details`, `create_actor_item`, `update_actor_attributes`, `update_actor_item`, `delete_actor_item` |
| **Items** | `search_items` |
| **Journals** | `search_journals`, `get_journal`, `create_journal_entry`, `delete_journal_entry` |
| **Scenes** | `get_scene_info` |
| **Combat** | `get_combat_state`, `start_combat`, `end_combat`, `next_turn`, `set_initiative` |
| **Dice** | `roll_dice` |
| **Chat** | `get_chat_messages` |
| **Health** | `get_health_status`, `get_system_health` |
| **World** | `get_world_summary`, `search_world`, `refresh_world_data` |

### Reading NPC Dossiers

```python
# GM bot reads dossier before voicing NPC
dossier = await mcp_foundry_get_journal(journal_id="HpblMVKt45NhKDuc")
# Returns full journal pages (GM-only, player can't see)
```

### Delta Green Schema

Actors have `system.skills` (percentile skills), embedded documents for bonds/gear/motivations at:
```
Data/worlds/deltagreen/data/actors/!actors.items!<actorId>.<itemId>
```

---

## CozyVTT Bridge

### Installation

```bash
# Clone and build
git clone https://github.com/yanjingzhaisun/cozyvtt-mcp.git ~/ttrpg_gm/bridge/cozyvtt
cd ~/ttrpg_gm/bridge/cozyvtt
python3 -m venv .venv
.venv/bin/pip install -e .
```

### Launcher Script

`~/ttrpg_gm/bridge/cozyvtt/launch_cozyvtt_mcp.py`:
- Creates venv if missing
- Installs deps
- Loads env from profile `.env`
- Runs `cozyvtt_mcp` module

### Hermes Profile Config

```yaml
mcp_servers:
  cozyvtt:
    command: python3
    args: ["/Users/chriscoon/ttrpg_gm/bridge/cozyvtt/launch_cozyvtt_mcp.py"]
    env:
      COZYVTT_URL: "http://localhost:8899"
      COZYVTT_EMAIL: "admin@email.com"
      COZYVTT_PASSWORD: "cozyvtt-password"
      COZYVTT_CAMPAIGN_ID: "campaign-uuid"
      # COZYVTT_MCP_TOOLSETS: "core,characters,maps,combat"  # optional
```

### Required CozyVTT Setup

1. `docker compose up -d` in CozyVTT dir
2. Setup wizard at `http://localhost` → create admin account
3. Admin → Game Systems → Import `delta-green.json`
4. Create campaign, select Delta Green system
5. Copy campaign UUID from URL: `/campaign/<UUID>/table`

### Available Tools (41, organized in toolsets)

| Toolset | Tools |
|---------|-------|
| **core** | `ping`, `get_campaign`, `get_user`, `get_game_system` |
| **characters** | `list_characters`, `get_character`, `create_character`, `update_character`, `delete_character`, `roll_character_skill`, `roll_character_initiative`, `apply_character_damage`, `heal_character`, `apply_character_condition`, `remove_character_condition`, `set_character_resource` |
| **maps** | `list_maps`, `get_map`, `create_map`, `update_map`, `delete_map`, `list_tokens`, `get_token`, `create_token`, `update_token`, `delete_token`, `move_token`, `get_token_vision` |
| **combat** | `list_combats`, `get_combat`, `start_combat`, `end_combat`, `next_combat_turn`, `set_combat_initiative`, `add_combatant`, `remove_combatant` |
| **dice** | `roll_dice` |
| **fog** | `get_fog`, `reveal_fog`, `hide_fog`, `set_fog_color` |
| **journal** | `list_journal_entries`, `get_journal_entry`, `create_journal_entry`, `update_journal_entry`, `delete_journal_entry` |
| **websocket** | `events_poll`, `subscribe_events` |

### Toolset Selection

```bash
# In profile .env, limit which toolsets load
COZYVTT_MCP_TOOLSETS=core,characters,maps,combat
```

Default: all toolsets.

### Delta Green Game System Package

`templates/cozyvtt/game-systems/delta-green.json` defines:
- Sheet sections: Identity, Attributes, Resources, Bonds, Motivations, Disorders, Skills (37), Gear, Weapons, Notes, GM Notes
- Computed fields: HP = (CON+STR)/10, WP = POW/10, SAN = POW×5
- Presets: FBI Agent, Intelligence Officer, Medical Examiner
- Creature template for NPCs/monsters
- Table config: HP tracking, initiative = 1d10 + DEX/10, conditions

---

## Unified Tool Interface

The GM engine uses the same logical tools regardless of bridge:

| Logical Action | Foundry Tool | CozyVTT Tool |
|----------------|--------------|--------------|
| Read NPC sheet | `get_actor_details` | `get_character` |
| Read journal/dossier | `get_journal` | `get_journal_entry` |
| Roll dice | `roll_dice` | `roll_dice` |
| Roll skill | N/A (sheet macro) | `roll_character_skill` |
| Move token | `update_actor_item` (position) | `move_token` |
| Start combat | `start_combat` | `start_combat` |
| Search actors | `search_actors` | `list_characters` |

The doctrine skills abstract the difference. The GM bot thinks "roll the NPC's Firearms skill" and the skill layer calls the right bridge tool.

---

## Health Checks

```bash
# Foundry
./scripts/doctor.sh --campaign extremophilia --profile ttrpg
# Checks: Foundry HTTP 302, bridge 32 tools, journals readable

# CozyVTT
./scripts/doctor-cozyvtt.sh my-campaign bugbear-rodeo
# Checks: CozyVTT /health, bridge venv exists, campaign scaffold, worldengine runs
```

---

## Switching Between VTTs

1. Create campaign in the new VTT
2. Run `new-campaign.sh` or `new-campaign-cozyvtt.sh`
3. Switch Hermes profile: `hermes -p ttrpg` or `hermes -p bugbear-rodeo`
4. Same campaign data format (`engine.json`, experiences, etc.) works with both

The worldengine is VTT-agnostic. Only the bridge layer changes.