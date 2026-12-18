# AI Game Master for Published TTRPG Adventures

Run published adventures with an AI that narrates, voices NPCs, tracks the world, and plays fair. Self-hosted. No subscription. Your data stays yours.

---

## What This Is

You own a Foundry VTT module (Delta Green: Extremophilia, Call of Cthulhu, D&D 5e, etc.) or play on CozyVTT (free, open source). This system connects an AI to your VTT so the AI can:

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

## Who This Is For

- **Solo players** who want a real GM, not a choose-your-own-adventure
- **GMs** who want to play instead of run, using adventures they already own
- **Groups** where nobody wants to prep 10 hours for a 3-hour session
- **Anyone** who likes the idea of an AI that *actually uses* the VTT, not just chats about it

---

## What You Need

| Thing | Why | Cost |
|-------|-----|------|
| **Foundry VTT license** (Option A) | Full-featured VTT | $50 one-time |
| **CozyVTT** (Option B) | Free, open-source VTT | Free |
| **Adventure module** | The content you'll play | $15–50 each |
| **OpenRouter account** | Model API access (DeepSeek, etc.) | Free tier → ~$5/mo |
| **Docker** | Runs CozyVTT | Free |
| **Mac/Linux/WSL2** | Host machine | You have one |

**Optional but recommended:** A dedicated machine (Mac mini, Bmax B1 Pro, old laptop) so your main computer isn't the server.

---

## Two Ways to Run It

### Option A: Foundry VTT (Full Featured)
- Best lighting, modules, character sheet automation
- Delta Green 2.0.1 system, official modules
- You already know it

### Option B: CozyVTT (Free, Open Source)
- No $50 license
- Game systems = one JSON file (we built Delta Green for you)
- Basic fog of war, tokens, sheets, dice
- MCP bridge built for AI GM use

**Start with whichever you already have.** The GM engine works with both.

---

## Quick Start (Foundry Path)

```bash
# 1. Clone the repo
git clone https://github.com/luckrucksack/ttrpg-gm.git
cd ttrpg-gm

# 2. Install Hermes + GM profile (one-time)
./scripts/install.sh --profile ttrpg

# 3. In Foundry: create user "mcp-api" with Assistant GM role
# 4. Install your adventure module in Foundry

# 5. Create a campaign (once per adventure)
./scripts/new-campaign.sh my-campaign

# 6. Start the GM
hermes -p ttrpg
```

Then talk to it: *"I'm ready. Run the opening scene."*

---

## Quick Start (CozyVTT Path — Free VTT)

```bash
# 1. Start CozyVTT
git clone https://github.com/CheekyChinchilla/CozyVTT.git ~/CozyVTT
cd ~/CozyVTT
cp .env.example .env
# Edit .env: DATABASE_PASSWORD, SESSION_SECRET, CORS_ORIGIN=http://localhost
docker compose up -d
# Open http://localhost → run setup wizard → create admin account

# 2. In CozyVTT Admin → Game Systems → Import delta-green.json
#    (from this repo: templates/cozyvtt/game-systems/delta-green.json)

# 3. Create campaign in CozyVTT, copy its UUID from the URL

# 4. Configure Hermes profile
hermes profile create bugbear-rodeo
hermes -p bugbear-rodeo config set env.GEMINI_API_KEY "YOUR_KEY"
hermes -p bugbear-rodeo config set mcp_servers.cozyvtt.env.COZYVTT_URL "http://localhost:8899"
hermes -p bugbear-rodeo config set mcp_servers.cozyvtt.env.COZYVTT_EMAIL "your@email.com"
hermes -p bugbear-rodeo config set mcp_servers.cozyvtt.env.COZYVTT_PASSWORD "your-password"
hermes -p bugbear-rodeo config set mcp_servers.cozyvtt.env.COZYVTT_CAMPAIGN_ID "YOUR_UUID"

# 5. Sync skills & create campaign
cd ~/ttrpg-gm
./scripts/sync-skills.sh --profile bugbear-rodeo
./scripts/new-campaign-cozyvtt.sh my-campaign delta-green
./scripts/doctor-cozyvtt.sh my-campaign bugbear-rodeo

# 6. Play
hermes -p bugbear-rodeo
```

