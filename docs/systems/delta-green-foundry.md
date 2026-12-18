# Delta Green (Foundry VTT)

Running Delta Green on Foundry VTT with the AI GM.

---

## Prerequisites

- Foundry VTT v12+ installed
- Delta Green 2.0.1 system installed
- Delta Green: Extremophilia module (or your adventure module)
- Foundry license ($50)

---

## Setup

1. **Install Delta Green system** in Foundry (Setup → Game Systems → Install System → search "Delta Green")
2. **Install your adventure module** (Setup → Add-on Modules → Install Module)
3. **Create user `mcp-api`** with Assistant GM role
4. **Enable `foundryvtt-mcp` module** in the module list

---

## Delta Green Data Model

The Delta Green system on Foundry uses specific data paths:

### Actor (Character) Sheet

```json
{
  "name": "Agent Jouse",
  "type": "character",
  "system": {
    "abilities": {
      "str": { "value": 50 },
      "con": { "value": 50 },
      "dex": { "value": 60 },
      "int": { "value": 70 },
      "pow": { "value": 60 },
      "cha": { "value": 50 }
    },
    "hp": { "value": 10, "max": 14 },
    "wp": { "value": 10, "max": 15 },
    "san": { "value": 75, "max": 75 },
    "bp": { "value": 60 },
    "skills": {
      "accounting": { "value": 10 },
      "alertness": { "value": 70 },
      ...
    },
    "bonds": [
      { "name": "Wife", "value": 80, "status": "intact" }
    ],
    "motivations": [...],
    "disorders": [...],
    "gear": [...],
    "weapons": [...]
  }
}
```

### Embedded Documents

Bonds, Gear, Motivations, Disorders, Weapons are embedded documents at:
```
Data/worlds/deltagreen/data/actors/!actors.items!<actorId>.<itemId>
```

### Journal Entries (NPC Dossiers)

Each significant NPC has a GM-only journal entry:
- `Billy Ray Spivey` — `03iFuNup3AnIRQ5z`
- `Sheriff Dan Oakley` — `HpblMVKt45NhKDuc`
- `Angel Spivey` — `NvFH5rcxn4zp0s6O`
- `James Derringer` — `PvKsEBS02JYiXgC9`
- `Jane Allen` — `UWwckRuYYZ0WapTM`
- `Frank Carincola` — `k7gQAI7TFzFN8t5b`
- `Writing Standard` — `rfxnUrfYBhhCdnAE`
- `Adventure Outline` — `Fkyfm07H3PyCkBKg`

---

## Reading NPC Dossiers

The GM bot reads the dossier before voicing an NPC:

```python
# Via MCP bridge
dossier = await mcp_foundry_get_journal(journal_id="HpblMVKt45NhKDuc")
# Returns full journal pages (GM-only, player can't see)
```

The dossier contains:
1. Identity & Role
2. Attributes & Skills
3. Bonds & Motivations
4. Disorders & Gear
5. Voice & Perception directives
6. Appendix: Knows / Fears-but-doesn't-know / Does-not-know
7. Binding play canon

---

## Combat

Delta Green combat uses Foundry's combat tracker:

1. **Initiative**: 1d10 + DEX/10 (tens digit)
2. **Actions**: Standard, Move, Free
3. **Attacks**: Skill roll (Firearms, Melee, Unarmed)
4. **Damage**: Applied to HP, armor reduces
5. **Conditions**: Wounded, Incapacitated, Dying, Unconscious, Shocked, Frenzied, Stunned

The GM bot uses `mcp_foundry_start_combat`, `mcp_foundry_next_turn`, `mcp_foundry_set_initiative`.

---

## Dice Rolls

All rolls via MCP (server-authoritative):

```bash
# Skill roll
mcp_foundry_roll_dice --formula "1d100" --target 70

# Initiative
mcp_foundry_roll_dice --formula "1d10 + 6"

# Damage
mcp_foundry_roll_dice --formula "1d10 + 2"
```

---

## Adventure Modules

### Delta Green: Extremophilia

The reference adventure. Module ID: `delta-green-extremophilia`

Key locations:
- Benthic Morgue
- Sheriff's Office
- Town Diner
- Reservoir
- Malmstrom AFB
- Water Treatment Plant
- Jacob Farm
- Hollow Farms

### Delta Green: Convergence

Completed campaign. Module ID: `delta-green-convergence`

---

## GM Bot Behavior (Delta Green Specific)

The doctrine skills handle Delta Green specifics:

| Aspect | Behavior |
|--------|----------|
| **SAN loss** | Narrated viscerally, tracked on sheet |
| **Bonds** | Tested under stress, can break |
| **Lethality** | No fudging. HP 0 = dying. |
| **Investigation** | Clues found via Search/Forensics, not handed out |
| **Time pressure** | Worldengine clocks track Benthic's packing schedule |
| **Secrecy** | NPCs lie, evade, report up chain |

---

## NPC Dossier Format

Each dossier is a GM-only journal with sections:

1. **Identity & Role** — Name, service, clearance, profession
2. **Attributes & Skills** — Full percentile breakdown
3. **Bonds & Motivations** — What they care about
4. **Disorders & Gear** — Mental state, equipment
5. **Voice & Perception** — Speech patterns, sensory details
6. **Appendix** — Knows / Fears / Doesn't know + binding canon

The GM bot reads the full dossier before the NPC's first significant appearance in a session.

---

## Troubleshooting

| Issue | Fix |
|-------|-----|
| Skills not found | Check Delta Green system version (2.0.1) |
| Embedded items not readable | Use `mcp_foundry_search_items` with actor filter |
| Journal text truncated | Patched bridge increases `FOUNDRY_JOURNAL_TEXT_LIMIT=20000` |
| Combat not starting | Check `mcp-api` user has Assistant GM role |