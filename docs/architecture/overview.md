# Architecture Overview

The AI Game Master system has six core pieces. Each is independently verifiable.

---

## The Six Pieces

```
┌─────────────────────────────────────────────────────────────────┐
│                        YOU (the player)                         │
└────────────────────────────┬────────────────────────────────────┘
                             │ natural language
                             ▼
┌─────────────────────────────────────────────────────────────────┐
│  HERMES AGENT                                                 │
│  • Conversation management                                    │
│  • Model calls (DeepSeek via OpenRouter)                      │
│  • Tool execution (MCP, worldengine, skills)                  │
│  • Session persistence                                        │
└────────────────────────────┬────────────────────────────────────┘
                             │ MCP protocol
              ┌──────────────┴──────────────┐
              ▼                             ▼
┌─────────────────────────┐   ┌─────────────────────────────────┐
│   VTT (Foundry/Cozy)    │   │       WORLDENGINE               │
│  • Maps, tokens, sheets │   │  • Clock & calendar             │
│  • Adventure module     │   │  • Event table (scheduled/flag) │
│  • Dice, HP, conditions │   │  • Convergence (owed to table)  │
│  • Journals, handouts   │   │  • Actors (state, location)     │
└─────────────────────────┘   └────────────────────────────┬──────┘
                                                          │
                              ┌─────────────────────────────┴────────────┐
                              ▼                                          ▼
                    ┌───────────────────┐                    ┌───────────────────┐
                    │   MEMORY SYSTEM   │                    │  DOCTRINE SKILLS  │
                    │ • Experience store│                    │ • Prose style     │
                    │   (per-NPC)       │                    │ • Voice directives│
                    │ • Location cards  │                    │ • Prohibitions    │
                    │   (per-place)     │                    │ • Campaign tools  │
                    │ • Offscreen ledger│                    │ • NPC dossiers    │
                    │ • NPC profiles    │                    │ • Pre-game prep   │
                    │   (beliefs,       │                    │ • Foundry bridge  │
                    │    relationships) │                    │                   │
                    └───────────────────┘                    └───────────────────┘
```

---

## Data Flow

### Player Turn
1. You type: *"I search the desk for clues."*
2. Hermes sends to model with context (scene, NPC memories, location card)
3. Model decides: search action → calls `mcp_foundry_search` or `worldengine` tool
4. Tool executes → returns result (found item, nothing, complication)
5. Model narrates result in prose
6. You respond → loop continues

### Between Scenes (GM Turn)
```bash
# You run this between sessions
python3 -m worldengine tick my-campaign --by 4h --label "Day 1, evening" --append-ledger
```
1. Worldengine advances clock
2. Fires any scheduled events due now
3. Evaluates flag triggers (NPC reactions)
4. Records experiences for NPCs who witnessed events
5. Updates location cards
6. Appends narrative to offscreen ledger
7. You read the ledger to see what happened offscreen

---

## Key Design Decisions

### Advance-on-Read
The worldengine only advances when you ask. No background threads. The clock is fictional time, not wall-clock time.

### GM Authors Events
The model *writes* events (via tool calls). The engine only *fires* them on schedule or trigger. No autonomous simulation.

### Location Cards = Self-Correcting Memory
Every event the GM authors records an experience at the actor's `where`. When the party returns to a location, the GM reads the card. No "remember to remember" — the world holds the memory.

### Offscreen Ledger = GM's Private Log
The ledger is narrative, written by the GM bot at every tick. It tracks NPCs out of sight of characters and players. You read it to know what the world did while you weren't looking.

### No Hidden State
- Every dice roll printed (server-authoritative via MCP)
- Every tool call logged
- Every experience recorded with timestamp, type, consequence
- Every location card entry traceable to an event

---

## Profiles & Campaigns

| Concept | What It Is |
|---------|------------|
| **Hermes Profile** | Isolated AI instance — own config, skills, memory, Conduit notifications |
| **Campaign** | Directory under `campaigns/` with engine.json, experiences, ledger, etc. |
| **Game System** | Ruleset (Delta Green, CoC, D&D) — Foundry module or CozyVTT JSON package |

**Two profiles in this repo:**
- `ttrpg` — Foundry VTT path (your main profile)
- `bugbear-rodeo` — CozyVTT path (free VTT)

Both share the same repo skills (synced via `sync-skills.sh`) and same campaign data format.

---

## Verification Points

Every component has a doctor check:

```bash
# Foundry path
./scripts/doctor.sh --campaign my-campaign --profile ttrpg

# CozyVTT path
./scripts/doctor-cozyvtt.sh my-campaign bugbear-rodeo
```

Checks include: Hermes installed, profile exists, model configured, MCP bridge reachable, Foundry/CozyVTT responding, campaign scaffold present, worldengine runs, skills synced.

---

## Extending

### New Game System (CozyVTT)
1. Create `templates/cozyvtt/game-systems/<name>.json` (see Delta Green as template)
2. Import in CozyVTT Admin → Game Systems
3. Create campaign with that system
4. Done — GM doctrine is system-agnostic

### New Game System (Foundry)
1. Install Foundry module for the system
2. Ensure MCP bridge can read its actors/items/journals
3. GM skills handle the rest (doctrine is system-agnostic)

### New VTT
Implement an MCP bridge that exposes: actors, items, journals, scenes, dice, chat. The GM engine uses the same tool interface.