# Repository Layout

What each directory is *for* — its kind, its entrance, and where a new file
belongs — is `docs/architecture/containers.md`. This page is the file-level
tree.

```
ttrpg-gm/
├── .github/workflows/       # CI/CD pipelines
├── bot/skills/              # GM doctrine skills (source of truth)
│   ├── ttrpg-ai-gm/         # Core GM identity & loop
│   ├── ttrpg-campaign-tools/ # Session workflow, tick, doctor
│   ├── ttrpg-dialogue-craft/ # NPC dialogue, 8/10 test
│   ├── ttrpg-foundry-bridge/ # Foundry MCP tool wrappers
│   ├── ttrpg-narrator/      # Prose style, sensory, pacing
│   ├── ttrpg-owner-directives/ # User's standing orders
│   ├── ttrpg-prep/          # Pre-game protocol
│   ├── ttrpg-prohibitions/  # Banned clichés, prose rules
│   ├── ttrpg-screen-ops/    # Screen driving (CUA)
│   ├── ttrpg-voice-directive/ # NPC voice cards
│   ├── ttrpg-vtt-table/     # VTT table management
│   ├── foundry-vtt-gm-operations/ # Foundry deep reference
│   ├── ttrpg-npc-dossiers/  # NPC dossier workflow
│   └── ttrpg-world-engine/  # Worldengine reference
├── bridge/
│   ├── foundry/             # Everything that speaks to Foundry
│   ├── systems/             # Dice, roll requests, system rules
│   ├── ttrpg-gm-bridge/     # The module that runs inside Foundry
│   ├── vendor/              # Patched Foundry MCP bridge (generated)
│   │   ├── foundryvtt-mcp/
│   │   └── setup.sh         # Regenerates the patched build
│   └── cozyvtt/             # CozyVTT MCP bridge (own pyproject, own venv)
│       └── launch_cozyvtt_mcp.py
├── worldengine/             # Offscreen timeline engine
│   ├── __main__.py          # CLI entry
│   ├── cli.py               # All commands
│   ├── engine.py            # Core logic (tick, events, actors)
│   ├── experience.py        # Memory system (experiences, location cards, NPC profiles)
│   ├── store.py             # JSON persistence, actor states
│   ├── clock.py             # ISO8601 clock parsing
│   └── tests/               # 63 unit tests
├── scripts/
│   ├── install.sh           # One-time Hermes + profile setup
│   ├── new-campaign.sh      # Foundry campaign scaffold
│   ├── new-campaign-cozyvtt.sh # CozyVTT campaign scaffold
│   ├── sync-skills.sh       # Repo → profile skills copy
│   ├── doctor.sh            # Foundry health check
│   ├── doctor-cozyvtt.sh    # CozyVTT health check
│   ├── install-cozyvtt.sh   # CozyVTT one-shot installer
│   ├── pdf-to-cozyvtt.sh    # Wrapper: the one pipeline, CozyVTT backend
│   ├── adventure-watch.sh   # What the inbox watcher runs
│   ├── install-adventure-watch.sh # launchd WatchPaths job on adventures/inbox
│   └── voice-cards.py       # Prints, validates and tallies the Big Five cards
├── templates/
│   ├── campaign/            # Campaign scaffold files
│   │   ├── engine.json      # Worldengine initial state
│   │   ├── locations.txt    # Location seeds for location prep
│   │   └── offscreen-ledger.md # Ledger template
│   └── cozyvtt/
│       └── game-systems/
│           └── delta-green.json # Delta Green game system package
├── campaigns/               # YOUR campaign data (gitignored)
│   ├── extremophilia/       # Active Delta Green campaign
│   │   ├── engine.json
│   │   ├── experiences.jsonl
│   │   ├── location_cards.jsonl
│   │   ├── offscreen-ledger.md
│   │   └── npc-dossiers.md
│   └── .skill-sync/         # Skill sync backups
├── adventurekit/            # A published adventure in, an installable module out
│   ├── ir.py                # The contract: the VTT-neutral adventure
│   ├── source.py            # Stage 1a: the file, page by page
│   ├── extract.py           # Stage 1b: page-chunked extraction into the IR
│   ├── enrich.py            # Stage 2: voice cards, cast index, scene graph
│   ├── systems.py           # The one file that varies per game system
│   ├── llm.py               # stdlib-only model call; Completer is the seam
│   ├── runner.py            # Stage sequencing, resumable, with run.json
│   ├── cli.py               # convert / status / inbox / install / doctor
│   ├── inbox.py             # The drop folder
│   ├── render/
│   │   ├── base.py          # The seam: RenderResult in, files out
│   │   ├── foundry.py       # module.json + an Adventure compendium pack
│   │   ├── cozyvtt.py       # campaign scaffold + JSON + an import plan
│   │   └── pack-leveldb.mjs # Writes the pack with Foundry's own classic-level
│   ├── fixtures/            # Our own prose: the end-to-end test adventure
│   └── tests/               # The pipeline tests, plus read-pack.mjs
├── adventures/              # The drop folder (see adventures/README.md)
│   ├── inbox/               # Put a file here
│   ├── done/                # What has been converted
│   ├── inbox.json           # Which system, which tables to render
│   └── inbox.log            # One line per file: what it became, what was missing
├── pipeline/                # Retired. Shims that print the new command.
├── playkit/                 # System-agnostic runtime for a published adventure
│   ├── backend.py           # The VTT seam (the shape adventurekit/render copies)
│   ├── contract.py          # Fidelity contract and lint
│   ├── model.py             # Adventure and scene model
│   ├── runtime.py           # Play loop
│   ├── state.py             # play-state.json
│   └── cli.py               # brief / visit / status
├── docs/                    # This documentation (MkDocs)
│   ├── index.md
│   ├── quickstart-*.md
│   ├── setup-wizard.html
│   ├── architecture/
│   ├── systems/
│   ├── ops/
│   ├── dev/
│   ├── reference/
│   ├── philosophy.md
│   └── license.md
├── tests/                   # Worldengine tests (63 tests)
├── mkdocs.yml               # Documentation config
├── pyproject.toml           # Python package config
├── uv.lock                  # Locked dependencies
├── README.md                # This file
├── CHANGELOG.md
├── STATUS.md
└── AGENTS.md                # AI agent instructions
```

