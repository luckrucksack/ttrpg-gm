# campaigns/ — campaign data layer

Campaign data is **not part of the codebase**. Everything under this directory is
gitignored by default (licensed PDFs, character sheets, world state, session logs,
and notes entangled with published scenarios) and never enters the repo or GitHub.
Only this README and explicitly cleared owner-authored files allowlisted in
`.gitignore` are tracked here — this README documents the layout contract.

## Which campaign folder is live

- **`extremophilia2/` — LIVE.** Played by the `extremophilia-actual-play` bot.
  Holds the hyperlocal dossier, the map set, the scenario declaration and the
  play state. The folder keeps its name; the bot that plays it changed on
  2026-12-12 when the `extremophilia2` profile was retired.
- **`extremophilia/` — RETIRED.** The first playtest. Kept as a journal of
  mistakes. Do not append play material there.
- `delta-green-convergence/`, `dying_earth/` — finished or dormant; read for
  continuity only.
- `active/` — the bridge's event log and scratch state, not a campaign.

A game master bot reads its own campaign folder, never a sibling's.

## Layout

```
campaigns/
├── README.md               # this file (tracked)
├── _inbox/                 # staging for acquired PDFs before sorting into a campaign
│   ├── drivethrurpg/
│   ├── humble_bundle/
│   └── organized_pdfs/
├── <campaign_id>/          # one directory per campaign
│   ├── adventures/         # licensed adventure PDFs / markdown (never commit)
│   └── source/             # any local module/JSON source material (never commit)
```

## How campaign data flows in this architecture

- **Foundry VTT** is the source of truth for world state at the table: actors,
  scenes, combat, journals imported from adventures.
- **TencentDB Agent Memory (:8421)** holds campaign narrative state: session
  logs, NPC relationship state, plot threads.
- This directory holds only the **source material** (licensed PDFs, purchased
  modules, local notes) that feeds the ingestion pipeline:

```
campaigns/<id>/adventures/foo.pdf  →  pipeline/ingest.py  →  pipeline/output/foo/
                                                              → GM Bot imports via Foundry MCP
```

- **NPC dossiers** — live in the campaign's Foundry world as GM-only journals,
  not here. There is exactly one copy: the journal the GM reads and voices the
  character from. The authoring standard and blank sheet sit in the same world
  (`NPC Dossier — Writing Standard (GM)`) — duplicate it to build a new NPC.

Nothing under `campaigns/` is read at runtime by the GM or the pipeline except
the file you point `ingest.py` at.

## Rules of the layer

- Never commit anything under `campaigns/` except this README and explicitly
  cleared owner-authored files allowlisted in `.gitignore`. Nothing derived from a
  published product may ever be committed.
- `_inbox/` is staging only: sort acquisitions into the right campaign,
  don't leave organized structure there.