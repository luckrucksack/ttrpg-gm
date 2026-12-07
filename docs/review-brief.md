# Review Brief

Written 2026-12-07 for an outside reviewer who cannot clone the repository and is reading pasted text. If you are that reviewer, read this first: it states what exists, what does not, and what evidence there is.

## What this repository is

An AI game master that runs **published** tabletop adventures in Foundry VTT. Three parts: a doctrine set that governs how the GM behaves, a bridge that lets the GM read and write a live Foundry world, and two small engines, one for the offscreen world and one for the adventure structure itself. It is not a rules engine and it does not implement any game system's mechanics; the system in Foundry does that.

## Corrections to premises you may have been given

**There is no "Foundry ghost module" in this repository.** Nothing by that name exists in any commit, tracked file, module manifest or document. If you were asked to review one, it is not here.

**There is no "Hermes tool schema" document here.** The MCP tool definitions exist, but inside a vendored third-party build at `bridge/vendor/foundryvtt-mcp/`, which is gitignored and reconstituted by `bridge/vendor/setup.sh`. It is a dependency, not an artifact of this project. The project's own contract with the tool layer is `bridge/foundry-call.py` plus the doctrine in `bot/skills/ttrpg-foundry-bridge.md`.

**There is a live relay, and it is not a WebSocket pipeline.** `bridge/ttrpg-gm-bridge/` is a Foundry *module* whose client script polls a local receiver for roll requests and executes them inside the running Foundry client, so the game system's own roll entry point produces the result and Foundry's own chat card is posted. The reason is fidelity, not architecture taste: a GM process cannot compute a Delta Green check correctly without reading the sheet's target and letting the system apply modifiers, and a fabricated die would be indistinguishable from a real one in the transcript. Polling with an `x-foundry-client: 1` heartbeat header was chosen over WebSockets so that a health probe cannot make a roll look deliverable. Rolls are public by default; a secret roll is a per-roll exception with a stated reason and is whispered through `options.messageMode = "gm"`. With no client connected, a check fails loudly and posts nothing.

## The parts, with sizes

`playkit/` — 870 lines including tests. The adventure runtime: canon declared as data (nodes, clues, conclusions, ticks, cast), a fidelity contract, tethered improvisation, and a VTT-agnostic seam. Design: `docs/playkit-architecture.md`.

`worldengine/` — 1416 lines. The offscreen world: actors, clocks, semantic triggers, convergence, and a CLI that emits a wrap-up report.

`bridge/` — the Foundry integration: actor reads against the world's own LevelDB (`read-actor.cjs`), per-system profiles (`systems/deltagreen.json`, plus Call of Cthulhu 7e and D&D 5e fixtures), the roll relay module, and `foundry-call.py` for one-shot tool calls.

`bot/skills/` — 1994 lines of doctrine, nine files. `ttrpg-owner-directives.md` is the record of the standing instructions the owner has given, generalised so they apply to any adventure and any system. `ttrpg-voice-directive.md` governs prose. `ttrpg-foundry-bridge.md` governs the table.

## The claim that matters, and how it is checked

The central design claim is that authored adventure content and improvised content can be the same kind of object, distinguished by provenance and gating, so that fidelity and flexibility stop competing. Two mechanisms carry it:

**Five fidelity invariants**, each a boolean check over the declaration: every reference resolves; every truth is reachable by three independent routes; no node is stranded; the clock names actors that exist; invented material names its anchor.

**A counted flexibility namespace.** `bridge.clue()`, `bridge.actor()` and `bridge.scene()` refuse to accept anything that does not name a piece of declared canon as its anchor, and `bridge.audit()` lists every invented element with its tether. `contract.drift()` combines provenance counts with coverage and a bypassed-node list, because counting alone cannot tell a campaign carrying mortar from one that has quietly replaced the wall.

**Its honest limit, stated in the code:** none of this detects a GM who contradicts a printed fact without adding material. That class of drift is caught only by reading the source page before running a scene.

## Evidence, reproducible

- `python3 -m unittest discover -s playkit/tests` — 17 tests, pass.
- `python3 -m unittest discover -s tests` — 63 tests, pass.
- `python3 -m compileall -q playkit worldengine` — clean.
- `python3 -m playkit lint campaigns/<campaign>/scenario.yaml` — for the campaign in progress: 10 nodes, 24 clues, 5 conclusions, 14 clock ticks, 0 errors.

## Where a reviewer will find real weakness

1. **The playkit test suite asserts invariants on fixtures, not on the campaign.** The campaign declaration is linted but not unit-tested; a schema change could pass 17 tests and still break the live declaration.
2. **The scenario declaration is hand-authored from the printed module.** Nothing verifies it against the module text mechanically. The three-clue rule catches thinness, not inaccuracy.
3. **`bridge/vendor/` is a patched third-party build.** Patches are re-applied by script; a rebuild can silently diverge. This has already happened once, which is why `bridge/vendor/patches/` holds them as files.
4. **The relay depends on a browser client being open.** That is deliberate, but it means a headless run cannot roll, and the failure mode is a refusal rather than a fallback.
5. **Doctrine is prose.** Only the invariants are compiled into checks. The rest is disciplined by review, not by code.

## How to review this in ten minutes

1. `docs/playkit-architecture.md` — the design and its justifications.
2. `playkit/contract.py` and `playkit/bridge.py` — the two mechanisms the claim rests on.
3. `playkit/runtime.py`, function `thin_conclusions` — the query that turns the design into a decision at the table.
4. `bot/skills/ttrpg-owner-directives.md` — the behavioural contract, 52 numbered rules.
5. `bridge/ttrpg-gm-bridge/scripts/module.js` — the relay, and whether its refusals are correct.

If you only read one file, read `playkit/contract.py`. It is 123 lines and it is where the project either earns its claim or does not.
