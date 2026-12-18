> **Status 2026-12-05:** the installer, doctor, campaign scaffold, skill sync,
> and quickstart are implemented and tested (see `docs/quickstart.md`). Still
> open: the clean-room run on another machine, a private campaign-data repo, and
> a second game system.

# Plug and play: what ships, what does not, and what it takes

Written 2026-12-05. The goal: a stranger with Hermes, a Foundry account, and a
published adventure built for Foundry can install this and play without
reverse-engineering the owner's machine.

## The honest answer today

No. The repository holds the code, the doctrine, and the design. Three layers
live outside it, and one of them is not installable at all yet.

### In the repository (public, luckrucksack/ttrpg-gm)

- `README.md`, `START-HERE.md`, `STATUS.md`, `AGENTS.md`
- `bot/skills/` — eight doctrine files, each with skill frontmatter
- `bridge/` — check script and the vendored patch build
- `playkit/` — system-agnostic runtime for published adventures, with tests
- `worldengine/` — offscreen timeline engine, with tests
- `pipeline/` — PDF to Foundry ingestion
- `scripts/setup.sh` — stale, and only prints manual instructions
- `docs/` — architecture, Foundry operations, research, publication site

### Outside the repository

- **Hermes profile state.** `ttrpg` and `extremophilia`: config, `.env`, skills,
  sessions, Bot Chat, memory. Nothing in the repo creates these. The two
  profiles are hand-built on one machine.
- **Foundry data.** Worlds, the Delta Green system, paid modules, handouts.
  Licensed material, so it cannot ship, but no installer checks or sets it up.
- **Campaign data.** `campaigns/extremophilia/` is gitignored; the work exists
  on this Mac only.

### And the Hermes "project"

Hermes has a Project primitive (named workspaces spanning folders). None exists
for TTRPG. The TTRPG work is grouped by profile, not by a project. Creating one
is optional, but it is the natural home for the repo plus the campaign folders
when someone runs more than one campaign.

## What plug and play actually requires

Definition of done: on a clean machine, a user runs one install command, answers
three questions (Foundry URL, an MCP user, a model provider key), and gets a
working GM bot whose first message is a readiness report. Then they install
their adventure module in Foundry and start a campaign.

The pieces missing, in dependency order:

1. **A shippable profile template.** `profile.yaml`, a `config.yaml` template
   with no absolute paths, `.env.example`, SOUL.md, and the doctrine skills
   installed as real skills rather than loose files.
2. **Skill registration.** Eight doctrine files exist with frontmatter, but only
   three `ttrpg-*` skills are registered in the profile (`ttrpg-world-engine`,
   `foundry-vtt-gm-operations`, `ttrpg-npc-dossiers`). A stranger's GM would
   not load the doctrine unless the install registers it.
3. **One installer.** `scripts/install.sh` that creates the profile, installs
   the skills, writes the MCP block with resolved paths, seeds an empty
   campaign from `templates/campaign/`, and runs the doctor.
4. **A doctor that fails loudly.** Checks: Foundry reachable, system present,
   `mcp-api` user works, bridge tool count, skills registered, module journals
   and pack present, world has the expected journals.
5. **A supported-adventure contract.** What "optimized for Foundry" means here:
   the module carries journal text and a compendium pack the GM can read. The
   GM reads the module, it does not improvise around a PDF. Document the shape
   and have the doctor verify it.
6. **A campaign template and a data boundary.** `templates/campaign/` with
   README, gm-notes, timeline, ledger, scenario.yaml, npc-voices. Campaign data
   stays private (a separate private repo or local only); the public repo keeps
   code and doctrine.
7. **A second-system test.** The claim is system-agnostic. Only Delta Green and
   Foundry 14 have been exercised. A D&D or Call of Cthulhu smoke test would
   prove the seams.

## Recommended build order

1. Profile template plus skill registration plus `.env.example`.
2. `scripts/install.sh` and `scripts/doctor.sh` with real failure messages.
3. `templates/campaign/` extracted from the Extremophilia folder with the
   campaign-specific content stripped.
4. Adventure-support documentation and the module-shape checks.
5. Clean-room test: a fresh profile on this Mac, then on the mini PC.
6. Publish a quickstart that assumes nothing beyond Hermes and Foundry.

## What stays out

- Paid module text, world data, character sheets, and campaign notes. The repo
  is public; licensed content never enters it.
- Secrets. `.env.example` documents the names; values are the user's.
- The owner's bot chat history and memory store.

## The one architectural decision still open

Whether the shipped artifact is a Hermes profile export (simple, opaque) or a
template plus installer (transparent, more work). The installer is better for
strangers because it can diagnose; the export is better for cloning the owner's
exact setup. Recommendation: ship the installer, keep the export as the
owner-to-owner migration path.
