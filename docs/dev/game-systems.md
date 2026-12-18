# Adding Game Systems

The GM doctrine is system-agnostic. Adding a new system means defining the data — the GM already knows how to run it.

---

## CozyVTT: JSON Game System Package

CozyVTT game systems are single JSON files. Drop it in, import, play.

### Template Structure

```json
{
  "cozyVttPackage": 1,
  "id": "my-system",
  "name": "My System",
  "version": "1.0.0",
  "authors": ["Your Name"],
  "licence": { "name": "MIT", "notice": "..." },
  "description": "What this system is about",
  "tint": "blue",
  "dice": { "check": "d20+mod", "advantage": true },
  "sheet": {
    "nameField": "name",
    "sections": [
      {
        "id": "identity",
        "type": "group",
        "title": "Identity",
        "columns": 2,
        "fields": [
          { "id": "name", "label": "Name", "type": "text" },
          { "id": "class", "label": "Class", "type": "select", "options": [...] }
        ]
      },
      {
        "id": "attributes",
        "type": "group",
        "title": "Attributes",
        "columns": 3,
        "fields": [
          { "id": "str", "label": "STR", "type": "number", "min": 1, "max": 20, "roll": { "dice": "1d20", "target": "str" } }
        ]
      }
    ]
  },
  "table": {
    "hitPoints": "hp",
    "initiative": { "kind": "roll", "expression": "1d20 + {dex_mod}" },
    "conditions": [...]
  },
  "creatures": { ... },
  "presets": [ ... ]
}
```

### Field Types

| Type | Use For |
|------|---------|
| `text` | Short strings (name, class) |
| `longtext` | Notes, descriptions |
| `number` | Numeric values (with min/max) |
| `select` | Dropdown (options array) |
| `resource` | Trackable (HP, MP, etc.) with max formula |
| `computed` | Auto-calculated from formula |
| `table` | Repeating rows (gear, spells, features) |
| `group` | Visual grouping of fields |

### Roll Spec

```json
"roll": { "dice": "1d20", "target": "field_id" }
```

- `dice`: Any dice expression (1d20, 2d6, 1d100)
- `target`: Field ID to compare against (for percentile) or modifier source

### Computed Fields

```json
{ "id": "hp_max", "label": "Max HP", "type": "computed", "formula": "floor(({con} + {str}) / 2)" }
```

Formulas use `{field_id}` substitution. Supported: `+ - * / floor() ceil() min() max()`.

### Presets

```json
"presets": [
  {
    "name": "fighter",
    "label": "Fighter",
    "description": "Martial combatant",
    "data": { "class": "fighter", "str": 16, "con": 14 }
  }
]
```

---

## Creating a Delta Green-Style System

For percentile systems like Delta Green:

1. **Attributes**: 1-100 scale
2. **Skills**: Base % + improvement
3. **Resources**: HP = (CON+STR)/10, WP = POW/10, SAN = POW×5
4. **Dice**: `d100-under` (roll under skill)
5. **Initiative**: `1d10 + DEX_tens`

See `templates/cozyvtt/game-systems/delta-green.json` for the full reference.

---

## Foundry VTT: Module-Based

Foundry uses modules (not JSON packages). To add a system:

1. Install the system module in Foundry (Setup → Game Systems)
2. Install the adventure module
3. The GM bot uses the same MCP tools — it reads whatever the system exposes

### Delta Green on Foundry

- System: `delta-green` (v2.0.1)
- Module: `delta-green-extremophilia` (or your adventure)
- Key data paths:
  - Skills: `actor.system.skills`
  - Embedded items: `!actors.items!<actorId>.<itemId>`
  - Journals: GM-only entries for NPC dossiers

---

## Testing a New System

1. Create the game system package
2. Import in CozyVTT / Install in Foundry
3. Create a test campaign
4. Run `./scripts/new-campaign-cozyvtt.sh test-system SYSTEM_ID`
5. Run `./scripts/doctor-cozyvtt.sh test-system bugbear-rodeo`
6. Start Hermes: `hermes -p bugbear-rodeo`
7. Say: "I'm ready. Run a quick test scene."
8. Verify: narration, skill rolls, combat, memory all work

---

## System-Agnostic Doctrine

The GM skills don't know about specific systems. They use:

| Abstract Concept | CozyVTT Tool | Foundry Tool |
|------------------|--------------|--------------|
| Roll skill | `roll_character_skill` | Sheet macro / `roll_dice` |
| Apply damage | `apply_character_damage` | `update_actor_attributes` |
| Check HP | `get_character` resource | `get_actor_details` |
| Move token | `move_token` | `update_actor_item` (position) |
| Start combat | `start_combat` | `start_combat` |

The skill layer (`ttrpg-foundry-bridge`, `ttrpg-vtt-table`) translates.

---

## Best Practices

| Practice | Why |
|----------|-----|
| Keep sheet sections logical | Players find things faster |
| Use computed fields for derived stats | No manual math errors |
| Add presets for common archetypes | Faster character creation |
| Define creature template | NPCs/monsters work out of box |
| Test skill rolls end-to-end | Catch formula errors early |
| Document dice mechanic | GM bot needs to know how to roll |