---

## Key Directories Explained

### `bot/skills/` — The GM's Brain

Every skill is a markdown file with YAML frontmatter. The installer copies these to Hermes profiles.

**Loading order matters:** Core skills load first, then domain skills.

| Skill | Purpose |
|-------|---------|
| `ttrpg-ai-gm` | Core GM identity, doctrine index, feedback ledger |
| `ttrpg-campaign-tools` | Session workflow, tick, doctor, actor/event mgmt |
| `ttrpg-narrator` | Prose style, show-don't-tell, sensory detail |
| `ttrpg-voice-directive` | NPC voice cards, 8/10 test |
| `ttrpg-dialogue-craft` | Dialogue technique, subtext, compression |
| `ttrpg-prohibitions` | Banned clichés, prose rules |
| `ttrpg-prep` | Pre-game protocol (read module end-to-end) |
| `ttrpg-foundry-bridge` | Foundry MCP tool wrappers |
| `ttrpg-world-engine` | Worldengine reference, experience store |
| `ttrpg-npc-dossiers` | NPC dossier workflow (read before voicing) |
| `ttrpg-owner-directives` | User's standing orders (feedback, prose, etc.) |
| `ttrpg-screen-ops` | CUA screen driving |
| `ttrpg-vtt-table` | VTT table management |

### `worldengine/` — The Clock

Pure Python, no external deps except stdlib. Deterministic.

| File | Responsibility |
|------|----------------|
| `engine.py` | Tick loop, event firing, actor state machine |
| `experience.py` | Experience store, location cards, NPC profiles, surprise, retrieval, reflection |
| `store.py` | JSON persistence, actor states, convergence |
| `clock.py` | ISO8601 parsing, duration parsing |
| `cli.py` | All CLI commands (status, tick, event, actor, etc.) |

### `bridge/` — VTT Connectors

Five jobs live here, one per subdirectory: `foundry/` holds the readers and
clients that speak to Foundry (a shell entrance, not a package), `systems/` the
dice and roll rules for the table, `ttrpg-gm-bridge/` the module that runs
inside Foundry, `vendor/` the generated patched MCP build, and `cozyvtt/` the
whole CozyVTT bridge as its own subproject. `bash bridge/check.sh` proves the
Foundry half end to end. `docs/architecture/containers.md` says which container
a new file belongs in.

### `campaigns/` — Private Data

**Never committed.** Each campaign is a directory with:

```
campaigns/NAME/
├── engine.json           # Worldengine state (schema v1)
├── game-system.json      # Copied game system (CozyVTT)
├── experiences.jsonl     # NPC memories (append-only JSONL)
├── location_cards.jsonl  # Per-place memories (append-only JSONL)
├── offscreen-ledger.md   # GM's narrative log
├── npc-dossiers.md       # NPC journal ID index
└── README.md             # Campaign notes
```

---

## Data Flow

```
Repo (bot/skills/) ──sync-skills.sh──→ Profile (~/.hermes/profiles/PROFILE/skills/)
                                                              │
                                                              ▼
User speaks → Hermes → Model → Tools → VTT/Worldengine → Result → Model → Narration
                                                              │
                                                              ▼
Campaign (campaigns/NAME/) ← Worldengine tick ← Events/Flags ← Model authors
```

---

## Adding a New Skill

1. Create `bot/skills/<name>/SKILL.md` (a directory) or `bot/skills/<name>.md`.
2. Run `./scripts/sync-skills.sh` — it globs the directory, so there is no list
   to edit. `--check` reports drift without changing anything.
3. The profile installs it as a link to the repo copy, so the repo is the only
   place the text lives.

---

## Adding a New Game System (CozyVTT)

1. Create `templates/cozyvtt/game-systems/<name>.json`
2. Import in CozyVTT Admin → Game Systems
3. Create campaign with that system
4. Done — GM doctrine is system-agnostic