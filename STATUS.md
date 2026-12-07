# STATUS

**Current as of 2026-12-07.** New since the previous entry: `playkit/`, the
adventure runtime — canon declared as YAML, five fidelity invariants checked by
`python3 -m playkit lint`, improvisation admitted only when it names a printed
anchor, and a VTT-agnostic intent seam so Foundry is one backend rather than the
architecture. 17 tests. Design in `docs/playkit-architecture.md`, review packet in
`docs/review-brief.md`. Also new: `bot/skills/ttrpg-owner-directives.md`, the
generalised record of the owner's 52 standing instructions, and a where-in-time
line whose form follows the game system rather than a fixed 24-hour convention.

**Previous (2026-12-06).** The Convergence campaign is complete. The AI GM
doctrine set includes the Pre-Game Protocol (`bot/skills/ttrpg-prep.md`) and
the consolidated voice directive (`bot/skills/ttrpg-voice-directive.md`). The
offscreen world engine is built and exercised end to end; the next test is
running it in play. Actor reads are system-agnostic; a player-action feed exists
and is off until the module is enabled in the world.

**Dice.** Checks run inside a Foundry client through the game system's own roll
entry point (`createDGRollFromDataset` → `processDGRoll`, named as data in
`bridge/systems/deltagreen.json`): the system reads the target off the sheet,
applies the situational modifier to it, evaluates Foundry's dice, and posts its
own card. Public by default; `secret` maps to `options.messageMode = "gm"` and is
a per-roll exception with a stated reason. Proven live on 2026-12-06 against
Ghent: `Alertness` target 30, then target 10 with a −20 modifier, three distinct
totals, cards read back from Foundry's chat log with matching numbers, secret
card whispered. With no GM client connected a check fails loudly and posts
nothing — a bare die is never substituted. Bare formulas (damage, tables) still
use the local evaluator and say so on the card; uniformity there is measured, not
asserted (`node tests/rng_proof.mjs 10000`).

**Module.** Enabling is a world setting and the bridge writes it:
`ensure_module_enabled` (35th tool) merges `ttrpg-gm-bridge: true` into
`core.moduleConfiguration` preserving every other entry, writes the module's
receiver URL and token, and proves it by reading the setting back. `bridge/check.sh`
reports it and repairs it. A client must reload once after first enabling.

## Where things stand

- **Campaign:** `delta-green-convergence` finished. The world `deltagreen`
  holds the character, the dossiers, and the adventure outline journal.
  Campaign files (sheet mirror, GM notes, offscreen ledger, research) live in
  `campaigns/delta-green-convergence/` and are not tracked.
- **CAMPAIGN_TIMELINE (2026-11-04):** `campaigns/extremophilia/timeline.md`
  is the running index; the GM appends a block per session and answers
  timeline queries from it + Foundry journals via the bridge. Cheap path
  adopted (doctrine in `bot/skills/ttrpg-campaign-tools.md`, session
  conclusion step 3); Graphiti stays parked.
- **GM bots:** `ttrpg` holds the Convergence history; `extremophilia` is a
  cloned bot profile (deepseek flash, same doctrine via `skills.external_dirs`)
  with its own permanent Bot Chat for the next campaign.
- **GM doctrine:** eight files in `bot/skills/`: core (`ttrpg-ai-gm.md`), prep,
  voice directive, dialogue craft, narrator, prohibitions, campaign tools,
  foundry bridge. All read before narrating.
- **Doctrine transfer (2026-12-03):** the non-adventure doctrine that had
  accumulated in the Extremophilia profile (dialogue craft, narrative style,
  Foundry operations, NPC dossiers) now lives in this repo. The profile keeps
  its campaign files and history; the repo is the single home for doctrine.
  The deep Foundry reference is `docs/foundry-operations/`, and the bridge
  helpers are `bridge/foundry-call.py`, `bridge/read-world.cjs`, and
  `bridge/read-journals.py`.
- **Actor reads and writes (2026-12-05):** the vendored bridge maps Delta
  Green's `system.health` / `wp` / `sanity`, so `get_actor_details` and
  `search_actors` report real HP, WP and sanity instead of Unknown, and
  `update_actor_attributes` is proven end to end against the world's LevelDB.
  Who owns which copy of state, and why a mirror desyncs:
  `docs/foundry-operations/state-authority.md`.
- **Table rules in force:** crunchy with coaching; name the skill and the
  sheet value on every check; stop at every roll; real open GM rolls; doubles
  verified digit by digit; WP spent before the roll; marked failures improve
  at session end; fiction first, no meta.
- **Offscreen world engine (2026-11-17):** `worldengine/` is the v1 prototype —
  in-game clock, event table with scheduled and semantic triggers, evidence
  flags, convergence queue, freeze audit, wrap-up pass, ledger importer; 24
  tests. Doctrine wired into `ttrpg-campaign-tools.md` (status before the
  opener, tick at the scene break). Convergence's ledger is migrated: 51
  entries, 8 sections, 22 actors awaiting state flags. Not yet exercised in
  live play. Architecture: `docs/architecture/offscreen-world-engine.md`.
- **Docs site:** MkDocs publishes `docs/` to GitHub Pages. Older architecture
  revisions are in `docs/archive/`. The repo map is `docs/REPO-MAP.md`.

## Verified environment

- Foundry VTT 14.365 on `:30000`, launchd service, world `deltagreen`, system
  `deltagreen` 2.0.1 (upgraded from 1.7.0 and migrated 2026-11-03).
- Bridge: vendored patched `foundryvtt-mcp` (full journal reads, journal
  delete, Delta Green vitals mapped so actor reads report HP/WP/SAN).
  `bash bridge/check.sh` is the gate. Tool count printed by the script.
- Memory store: `~/.memory-tencentdb/ttrpg-memory`, embeddings on, hybrid
  search.

## Next

1. Exercise the engine in play: the first Extremophilia scene initializes the
   clock, the actor set, and the event table; review the freeze audit after the
   session, not before.
2. Triage Convergence's migrated actors to state flags (three of the 22 are the
   same man under different names), or leave them as an archive.
3. Add map and token awareness to the GM workflow: read scene and token data
   through the bridge even when playing theater of the mind.
4. Evaluate on-screen Foundry orchestration (fog, tokens, lighting) as a
   later phase, cost-conscious.

## Pointers

- Migration plan (Bmax mini PC): `docs/migration-mini-pc-2026-11-18.md`
- Plug-and-play gap analysis: `docs/plug-and-play-2026-12-05.md`
- Install and verify: `scripts/install.sh`, `scripts/doctor.sh`; guide in `docs/quickstart.md`
- Real state: `bridge/read-world.cjs` (every collection), `playkit`
  `play-state.json`, `worldengine` `engine.json`; who owns which copy:
  `docs/foundry-operations/state-authority.md`
- Future work with triggers: `docs/FUTURE.md`
- History: `CHANGELOG.md`
- Reading order and gaps: `docs/REPO-MAP.md`
- Conventions: `AGENTS.md`
- Living-world lessons (2026-11-06): `docs/convergence-living-world-postmortem-2026-11-06.md`
