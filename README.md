# TTRPG Game Master — AI-Powered Published Adventure Runner

An AI Game Master that runs published TTRPG adventures in Foundry VTT with a
Hermes Agent bot as the GM.

**What it does**

- You own the Foundry module; the GM reads it, preps it, and runs it.
- It narrates, voices NPCs, tracks the clock, and advances an offscreen world.
- It plays crunchy: real rolls, real sheets, real consequences.
- It is system-agnostic in doctrine, tuned and tested first on Delta Green.

**What you need**

- Hermes Agent, installed and working
- Foundry VTT with a world and a game system
- Node 18 or newer
- A model provider key (OpenRouter by default)
- A published adventure you own, ideally with a Foundry module

## Quick start

```bash
git clone https://github.com/luckrucksack/ttrpg-gm.git
cd ttrpg-gm
scripts/install.sh --profile ttrpg
```

The installer creates the Hermes profile, installs the doctrine skills, points
the profile at your model, configures the Foundry bridge, and runs a health
check. It is safe to run again. It does not create a campaign; that waits until
you have an adventure, with `scripts/new-campaign.sh NAME`.

Then:

1. In Foundry, create a user named `mcp-api` with the Assistant GM role.
2. Install your adventure module in Foundry (Setup, Add-on Modules).
3. When you are ready to run it: `scripts/new-campaign.sh my-campaign`.
4. Start the GM: `hermes -p ttrpg`.
5. Read the module end to end before the first scene.

Full instructions, including the non-interactive form and troubleshooting:
`docs/quickstart.md`.

## What the installer does not do

It does not install Foundry, buy or install modules, or copy licensed text into
the repository. Campaign data lives under `campaigns/`, which is gitignored.

## Repository layout

- `pipeline/` — PDF adventure ingestion (MarkItDown and an LLM), the fallback
  when a module has no readable Foundry text. Experimental: needs MarkItDown
  installed, and the installer does not install it.
- `bridge/` — the pinned, patched Foundry MCP bridge and its health check.
- `bot/skills/` — the AI GM doctrine set, plus `packages/` with the runtime
  skills the installer registers.
- `playkit/` — the system-agnostic published-adventure runtime.
- `worldengine/` — the offscreen timeline engine.
- `scripts/` — `install.sh`, `new-campaign.sh`, `sync-skills.sh`, `doctor.sh`, `setup.sh`.
- `templates/campaign/` — the campaign scaffold every campaign starts from.
- `campaigns/` — private campaign data. Never committed.
- `docs/` — architecture, operations, research, and the MkDocs site.

## License

MIT
