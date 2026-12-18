# Status

**Current as of 2026-12-18.** What is live, what is next, and where things are.
History is in `CHANGELOG.md`.

## Live

- **Foundry VTT runs on this Mac** and is where the game happens. World
  `deltagreen` on port 30000 under the launchd job `com.hermes.foundryvtt`,
  served by `bridge/foundry-host-shim.mjs`. The GM is bridged to it; `bash
  bridge/check.sh` is the gate (32 tools). The Bmax mini PC is a migration idea,
  not the live setup.
- **CozyVTT runs on this Mac too**, on port 8080, as the free-tabletop edition.
  `scripts/doctor-cozyvtt.sh` is its gate.
- **Campaigns.** `delta-green-convergence` is finished. `extremophilia2` is
  running. Campaign folders are untracked and private to this machine.
- **Adventure intake.** `adventurekit/` turns a bought PDF into an installable
  module, with a voice card for every named person. Drop a file in
  `adventures/inbox/` and the watcher (`scripts/install-adventure-watch.sh`)
  converts it. It replaced the old `pipeline/` modules, which remain only as
  signposts.
- **Doctrine.** `bot/skills/` holds the GM's rules: core identity, prep, voice
  directive, dialogue craft, narrator, prohibitions, campaign tools, the Foundry
  bridge, and the CozyVTT bridge. They are shared into every GM profile and read
  before narrating.
- **Offscreen engine.** `worldengine/` is the clock and event table: in-game
  time, scheduled and flag triggers, the convergence queue, the freeze audit, the
  wrap-up pass. Advanced by hand at each scene break.
- **Table rules in force.** Crunchy with coaching; the skill and the sheet value
  are named on every check; play stops at every roll; GM rolls are real and open;
  doubles are read digit by digit; fiction first, no meta.

## Verified environment

- Foundry VTT 14.365, world `deltagreen`, system `deltagreen` 2.0.1.
- Bridge: the vendored, patched `foundryvtt-mcp` (full journal reads, journal
  delete, Delta Green vitals mapped so actor reads report HP / WP / SAN).
- Docs site: MkDocs publishes `docs/` to GitHub Pages. Dated research and old
  architecture revisions are in `docs/archive/`, outside the published site.

## Next

1. Run the offscreen engine through a full Extremophilia session, then read the
   freeze audit.
2. Give map and token awareness to the GM workflow, reading scene state through
   the bridge even in theater of the mind.
3. Weigh on-screen Foundry orchestration (fog, tokens, lighting) as a later
   phase.

## Where things are

- Install and verify: `scripts/install.sh`, `scripts/doctor.sh`; guide in
  `docs/quickstart.md`.
- Real state: `bridge/read-world.cjs` (every collection), `playkit`
  `play-state.json`, `worldengine` `engine.json`. Who owns which copy is
  `docs/foundry-operations/state-authority.md`.
- Internal working notes: `notes/`.
- Conventions for agents working here: `AGENTS.md`.
- History: `CHANGELOG.md`.
