# Quick Start — Foundry VTT Path

You have a Foundry VTT license and an adventure module. This gets you playing in ~15 minutes.

---

## Prerequisites

- **Foundry VTT** installed and running (v12+)
- **Adventure module** installed in Foundry (Setup → Add-on Modules)
- **OpenRouter account** with API key (free tier works)
- **Node 18+**, **Python 3.11+**, **Git**

---

## One-Time Setup

```bash
# 1. Clone the repo
git clone https://github.com/luckrucksack/ttrpg-gm.git
cd ttrpg-gm

# 2. Install Hermes + GM profile
./scripts/install.sh --profile ttrpg
```

The installer:
- Creates Hermes profile `ttrpg`
- Installs doctrine skills (prose, voice, prohibitions, campaign tools, etc.)
- Configures the Foundry MCP bridge
- Runs a health check

---

## Foundry Configuration

1. In Foundry, create a user named **`mcp-api`** with the **Assistant GM** role
2. Install your adventure module (Setup → Add-on Modules → Install Module)
3. Note your Foundry URL (default: `http://localhost:30000`)

---

## Per Adventure: Create a Campaign

```bash
# Once per adventure
./scripts/new-campaign.sh my-campaign
```

This creates `campaigns/my-campaign/` with:
- `engine.json` — worldengine state (clock, actors, events)
- `offscreen-ledger.md` — GM's private narrative log
- `npc-dossiers.md` — index of NPC journal IDs
- `experiences.jsonl` — NPC memory store
- `location_cards.jsonl` — per-location memory cards

---

## Start Playing

```bash
hermes -p ttrpg
```

The bot connects to Foundry, reads the module, and waits for you.

**First thing to say:**
> "I'm ready to start. Run the opening scene."

---

## Between Sessions

```bash
# Advance the world clock (fires events, advances NPC plans)
python3 -m worldengine tick my-campaign --by 4h --label "Day 1, evening" --append-ledger

# Check world state with NPC memories
python3 -m worldengine status my-campaign --npc-memory --location "Benthic Morgue"

# Health check before next session
./scripts/doctor.sh --campaign my-campaign --profile ttrpg
```

---

## Syncing Updates

After pulling repo updates:
```bash
cd ~/ttrpg-gm
./scripts/sync-skills.sh --profile ttrpg
```

---

## Troubleshooting

| Problem | Fix |
|---------|-----|
| "Bridge not connected" | Check Foundry is running, `mcp-api` user exists, MCP server URL in profile |
| "Model not responding" | Check OpenRouter key in `~/.hermes/profiles/ttrpg/.env` |
| "Campaign not found" | Run `new-campaign.sh` first |
| "Skills drifted" | Run `sync-skills.sh --profile ttrpg` |

---

## Next Steps

- Read the [Architecture Overview](architecture/overview.md) to understand the pieces
- See [Campaign Management](ops/campaigns.md) for advanced operations
- Check [Reference](reference/worldengine-cli.md) for all worldengine commands