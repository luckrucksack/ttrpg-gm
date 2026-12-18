# Delta Green (CozyVTT)

Running Delta Green on CozyVTT with the AI GM — free, open-source VTT.

---

## Prerequisites

- CozyVTT running via Docker (`docker compose up -d`)
- Delta Green game system package imported
- Campaign created with Delta Green system

---

## Game System Package

`templates/cozyvtt/game-systems/delta-green.json`

This JSON file defines the entire Delta Green ruleset for CozyVTT:

### Sheet Sections

| Section | Fields |
|---------|--------|
| **Identity** | Name, Player, Service, Role, Profession, Clearance |
| **Attributes** | STR, CON, DEX, INT, POW, CHA (1-100, rollable) |
| **Resources** | HP (max: (CON+STR)/10), WP (max: POW/10), SAN (max: POW×5) |
| **Bonds** | Table: Bond, Value (1-100), Status (Intact/Strained/Broken/Lost) |
| **Motivations** | Table: Motivation, Description |
| **Disorders** | Table: Disorder, Severity (1-10), Notes |
| **Skills** | 37 percentile skills (Accounting 10% → Unnatural 1%) |
| **Gear** | Table: Item, Notes |
| **Weapons** | Table: Weapon, Skill, Damage, Range, Ammo |
| **Notes** | Long text |
| **GM Notes** | Long text (GM only) |

### Computed Fields

- `hp_max` = floor((CON + STR) / 10)
- `wp_max` = floor(POW / 10)
- `san_max` = POW × 5

### Initiative

`1d10 + DEX_tens` (tens digit of DEX)

### Conditions

Wounded, Incapacitated, Dying, Unconscious, Shocked, Frenzied, Stunned

---

## Character Presets

Three built-in presets for quick character creation:

| Preset | Description | Key Skills |
|--------|-------------|------------|
| **FBI Agent** | Federal investigator | Accounting 20, Alertness 40, Bureaucracy 30, Criminology 30, Drive 30, Firearms 30, First Aid 20, HUMINT 30, Law 20, Persuade 30, Search 30, Stealth 20, Unarmed 40 |
| **Intelligence Officer** | CIA/NSA/DIA analyst or operative | Alertness 35, Bureaucracy 25, Computer Science 20, Criminology 20, Disguise 20, Firearms 20, HUMINT 40, Navigate 20, Persuade 35, Search 30, SIGINT 30, Stealth 30 |
| **Medical Examiner** | Forensic pathologist or field medic | Alertness 30, First Aid 50, Forensics 40, Medicine 40, Pharmacy 30, Surgery 30, Occult 10, Search 35, Unarmed 20 |

---

## Creature Template

For NPCs/monsters:

- Attributes: STR, CON, DEX, INT, POW (1-300)
- Skills: Free-form table (Skill, Value, Roll)
- Attacks: Table (Attack, Skill, Damage, Notes)
- Armor: Value (0-20) + Notes
- Traits: Free-form list
- GM Notes (GM only)

---

## SAN Loss Lookup

| Loss | Category |
|------|----------|
| 0 | None |
| 1-5 | Minor |
| 6-10 | Significant |
| 11-20 | Severe |
| 21-100 | Catastrophic |

---

## Importing

1. CozyVTT Admin → Game Systems
2. "Import Game System"
3. Upload `delta-green.json`
3. Wait for import complete

---

## Creating a Campaign

1. "New Campaign" → name it
2. Game System: **Delta Green**
3. Note the UUID from URL: `/campaign/<UUID>/table`

---

## GM Bot Integration

The CozyVTT MCP bridge provides 41 tools across these toolsets:

| Toolset | Tools |
|---------|-------|
| **core** | ping, get_campaign, get_user, get_game_system |
| **characters** | list_characters, get_character, create_character, update_character, delete_character, roll_character_skill, roll_character_initiative, apply_character_damage, heal_character, apply_character_condition, remove_character_condition, set_character_resource |
| **maps** | list_maps, get_map, create_map, update_map, delete_map, list_tokens, get_token, create_token, update_token, delete_token, move_token, get_token_vision |
| **combat** | list_combats, get_combat, start_combat, end_combat, next_combat_turn, set_combat_initiative, add_combatant, remove_combatant |
| **dice** | roll_dice |
| **fog** | get_fog, reveal_fog, hide_fog, set_fog_color |
| **journal** | list_journal_entries, get_journal_entry, create_journal_entry, update_journal_entry, delete_journal_entry |
| **websocket** | events_poll, subscribe_events |

### Common GM Bot Actions

```python
# Roll a skill check
await mcp_cozyvtt_roll_character_skill(character_id="...", skill="firearms")

# Roll initiative
await mcp_cozyvtt_roll_character_initiative(character_id="...")

# Apply damage
await mcp_cozyvtt_apply_character_damage(character_id="...", amount=5, resource="hp")

# Move token
await mcp_cozyvtt_move_token(token_id="...", x=100, y=200)

# Reveal fog of war
await mcp_cozyvtt_reveal_fog(map_id="...", x=100, y=200, radius=30)

# Create journal entry (NPC dossier)
await mcp_cozyvtt_create_journal_entry(title="Sheriff Potter", content="...", gm_only=True)
```

---

## Delta Green Specific Behavior

The doctrine skills handle Delta Green mechanics:

| Mechanic | CozyVTT Implementation |
|----------|------------------------|
| **Percentile skills** | `roll_character_skill` rolls 1d100 vs skill value |
| **SAN loss** | Apply to `san` resource, narrate viscerally |
| **Bonds** | Track in Bonds table, test under stress |
| **Lethality** | HP 0 → Dying condition, no fudging |
| **Initiative** | `1d10 + DEX_tens` via `roll_character_initiative` |
| **Time pressure** | Worldengine clocks track Benthic's schedule |

---

## Troubleshooting

| Issue | Fix |
|-------|-----|
| "Game system not found" | Re-import `delta-green.json` in Admin → Game Systems |
| Skill roll fails | Check character has the skill in their sheet |
| Token not moving | Check token exists on map, coordinates in pixels |
| Fog not revealing | Check map has fog layer enabled |
| Campaign not loading | Verify `COZYVTT_CAMPAIGN_ID` matches UUID in URL |

---

## Extending

To add a new system for CozyVTT:

1. Create `templates/cozyvtt/game-systems/<name>.json` (use Delta Green as template)
2. Import in CozyVTT Admin → Game Systems
3. Create campaign with that system
4. Done — GM doctrine is system-agnostic