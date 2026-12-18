# TTRPG-GM — AI Game Master for Published Adventures

Run published TTRPG adventures with an AI that narrates, voices NPCs, tracks the world, and plays fair. Self-hosted. No subscription. Your data stays yours.

---

## What This Does

You own a Foundry VTT module (Delta Green: Extremophilia, Call of Cthulhu, D&D 5e, etc.) or play on **CozyVTT** (free, open source). This system connects an AI to your VTT so the AI can:

- **Read the module** — rooms, NPCs, events, handouts, maps
- **Narrate scenes** — prose, not boxed text; it improvises within the adventure
- **Voice NPCs** — distinct voices, motives, secrets; they remember what you did
- **Run mechanics** — real dice rolls on your sheets, real HP/SAN/WP tracking
- **Track the world offscreen** — NPCs move, factions scheme, clocks tick while you're not looking
- **Play fair** — no fudging, no hidden rails; the dice fall where they fall

**Cost:** ~$0.05–0.15 per 4-hour session (DeepSeek via OpenRouter).  
**Host:** Your Mac, a mini PC, or a small VPS.  
**License:** MIT. The engine is free; you buy the adventure modules you play.

---

## Quick Start

| Path | Best For | Time |
|------|----------|------|
| [Foundry VTT](quickstart-foundry.md) | You already own Foundry, want full features | ~15 min |
| [CozyVTT (Free)](quickstart-cozyvtt.md) | No $50 license, want open-source stack | ~25 min |
| [Interactive Wizard](setup-wizard.html) | Step-by-step with live checks | ~30 min |

---

## Two VTT Options

### Foundry VTT (Option A)
- One-time $50 license
- Best lighting, modules, character sheet automation
- Delta Green 2.0.1 system, official modules
- 1000+ community modules

### CozyVTT (Option B — Free)
- AGPLv3, self-hosted via Docker
- Game systems = one JSON file (we built Delta Green for you)
- Basic fog of war, tokens, sheets, dice
- MCP bridge built for AI GM use
- No license cost ever

**The GM engine works with both.** Start with whichever you already have.

---

## Proven On

- **Delta Green: Extremophilia** (ongoing)
- **Delta Green: Convergence** (completed)
- Custom homebrew (via pipeline: PDF → MarkItDown → LLM → Foundry JSON)

System-agnostic doctrine. Delta Green is the reference implementation.

---

## Architecture Overview

```
You speak → Hermes calls model → Model decides action → Tools hit VTT/Worldengine →
Result returns → Model narrates → You speak → (repeat)
```

**No hidden state.** Every roll is printed. Every NPC decision is logged. You can audit the whole session.

### Core Components

| Component | Role |
|-----------|------|
| **Hermes Agent** | AI runtime, conversation management, tool execution |
| **Foundry VTT / CozyVTT** | Virtual tabletop — maps, tokens, sheets, adventure module |
| **MCP Bridge** | Lets Hermes talk to the VTT (read journals, move tokens, roll dice) |
| **Worldengine** | Offscreen clock — tracks time, fires events, advances NPC plans |
| **Memory System** | NPCs remember. Location cards store what happened where. |
| **Doctrine Skills** | GM's "brain" — prose style, prohibitions, voice directives, procedures |

---

## Repository Layout

```
ttrpg-gm/
├── bot/skills/           # GM doctrine (prose, voice, prohibitions, campaign tools)
├── bridge/               # Pinned Foundry MCP bridge + CozyVTT MCP bridge
├── worldengine/          # Offscreen clock, events, memory, NPC profiles
├── scripts/              # install.sh, new-campaign.sh, sync-skills.sh, doctor.sh
├── templates/
│   ├── campaign/         # Campaign scaffold (engine.json, ledger, etc.)
│   └── cozyvtt/game-systems/delta-green.json  # Free VTT game system
├── campaigns/            # YOUR campaign data (gitignored, private)
├── pipeline/             # PDF → Foundry import (experimental)
├── playkit/              # System-agnostic published-adventure runtime
└── docs/                 # This documentation site
```

---

## Philosophy

- **Published adventures first.** Human authors write the skeleton. AI fills the joints.
- **No SaaS.** You host it. You own the data. No account required to play.
- **Verifiable.** Every roll printed. Every tool call logged. No "trust me."
- **Extensible.** Add a game system → drop in a JSON package (CozyVTT) or module (Foundry).
- **Solo-friendly.** Built for one player + AI GM. Scales to groups.

---

## Links

- **Repo:** https://github.com/luckrucksack/ttrpg-gm
- **Issues:** https://github.com/luckrucksack/ttrpg-gm/issues
- **Discussions:** https://github.com/luckrucksack/ttrpg-gm/discussions