**Full step-by-step wizard:** [docs/setup-wizard.html](setup-wizard.html) — open it in your browser, it checks each step for you.

---

## How It Works (Plain Language)

### The Pieces

1. **Hermes Agent** — The AI runtime. Runs locally. Manages the conversation, calls the model, executes tools.
2. **Foundry VTT / CozyVTT** — The virtual tabletop. Holds maps, tokens, character sheets, the adventure module.
3. **MCP Bridge** — A small server that lets Hermes *talk* to the VTT. Read journals, move tokens, roll dice, get HP.
4. **Worldengine** — The offscreen clock. Tracks time, fires scheduled events, advances NPC plans, logs everything.
5. **Memory System** — NPCs remember. Location cards store what happened where. The GM reads them on return.
6. **Doctrine Skills** — The GM's "brain." Prose style, prohibited clichés, voice directives, campaign procedures.

### The Loop

```
You speak → Hermes calls model → Model decides action → Tools hit VTT/Worldengine →
Result returns → Model narrates → You speak → (repeat)
```

**No hidden state.** Every roll is printed. Every NPC decision is logged. You can audit the whole session.

---

## What the GM Actually Does

| Capability | How |
|------------|-----|
| Read the module | MCP bridge queries Foundry/CozyVTT journals, actors, items, scenes |
| Narrate | Model writes prose; doctrine skills enforce style (no clichés, sensory detail, distinct NPC voices) |
| Voice NPCs | Each significant NPC has a dossier (GM-only journal). GM reads it before speaking. |
| Run combat | Real dice via MCP (server-authoritative). Initiative, HP, conditions on sheets. |
| Track time | Worldengine clock. Scheduled events fire. NPCs react via flag triggers. |
| Remember | Experience store (per-NPC), location cards (per-place), offscreen ledger (GM's private log) |
| Prep between sessions | `doctor.sh` verifies health. `tick` advances clocks. `status --npc-memory` briefs the GM. |

---

## Proven On

- **Delta Green: Extremophilia** (ongoing)
- **Delta Green: Convergence** (completed)
- Custom homebrew (via pipeline: PDF → MarkItDown → LLM → Foundry JSON)

System-agnostic doctrine. Delta Green is the reference implementation.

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
└── docs/                 # Architecture, quickstart, setup wizard
```

---

## Common Tasks

```bash
# Start a session
hermes -p ttrpg                    # Foundry profile
hermes -p bugbear-rodeo            # CozyVTT profile

# Advance time (between scenes)
python3 -m worldengine tick my-campaign --by 4h --label "Day 1, evening" --append-ledger

# Check world state
python3 -m worldengine status my-campaign --npc-memory --location "Benthic Morgue"

# Add a memory manually (if GM forgot)
python3 -m worldengine experience add my-campaign "Sheriff Potter" "Heard feds asking about water" --type hearsay --consequence high --flag-name feds_asking_water

# Sync latest skills from repo
./scripts/sync-skills.sh --profile ttrpg
./scripts/sync-skills.sh --profile bugbear-rodeo

# Health check before play
./scripts/doctor.sh --campaign my-campaign --profile ttrpg
./scripts/doctor-cozyvtt.sh my-campaign bugbear-rodeo
```

---

## Cost Breakdown

| Item | Monthly | Notes |
|------|---------|-------|
| OpenRouter (DeepSeek V3) | $2–8 | 4–8 sessions/mo |
| VPS (optional) | $4–20 | If not hosting at home |
| Foundry license | $0 | One-time $50 |
| Adventure modules | $0 | One-time per adventure |
| **Total** | **$2–28** | vs $15–50/mo for Roll20 Pro + modules |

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
- **Docs:** https://luckrucksack.github.io/ttrpg-gm/
- **Setup Wizard:** `docs/setup-wizard.html` (open in browser)
- **Issues:** https://github.com/luckrucksack/ttrpg-gm/issues

---

## License

MIT. Do what you want. Attribution appreciated but not required.

The adventure modules you play (Delta Green, Call of Cthulhu, D&D, etc.) are **not** included — you buy those from their publishers. This engine runs them; it doesn't redistribute them.