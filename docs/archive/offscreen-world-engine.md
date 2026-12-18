# Offscreen World Engine — Architecture Outline

## Status: v0.1 built (2026-11-17)

`worldengine/` implements the deterministic half of this design: an in-game
clock at any granularity, a per-actor event table with scheduled and semantic
triggers, evidence flags, a convergence queue, the freeze audit, the wrap-up
pass, and a one-way importer for the hand-written ledger. 24 unit tests
(`python3 -m unittest discover -s tests`).

Deliberately not built: continuous wall-clock simulation — the fiction clock is
the only clock — and any model call inside the engine. The LLM authors events
and narrates convergence; the tick itself is arithmetic. Prior art behind those
two calls: `docs/archive/offscreen-world-engine-research-2026-11-17.md`.

## What the player wants

Everything offscreen must advance on in-game time, not only when a scene touches it. Player actions seed consequences that mature in hidden parallel timelines: an alien faction survives a barn fire, communicates across its network, and directs its assets to set traps. Those threads re-enter the visible narrative later, by cause and effect, not by GM fiat.

## Current state (v0)

The campaign's offscreen ledger (`campaigns/<id>/offscreen-ledger.md`) is advanced at every scene break and timestamped to the fiction's clock. It records faction moves, NPC schedules, and pending consequences. This is a file, not a live simulation. It works but it only moves when the GM touches it.

## Target architecture

- In-game clock decoupled from wall time, supporting every granularity from combat rounds to months between operations.
- Event/clock table per faction and significant NPC: pending triggers keyed to in-game timestamps and player actions.
- Semantic triggers, not numeric: "if the player learns the water source, the board sets a watch at the reservoir," not "T+3h, spawn event X."
- Advance-on-read evaluation (lazy) as the primary mode, with optional background ticks while the player is idle.
- Convergence points where offscreen threads detect cause-effect relevance and re-enter the visible narrative. The player sees only the effect, never the simulation.

## Research prompt

See `docs/archive/gemini-research-prompt-2026-10-25.md` for the full brief to Gemini Deep Research, covering prior art, patterns, MV design, convergence mechanics, and failure modes.

## Rules from the Convergence postmortem (2026-11-06)

Evidence and full analysis: `docs/archive/convergence-living-world-postmortem-2026-11-06.md`.
The campaign's offscreen layer worked when it was on, and the failures all
share one shape: lone human NPCs with phones and goals that were never
ticked. Binding rules below.

1. Reaction functions for every tracked NPC, not just factions: "X hears Y →
   X does Z by time T." Derive from the dossiers (they already contain
   them); the engine imports reactions, it does not invent them mid-scene.
2. Explicit state flags per NPC: ACTIVE / WAITING-ON(<trigger>) /
   STILLED-BY(<cause>) / DONE. Stillness is intentional annotation, never
   an accident; freeze audits become possible.
3. Owed-beats queue: every ticked NPC owes an on-screen or reachable
   pay-back; the engine schedules the convergence.
4. Freeze detector: any NPC not ticked in N scene-breaks gets asked in the
   tick pass why it is still identical.
5. Advance the ledger through the finale: run a world wrap-up pass that
   closes or defuses every pending consequence. The climax is where the
   engine earns its keep — and where Convergence went blind.
6. Write the NPC's next action when the player leaves them, as part of the
   scene-break hook, not at a later tick.

## Next steps

1. ~~Review the research findings.~~ Done 2026-11-17 — the brief was answered
   by a live web survey rather than a Gemini Deep Research run. Conclusion:
   keep the LLM at event authoring and convergence narration; the tick stays
   deterministic.
2. ~~Prototype the clock and event table in Python.~~ Done — `worldengine/`.
3. ~~Integrate into the GM bot session start/end hooks.~~ Done in doctrine
   (`bot/skills/ttrpg-campaign-tools.md`): `status` before the opener, `tick`
   at the scene break. The calls stay manual CLI steps, not a plugin.
4. ~~Migrate the offscreen ledger to the event table format.~~ Convergence
   migrated (51 entries, 8 sections, 22 actors). Its actors are `UNREVIEWED`
   until someone assigns state flags. Extremophilia initializes at its first
   scene, per its own rule that the clock starts with play.
5. First live use is the test that matters: run the engine through one full
   Extremophilia session, then review the freeze audit and the cost of a tick.

## Foundry orchestration goals (added 2026-10-25)

The GM currently uses Foundry through the CLI bridge: journals, actors, searches, dice. It does not drive the canvas. The staged goal:

**Phase 1, now.** Read the map and scene state, not just the text. Scene name, grid, token ids and coordinates, walls and doors where available. Use it to keep spatial truth consistent even in theater of the mind, and to frame distances and layouts accurately in prose.

**Phase 2, map-lite.** Set up the scene before play: place tokens, set the active scene, control vision and fog through the bridge where the API allows it. Verify with a screenshot. No per-turn canvas work.

**Phase 3, live orchestration.** The GM drives the on-screen environment as it narrates: token moves, fog reveal, lighting, handouts. Eventually voice in, voice out. This needs a computer-use agent and a cheaper model for the mechanical steps, because clicking is token-expensive and slow today. Do not start this until the offscreen engine is running and the cheap-model path is proven.
