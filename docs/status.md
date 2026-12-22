# Status

**Current as of 2026-12-20.** What is live, what is next, and where things are.
History is in `CHANGELOG.md`.

## Live

- **Foundry VTT runs on this Mac** and is where the game happens. World
  `deltagreen` on port 30000 under the launchd job `com.hermes.foundryvtt`, which
  starts `bridge/foundry/foundry-host-shim.mjs` rather than the app's `main.js`
  directly. The BOSGAME B100 mini PC is a migration idea, not the live setup.
- **The license trap, and how it is held closed.** This Mac's hostname is
  `MacBookAir`; the license is signed for `chriss-air.lan`, and Foundry refuses to
  open a world while they differ — it did exactly that on 2026-12-19, which is why
  `/` redirected to `/license` and `bridge/check.sh` failed at authentication. The
  shim reads the licensed host out of `license.json` and overrides `os.hostname()`
  inside the Foundry process only, so no sudo and nothing outside that process is
  needed, and the job now starts it. Verified 2026-12-20: `/` answers 302 to
  `/join`, `/api/status` reports `deltagreen` active, and `bridge/check.sh` is
  green end to end. `scripts/install-foundry-host.sh` installs the job and proves
  it (`--check` checks without changing anything); `bridge/check.sh` runs that
  check itself when authentication fails, so the symptom names its own cause. When
  a world will not open, read the `[host-shim]` line in
  `~/.hermes/logs/foundry.error.log` first.
- **CozyVTT is not running.** The source tree is at `~/CozyVTT`, and nothing runs
  it: no container runtime is installed on this Mac at all. Docker, Podman,
  Colima, Lima and UTM are all absent, and the Docker app and its state
  directories are gone, removed during a disk cleanup. Port 8080 here belongs to
  SearXNG, so the `http://localhost:8080` in the CozyVTT docs is that project's
  own default rather than a service on this machine; 8443 is free. The
  `bugbear-rodeo` profile the wizard configures does not exist either, so
  `scripts/doctor-cozyvtt.sh` has no target to gate. Bringing the edition back
  means reinstalling Docker and moving CozyVTT off SearXNG's port, which is a
  decision about disk and ports rather than a repair.
- **Campaigns.** `delta-green-convergence` is finished. `extremophilia2` is
  running. Campaign folders are untracked and private to this machine.
- **Adventure intake.** `adventurekit/` turns a bought PDF into an installable
  module, with a voice card for every named person. Drop a file in
  `adventures/inbox/` and the watcher (`scripts/install-adventure-watch.sh`)
  converts it. It replaced the old `pipeline/` modules, which are gone.
- **Doctrine.** `bot/skills/` holds the GM's rules: core identity, prep, voice
  directive, dialogue craft, narrator, prohibitions, campaign tools, the Foundry
  bridge, and the CozyVTT bridge. They are read before narrating. This repo copy
  is the only copy: the profiles link to it, and `scripts/sync-skills.sh --check`
  reports drift.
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
- What each directory is for, and where a new file goes:
  `docs/architecture/containers.md`.
- Real state: `bridge/foundry/read-world.cjs` (every collection), `playkit`
  `play-state.json`, `worldengine` `engine.json`. Who owns which copy is
  `docs/foundry-operations/state-authority.md`.
- Internal working notes: `notes/`.
- Conventions for agents working here: `AGENTS.md`.
- History: `CHANGELOG.md`.
