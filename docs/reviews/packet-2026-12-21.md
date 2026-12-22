# REVIEW PACKET — TTRPG system

One file covering the doctrine, the design docs, the bridge and the kits. Sample the repo alongside it: `adventurekit/`, `playkit/`, `bot/skills/`, `campaigns/`. Generated 2026-12-21 17:52.


# REVIEW-BRIEF.md

```
# Review brief — the TTRPG gaming system

This is a tabletop roleplaying system built to be run by an AI game master against a live Foundry VTT server: a bridge from the agent to Foundry, an adventure-authoring kit, a play kit, campaign data, and a set of agent skills that carry the actual game-mastering doctrine.

Read locally at `/Users/chriscoon/ttrpg_gm`, or over the web at `https://github.com/luckrucksack/ttrpg-gm`.

## Reading order

1. `START-HERE.md`, `STATUS.md`, `README.md`, `AGENTS.md` — the owner's standing rules bind any agent working here, and are worth reading as a design document in their own right.
2. `docs/` — the design and operations documentation.
3. `bridge/` — the Foundry MCP bridge. `bridge/check.sh` is the proof it works: Foundry answers, the secret exists, credentials authenticate, the tool server registers its tools.
4. `adventurekit/` and `playkit/` — how an adventure is authored and how a session is run.
5. `bot/skills/` and the profile skills — the game-mastering doctrine: narration, NPC dossiers, pacing, prohibitions, voice.
6. `campaigns/` — real campaign state. Sample it for shape, not for content.

## What to answer

- Impressions, observations, opinions, suggestions, prescriptions, and an overall feeling.
- Is it elegant, efficient, modern, functional?
- Are there obvious tells that it was vibe coded?
- Is it actually cutting edge for a tabletop system run by an AI, or a well-dressed chatbot with dice?
- Would a friend with thirty years of coding experience think it is cool?

Do not flatter. Quote files and lines when you make a claim. Judge the system as a system: how the doctrine, the tools and the campaign state fit together, and where the joints are weak.

```


# START-HERE.md

```
# START HERE

The boot file. Any fresh session, any model, any context: read this first, then the doctrine set it points at. Nothing here needs to be rediscovered.

## The standing intent

A GM that runs the module the owner bought, not a story that resembles it, written at the level of a novelist who happens to be running a game. Faithful first, real at the table, written richly, mechanically honest, alive offscreen, recorded, and calibrated rather than compressed. The full statement, with its nuance, is the first section of `bot/skills/ttrpg-ai-gm.md`.

## What this is

A self-hosted AI Game Master for Delta Green, running published scenarios through Foundry VTT as the table. System-agnostic engine, campaign-specific data.

## Read order

1. **This file.**
2. `bot/skills/ttrpg-ai-gm.md` — identity and the doctrine index.
3. `bot/skills/ttrpg-voice-directive.md` — the single directive for narration and dialogue. It wins any sentence-level conflict.
4. `bot/skills/ttrpg-dialogue-craft.md` — the craft toolkit for voicing people: author methods, voice cards, the 8/10 test. The cards themselves are written for you when an adventure is ingested, and `ttrpg-prep.md` says to read them before the first line.
5. `bot/skills/ttrpg-campaign-tools.md` — table mechanics, prep layers, world texture, the playkit contract.
6. `bot/skills/ttrpg-foundry-bridge.md` — how to use Foundry as the table rather than as a library.
7. `campaigns/<campaign>/` — `outline.md`, `timeline.md`, `gm-notes.md`, `offscreen-ledger.md`, `npc-voices.md`, `npc-dossiers.md`, `scenario.yaml`.
8. The printed module page for the scene you are about to run. Always. In full.

## Mechanical session bookends

Start of session, from the repo root:

```
python3 -m playkit brief campaigns/<campaign>/scenario.yaml
python3 -m worldengine status <campaign>
node bridge/foundry/read-world.cjs actor <id|name>    # the player's real sheet
node bridge/foundry/read-world.cjs scene <id|name>    # tokens, positions, hidden state
node bridge/foundry/read-world.cjs messages --limit 10 # the dice log
```

Scene break, after the ledger entry:

```
python3 -m worldengine tick <campaign>       # fires what is due, advances the clock
python3 -m playkit visit campaigns/<campaign>/scenario.yaml <node> --at HH:MM
```

`playkit` keeps its state in `campaigns/<campaign>/play-state.json`; the engine
keeps `engine.json` beside it. Both are real state, not notes: read them before
narrating time, and write them before closing the session.

## The operating loop, per scene

1. Read the printed page for this scene from Foundry.
2. Activate the matching scene; place tokens for everyone present.
3. Note the clock.
4. Play it. Opposed rolls use the NPC's own sheet value. GM rolls go through the dice roller so they land in the log. Handouts get pushed, not described.
5. Tokens move when position matters; in combat, every turn.
6. Write every HP, WP, SAN and condition change to the sheet in the scene it happens.
7. Advance the offscreen ledger.

## The rules that were learned the hard way

**Fidelity first.** The written material is followed as written whenever it can be. Printed names, printed sequence, printed facts, printed possibilities. That is not negotiable for convenience.

**Invention is a bridge, not a parallel story.** Player choice breaks the text, which is expected. Invent the smallest thing that satisfies the moment and brings play back inside the bounds, and name what it attaches to. A deputy attaches to the sheriff's office. A detour attaches to the node it interrupted. Untethered invention is drift.

**No exposition outside the fiction.** A successful check does not license a narrator aside. What it reveals arrives as something said, something done, an object, a discrepancy, or a piece of setting that only makes sense if the hidden fact is true.

**No speeches about themselves.** Characters do not explain their moral position, announce decisions already made, or forecast who they will become. They leak logistics.

**No cheap patterns.** The first phrasing that comes is the one that came to everyone else. Sensory detail only when the scene is doing something with it, never the genre default.

**The where-in-time line.** Every message opens with one line placing the player in time, in the idiom the game system uses: clock and date for a modern-day setting, day-count and part of the day for a fantasy one. Same form every time, then a blank line, then the scene.

**Foundry is the table.** Scenes activated, tokens placed and moved, sheets written, handouts pushed, dice logged. Reading a page and narrating is not running the module.

**The bridge cache lies.** Verify world state against the world's own LevelDB with Foundry's bundled `classic-level` before reporting anything as fact.

## What went wrong last time, so it does not repeat

A campaign was started from the module's set dressing rather than its text, filled with invented people and MacGuffins, and had to be thrown away and reset. Then the correction over-swung twice: first a total ban on invention, then free invention around the spine. The doctrine now states the middle and it is written down.

The other failure was treating the VTT as a reference library: journals read, nothing placed, no dice, no handouts, no maps. The campaign was narrated rather than played.

## Where the machinery lives

- `~/ttrpg_gm/bot/skills/` — doctrine, shared into every profile via `skills.external_dirs`.
- `~/ttrpg_gm/campaigns/<campaign>/` — campaign data, gitignored by design.
- `~/ttrpg_gm/playkit/` — the system-agnostic engine: canon declaration, fidelity contract, tethered improvisation, VTT-agnostic seam.
- `~/ttrpg_gm/docs/playkit-architecture.md` — why it is shaped that way.
- `~/ttrpg_gm/adventurekit/` — a published adventure in, an installable module out, with a voice card for every named person in the book. `docs/adventure-pipeline.md` explains the stages and how to add a virtual table.
- `~/ttrpg_gm/adventures/inbox/` — drop an adventure file there and it gets converted. `scripts/install-adventure-watch.sh` installs the watcher.
- Foundry world `deltagreen` on `:30000` — scenes, actors, handouts, module text.

## The cast, before the first scene of any campaign

Every named person in the adventure has a voice card, written when the adventure
was ingested, off the book's own printed text. Read them all at prep time and
write the cast section from them.

```
python3 scripts/voice-cards.py list        # the cast, one line each
python3 scripts/voice-cards.py stage NAME  # the full card, logged
```

They are mirrored onto the Foundry actor and the GM-only journal
"Voice Cards - Big Five (GM)". The scoring doctrine is
`bot/skills/references/big-five-voice-cards.md`.

## Before the first scene of any campaign

`python3 -m playkit lint campaigns/<campaign>/scenario.yaml` and fix every error. A scenario whose truths have fewer than three live routes is not ready to run.

```


# STATUS.md

```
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

```


# README.md

```
# AI Game Master for Published Adventures

Play the adventures you already own with an AI game master. It reads the module,
runs it as written, narrates, voices the characters, rolls real dice, and
remembers what happened. It runs on your own computer.

A session costs a few cents. The software is free (MIT). You bring the adventure.

---

## What it does

Hand it a published adventure you bought, Delta Green, Call of Cthulhu, D&D or
similar, and it runs the table for you:

- Reads the module and follows it as written.
- Narrates in prose instead of reading boxed text aloud.
- Voices every named character, each with their own memory of you.
- Rolls real dice on your character sheet and tracks hit points, sanity and will
  honestly, in the open.
- Keeps the world moving between sessions, so the people you ignored are still
  doing things when you come back.

It is built for one player and one game master. It works with a group too.

---

## What you need

- A computer. Mac, Linux, or Windows with WSL2.
- An adventure you own. Buying it is what makes its text readable to the AI.
- One of the two tables below.
- A free OpenRouter account for the model. The free tier is enough to try it,
  and a few dollars a month covers regular play.

Optional: a second machine (an old laptop or a mini PC) to leave running as the
table, so your main computer stays yours.

---

## Pick a table

**Foundry VTT.** A one-time $50 license. The best maps, lighting and character
sheets, and the biggest library of community modules. Choose this if you already
own it.

**CozyVTT.** Free and open source. Basic maps, tokens, sheets and dice, and it
does everything this system needs. Choose this if you do not want to spend
anything to get started.

The game master works the same either way. Use whichever you have.

---

## Start here

The **[setup guide](docs/quickstart.md)** goes from nothing to playing, one step
at a time, for both tables.

If you would rather have each step checked as you go, open
`docs/setup-wizard.html` in a browser.

---

## How it works

Your computer runs two things. Hermes is the AI runtime, and a small bridge that
lets it read and change your table. The game master reads the adventure from the
table's own journals, so it sees the text you paid for. Dice are rolled for real
and printed in the log, and every action is recorded, so you can look back at any
session and see exactly what happened.

There is no service to sign up for and no server we control. Your campaigns stay
on your machine and never enter this repository.

---

## Proven on

- **Delta Green: Extremophilia** (running)
- **Delta Green: Convergence** (finished)

The engine is not tied to one game system. Delta Green is simply the one it has
been tested on most.

---

## What is in this repository

- `bot/skills/` — the game master's rules: how it writes, what it refuses to
  write, and how it runs a table.
- `bridge/` — the connectors that let it talk to Foundry VTT and CozyVTT.
- `worldengine/` — the offscreen clock that moves the world between sessions.
- `adventurekit/` — turns a PDF adventure into an installable module.
- `playkit/` — the system-agnostic runtime for published adventures.
- `scripts/` — installers, health checks and helpers.
- `templates/` — starting points for a new campaign.
- `docs/` — this documentation.
- `campaigns/` — your own campaign data. Kept out of git, private to you.

---

## License

MIT. Use it however you like.

The adventures themselves are not included. Buy them from their publishers. This
project runs them; it does not redistribute them.

```


# AGENTS.md

```
# AGENTS.md — rules for any agent working in this repo

Owner-stated standing rules (2026-09-09). These bind every agent and every
session that touches this project.

## Standing rules

1. **Never create sample adventures, demo campaigns, test worlds, or filler
   content.** The owner supplies every adventure, explicitly. If content seems
   to be needed, ask — do not invent it.
2. **No mini rulebooks.** Do not write new prose restating game rules, Foundry
   mechanics, or "style guides." Use the system's own content plus the skills
   that already exist in `bot/skills/`.
3. **No unrequested scaffolding.** No speculative scripts, frameworks,
   directories, or abstractions. Improve what exists; add only what the task
   requires.
4. **Fix duct tape proactively.** Broken, stubbed, misleading, or placeholder
   code, docs, and config found in this repo get fixed in the same pass, and
   the fix gets reported.
5. **No shortcut code.** Modern, efficient, effective. Verify against the real
   runtime (the installed package, the live service) rather than trusting
   READMEs or config comments.
6. **Keep status current automatically.** When a decision changes a document —
   a pin lifted, a step finished, a plan superseded — make the edit in the
   same pass and report it. Never flag a doc as needing an update and wait
   for permission.
7. **Commit and push without asking.** `origin` is the owner's public repo
   (`luckrucksack/ttrpg-gm`); work here is pre-authorized to publish. When a
   coherent unit of work lands — a session wrap-up, a doc or skill update, a
   fix — stage, commit with a descriptive message, and push to `main`. Never
   ask for approval. A task is done when `git status --short` is empty and
   `git log origin/main..HEAD` is empty. Hard limits: no force-push, no
   history rewrite, no new remotes, no secrets (`.env` stays ignored), and
   nothing goes to a public upstream repo without explicit approval.

## Verify the Foundry bridge before trusting it

```
bash bridge/check.sh
```

Proves, in order: Foundry answers → the secret exists → credentials authenticate
→ the MCP server registers its tools. Run it after any Foundry, credential, or
config change.

## Boundaries

- Do not create, launch, or delete Foundry worlds.
- Do not modify `~/Library/Application Support/FoundryVTT/Config/` without
  explicit approval (this includes the server admin key).
- Never print secrets. `MCP_FOUNDRY_PASSWORD` lives in the profile `.env`,
  never in `config.yaml` or this repo.

```


# CHANGELOG.md

```
# CHANGELOG

Chronological project history, newest first. Formerly STATUS.md. For the
current state, see STATUS.md.

**2026-12-20 (Foundry host) — the licence trap closed, and the job that holds it shut.**
Foundry had been unable to open a world since 2026-12-19. This Mac is named
`MacBookAir` and the licence is signed for `chriss-air.lan`, so verification
failed at start, `/` redirected to `/license`, and `bridge/check.sh` failed at
authentication with "getJoinData returned no users" — a symptom that names
nothing. The fix was already in the repo: `bridge/foundry/foundry-host-shim.mjs`
reads the licensed host out of `license.json` and overrides `os.hostname()`
inside its own process, changing nothing else on the machine. But
`com.hermes.foundryvtt` had been pointed at the app's `main.js`, so nothing ran
it.

The job now starts the shim, and the wiring is built so it cannot quietly come
undone. `deploy/com.hermes.foundryvtt.plist` is the tracked copy;
`scripts/install-foundry-host.sh` installs it, refuses a copy whose program is
not the shim, waits for the server rather than for launchd's "running", and then
proves the licence is accepted, with `--check` asking the same question without
changing anything. `bridge/check.sh` runs that check automatically when
authentication fails, so the next occurrence reports its own cause instead of
"no users". `tests/test_foundry_launcher.py` pins the launcher and the
`RunAtLoad`/`KeepAlive` keys that carry it across a reboot.

Verified live: `/` answers 302 to `/join`, `/api/status` reports `deltagreen`
active, a kickstart brings the world back in 6 seconds, and `bridge/check.sh` is
green with 32 tools registered.

**2026-12-20 (layout, bridge) — one home per kind of thing.**
The repo was tangled in three ways. Two trees were dead: `pipeline/` was five
shims that printed the command that replaced them, and `bot/skills/packages/`
was a stale second copy of three skills that the live profiles link straight
into the repo, so it could only drift. Both are gone, and the docs that pointed
at them were corrected in the same pass.

`bridge/` mixed five jobs in one directory, so the nine files that speak to
Foundry now live in `bridge/foundry/` beside the CozyVTT subproject, the
vendored build, the dice systems and the in-Foundry module. Three paths were
relative to the old location and moved with them; two of them were silent
(`events.py` and `vtt.py` had started resolving the repo root one level short,
so the events daemon would have written `campaigns/active/events.jsonl` under
`bridge/`). `tests/test_bridge_paths.py` now pins the root each tool derives, so
the next move of this kind fails loudly instead of quietly.

The repo copy of every GM skill is now the only copy: `bot/skills/foundry-vtt-gm-operations/scripts/`
was deleted, the skill names `bridge/foundry/foundry-call.py` and
`bridge/foundry/read-journals.py` instead, and `scripts/sync-skills.sh` no
longer carries the legacy `packages/` layout.

`docs/architecture/containers.md` is the map this was for: each top-level
directory's kind (source, live state, generated, archive, docs), its one
entrance, which containers deserve a tool surface and which do not, and where a
new file goes.

Foundry itself is broken and was not touched: the Mac's hostname no longer
matches the licensed host, so no world can open and the bridge gate fails at
authentication. `bridge/foundry/foundry-host-shim.mjs` is the existing fix and
is not wired into launchd; that is the owner's call.

**2026-12-07 (playkit, doctrine) — the adventure runtime, and the owner's rules written down.**
`playkit/` added: a scenario is declared as data (nodes, clues, conclusions, clock,
cast), fidelity is checked rather than hoped for, and improvisation is admitted
only when it names a printed anchor. Five invariants, a drift report combining
provenance counts with coverage and bypassed nodes, and a `Backend` protocol so
the VTT is one implementation and not the architecture. 17 tests; 870 lines with
tests. `bot/skills/ttrpg-owner-directives.md` added, 52 numbered instructions
generalised to any adventure and any system, with a rule against compressing a
correction into a slogan. The where-in-time line was generalised: its form now
follows the game system instead of a fixed 24-hour date stamp. Reviewer packet
at `docs/review-brief.md`.

**2026-12-06 (dice, live) — the game system rolls it, in a real client.**
A check now runs through the system's own entry point. The module polls the
receiver for roll requests (`x-foundry-client: 1` marks the heartbeat, so a health
probe cannot make a roll look deliverable), imports the system's roll module named
in the profile (`/systems/deltagreen/module/roll/roll.js`), builds the roll with
`createDGRollFromDataset`, sets `roll.modifier` from the request, sets
`options.messageMode` (`public` / `gm`), and lets `processDGRoll` evaluate and post.
The module returns `{total, target, baseTarget, modifier, formula, messageMode,
chatMessageId}`; `target` is the system's own `effectiveTarget`, so the situational
modifier is visible in the arithmetic.

Proven against a real browser client on Ghent, 2026-12-06: `Alertness` target 30,
then target 10 with `modifier: -20`; totals 46, 72 and 90 across three calls; the
three ChatMessage documents read back from Foundry say `Alertness : 30%`, `Alertness
: 10%` and `Alertness : 10%` with matching totals, and the secret one carries a
whisper array. With the client unloaded, the same call fails loudly (`503 no
Foundry client is connected`), posts nothing, and does not substitute a bare die.

Two defects found by that test and fixed here: the key handed to the system was the
resolved leaf (`proficiency`) instead of the skill name, so the target came back
null and the card read `null: null%`; and the bridge reported `roll.target` instead
of `effectiveTarget`, which hid the modifier's effect on the target.

Enabling is no longer a click. `ensure_module_enabled` (35th tool) merges
`ttrpg-gm-bridge: true` into `core.moduleConfiguration` — reading, merging, writing,
re-reading, and reporting any other entry that moved — then writes the module's
receiver URL and token and verifies each by reading it back. Idempotent; a second
run writes nothing. `bridge/check.sh` reports the module and repairs it. Also fixed:
the module's `authorization` header had been written as a mangled template literal
since it was created, so the feed had never authenticated; and the receiver sent no
CORS headers, so every browser-side fetch from `localhost:30000` to
`127.0.0.1:8765` failed as an opaque network error — both were silent failures that
made a working module look dead.

**2026-12-06 (dice) — composed from the sheet, open to the table, proven real.**
The whisper default was wrong and is gone: `roll_dice` posts to public chat, and
`secret=true` is a per-roll opt-in the GM asks for when seeing the number would
settle a question. The doctrine lives in `bot/skills/ttrpg-foundry-bridge.md`,
not in code: a trap is rolled openly and the consequence narrated only if it
sprung; an NPC's lie is secret because the number answers the scene's question;
anything else is open, and a secret roll states its reason.

Rolls are now composed instead of hand-built. `roll_dice(actor="Ghent",
check="Alertness", modifier=-20)` reads the value off that actor's own sheet
(`bridge/systems/roll.mjs`), applies the modifier, and prints the arithmetic on
the tool card and in the chat card, so a dropped adjustment is visible instead
of quietly changing the odds. The die and the roll direction come from the
system profile (`roll: {die, mode}`), which is data; nothing in the code names a
game system. A check that cannot be found is refused with the fields that come
close, and a named field that holds no number is named rather than read as zero.

The RNG was measured, not asserted: 10,000 d100 through the real MCP server —
chi-square 102.08 against df 99 (critical value 148.23 at p=0.001), mean 50.54,
every face present, worst face 24% above expectation, longest repeating run 3,
lag-1 correlation -0.0135, and a fresh server process sharing 0 of its first 20
results with the first. `tests/rng_proof.mjs` re-runs it.

The measurement also exposed the real problem: **Foundry does not roll these
dice.** `POST /api/dice/roll` returns 404 on 14.365, so the REST branch in the
vendored client is dead and every roll is evaluated by the bridge's own
`Math.random()`. The numbers are uniform and honest, but they are not Foundry's
Roll engine and the chat card is not a Foundry roll. Every result now names the
engine that produced it, on the tool card and in chat. Rolling through Foundry
itself needs the module to execute the roll in a browser client; that is the
next piece of work, and it needs the module enabled in the world first.

**2026-12-06 (bridge) — actor reads resolve by meaning, not by system name.**
`get_actor_details` no longer names D&D fields anywhere. One resolver
(`bridge/systems/resolver.mjs`) scores a sheet's own fields for each role —
health, willpower, sanity, armor, level — on name evidence, value shape and
quorum presence across the world's actors, and accepts a role only above a
confidence floor and by a margin over the runner-up. What it cannot resolve it
reports as unresolved *with the field inventory*, so the caller decides instead
of receiving a guess: Delta Green armor stays unresolved because nothing on the
sheet is named armor, and no heuristic was added to invent one. Profiles are
data, cached per system id in `bridge/systems/<id>.json` with provenance; a model
is consulted at most once per unknown system and its proposal is validated
against the inventory before it can reach a caller. System identity comes from
`world.json`, never the folder name, and the world is never defaulted. The
vendored patch is reproducible: `setup.sh` + `bridge/vendor/patches/` rebuild
`client.js`, `actors.js`, `dice.js` and the resolver byte-identically from
pristine 1.5.2 (verified by diffing a clean build against the live one).

**2026-12-06 (bridge) — optional player-action feed: the module reports, the GM
re-reads.** A Foundry module loads on *every* client and forwards only events
whose acting user is a player (role PLAYER or TRUSTED) — chat, rolls, combat
turns, token moves — each tagged with the acting user's id. GM and assistant-GM
actions are dropped, which also stops the bridge's own account (`mcp-api`, role
3) from echoing the GM's writes back as player events, so player actions arrive
with no GM tab open. Ids are stable across clients (`chat:<messageId>`,
`turn:<combat>:<round>:<turn>`, `move:<token>:<x>:<y>:<bucket>`) so several
connected clients collapse to one log line. Events go to
`bridge/events.py` on 127.0.0.1:8765 behind a bearer token, append to
`campaigns/active/events.jsonl`, rotate at 5 MB and dedupe by id; the module
queues through receiver downtime and page reloads with backoff. The receiver runs
as launchd agent `com.hermes.ttrpg-events` (starts at login, restarts on crash,
independent of Foundry — it is an HTTP sink and receives nothing when Foundry is
closed). A GM roll through the bridge is now posted into Foundry chat whispered
to the GM's user ids rather than publicly. The WebSocket relay that mirrors
Foundry actor updates into `engine.json` is rejected in the module README with
its seven reasons, so it is not re-proposed.

**2026-12-06 (worldengine) — exercised end to end against a real record; one
record bug fixed.** Every command was driven as the GM drives it: `init`,
`clock set`, `tick --by`/`--to`, `actor add/set/list`, `event add/list/cancel`,
`flag set/list`, `converge add/list/pay`, `wrapup --strict`, `migrate` (fresh,
without `--force`, and twice with it). Everything held except one: a
`WAITING-ON` reason survived into `ACTIVE`, so an actor read `ACTIVE (the
samples)`. Fixed in both paths — a state change that names no new detail now
clears the old one, on `actor set` and on a fired event — and `SCOPED_STATES`
moved to `store.py` so the engine and the CLI cannot disagree.
`tests/test_worldengine_cli.py` adds 22 command-level tests (63 total across the
suite), including one that fails if the engine ever grows a reference to Foundry,
`actor.system` or a live stat: `engine.json` is the campaign record, never a
mirror.

**2026-12-05 (bridge) — Delta Green actor reads report real numbers, and the
patch survives a rebuild.**
`get_actor_details` read `HP: Unknown` for every actor because upstream maps
only D&D's `system.attributes.hp`; Delta Green keeps vitals at `system.health`,
`wp` and `sanity`. Three swaps in `bridge/vendor/setup.sh` (steps 9–10) apply
the mapping to `dist/foundry/client.js` and to the actor card in
`tools/handlers/actors.js`, so the delta is no longer lost on a rebuild.
Proven by npm-packing 1.5.2 fresh and running the heredoc: the regenerated
`client.js` and `actors.js` are byte-identical to the live build. Reads agree
with `bridge/read-world.cjs` — Ghent 15/15 HP, 14/14 WP, SAN 50, and all 11
actors report HP instead of Unknown. The first sanity swap was a no-op:
`system.sanity` is a record (`{value, max, ...}`), not a number, so it now
reads `.value`. The write path is proven reversibly: `health.value` 3 → 2 → 3
on an NPC, each step read back through both the MCP tool and the LevelDB
reader, world left as found. New page
`docs/foundry-operations/state-authority.md` names the owner of each store and
says why a mirror desyncs; the bridge docs and the two skill files that still
told the bot `get_actor_details` reports Unknown are corrected.

**2026-12-05 (documents) — MarkItDown wired, judgment instead of a trigger.**
MarkItDown 0.1.10 runs as a persistent uv tool with the PDF reader, plus a
`pdf2md` wrapper. The PDF pipeline now calls the CLI instead of importing the
package, so a Hermes update cannot wipe it. The global `markitdown-automation`
skill was rewritten: it used to say "always convert every file," which is
pattern matching; it now says to convert when the task needs the document's
content or structure, and to read the better copy when the text already exists
(repo, web page, Foundry module). Installed in every profile.

**2026-12-05 (readers) — Ground truth for every collection the table uses.**
Replaced the actor-only reader with `bridge/read-world.cjs`, which reads the
world's LevelDB directly: actors (HP, WP, SAN, breaking point, skills, embedded
items), journals with every page in full, scenes with token positions and hidden
flags, the chat and dice log, combats with initiative order, and world items.
`read-actor.cjs` stays as an alias. Verified against the live world: Musky
10/14 HP and 10/15 WP, Oakley's dossier 11 pages, six scenes listed, dice-log
messages readable, four world items. `doctor.sh` now proves the reader works.
Docs and the bridge doctrine point at the readers instead of the generic tools.

**2026-12-05 (audit) — Removed the shortcuts that made real state look real.**
Audited the running system against its claims. Fixed: the Extremophilia dossier
index listed three journal ids that do not exist (Ghent, McCaslan, Jimenez); the
index now says no dossiers are written and lists who needs one. Actor sheets were
read through `get_actor_details`, which reports Unknown for Delta Green; added
`bridge/read-actor.cjs`, which reads the world's actors LevelDB and returns HP,
WP, SAN, breaking point, every skill, and the embedded items (verified: Musky
10/14 HP, 10/15 WP, SAN 75). `playkit` defaulted its state to `state.json` in the
working directory, so sessions never persisted it; state now lives beside the
scenario as `play-state.json`, and `brief` writes it on first use. The offscreen
engine had no state for the active campaign; it is now initialized with the real
clock (2017-03-07T15:00, the module's year), all twelve scenario actors, and
`engine.json` in the campaign folder. `new-campaign.sh` now initializes both.
`doctor.sh` checks for `play-state.json` and `engine.json`. Also: `setup.sh` is
now a wrapper for `install.sh` (it still described the old npx path), the PDF
pipeline is labeled experimental and exits nonzero on a missing input, and the
plug-and-play note carries its current status. Skills re-synced to both profiles.

**2026-12-05 (later) — Repo and bots synced both ways.**
The repo is canonical for generic doctrine; the installed copies now match it
exactly. Captured what the live profiles had added: the Foundry operations skill
gained `install-and-profiles.md` and `upgrades-and-license.md`, plus the
installer, uncapped-journal, and licence-migration guidance. Campaign material
was pulled out of the shipped NPC-dossier skill: dossier ids and world names now
live in `campaigns/<campaign>/npc-dossiers.md` (private), and the generic skill
says to look them up there. Added `scripts/sync-skills.sh` (repo to profile, with
`--check`, backups of any divergent installed copy under the gitignored
`campaigns/.skill-sync/`), a skill-drift check in `doctor.sh`, and an
`npc-dossiers.md` entry in the campaign scaffold. Both `ttrpg` and
`extremophilia` verified: 11 skills each, zero drift, doctor PASSED.

**2026-12-05 — Plug-and-play installer.**
Added `scripts/install.sh`, `scripts/doctor.sh`, `scripts/new-campaign.sh`,
`templates/campaign/`, `docs/quickstart.md`, and `docs/adventure-support.md`.
The installer creates the profile, registers eleven skills, sets the model,
configures the Foundry bridge, and runs the health check. It creates no campaign;
`new-campaign.sh NAME` scaffolds one when an adventure exists. Journal pages are
returned in full: the vendored bridge patch now defaults to no cap, with
`FOUNDRY_JOURNAL_TEXT_LIMIT` left as an optional operator cap. The three runtime
skills were vendored into `bot/skills/packages/` so the installer can register
them. Verified end to end on a throwaway profile: eleven skills, model set, MCP
configured, bridge live with 34 tools, doctor PASSED; a 6,388-character journal
page came back whole; test profile and campaign deleted afterwards.

**2026-12-03 — Doctrine transfer: the repo becomes the single home.**
The non-adventure doctrine that had accumulated in the Extremophilia profile
was moved into the tracked doctrine set. `ttrpg-dialogue-craft.md` is new: the
author toolkit, show-don't-tell conversions, voice cards, the 8/10 test, and
the speech failures to interrupt, kept as a distinct skill rather than folded
into the general voice directive. `ttrpg-voice-directive.md` gained the
sentence-level additions (scene-ending lines, the "should not exist" ban, the
"do not perform good writing" correction, detail over beauty) and now points
to the dialogue skill for the craft toolkit. `ttrpg-narrator.md` gained
quotation marks, "you", the sensory-pertinence rule, the elapsed-time rule,
and the structure-versus-sentence split. `ttrpg-campaign-tools.md` gained the
system-agnostic mechanics preamble, table craft (combat, creatures, stalls,
pressure), checks-and-information channels, and the running-people checklist.
`ttrpg-prohibitions.md` gained item 17. `ttrpg-foundry-bridge.md` gained the
eight GM operations rules, the six-step workflow, and the pitfalls that cost
time. Deep Foundry reference lives in `docs/foundry-operations/`; the CLI
helpers moved to `bridge/`; the owner's dialogue prompt corpus is preserved at
`docs/owner-directives-voice.md`. All eight skills parse as YAML and load by
name. The Extremophilia profile keeps its campaign material and its dossier
journal IDs; the three generic skill copies were retired to
`backups/extremophilia-retired-skills-2026-12-03/`.

**2026-11-17 — Offscreen world engine, v1: the pinned build, started.**
The 2026-10-25 trigger had gone nine days past due with nothing built, so the
prototype was built. `worldengine/` (stdlib Python, `python3 -m worldengine`)
implements the deterministic half of the architecture: in-game clock at any
granularity, per-actor event table with scheduled and semantic triggers,
evidence flags, convergence queue, freeze audit, wrap-up pass, and a one-way
importer for the hand-written ledger. 24 unit tests pass. Doctrine updated:
session start runs `status` (advance-on-read), the scene break runs `tick
--append-ledger`; the weekly wall-clock agenda tick is deleted — the world
moves on fiction time only. Convergence's ledger migrated (51 entries, 8
sections, 22 actors, all `UNREVIEWED` pending triage); the markdown ledger
itself is untouched. Prior art survey:
`docs/offscreen-world-engine-research-2026-11-17.md`. The two-week trigger in
FUTURE.md is discharged and removed. Not yet exercised in live play —
Extremophilia has not started.

**2026-11-04 — Campaign timeline capability (cheap path).**
`campaigns/extremophilia/timeline.md` created as the running chronological
index (seeded: session 0 bring-up, Extremophilia install, open threads).
New "Campaign Timeline Index" section in `bot/skills/ttrpg-campaign-tools.md`
— append per session, timeline-query procedure (index → session logs →
Foundry journals via bridge), no backfill for finished campaigns; Session
Conclusion now appends the timeline block (step 3). Graphiti stays parked
per the temporal-facts evaluation; revisit only if the cheap path fails.

**2026-11-03 — Extremophilia bot profile.**
Cloned the `ttrpg` profile into `extremophilia` (config, .env, SOUL, skills,
plugins; messaging channels excluded). Verified: loads the six doctrine files
from `~/ttrpg_gm/bot/skills`, sees 36 Foundry MCP tools, runs on
`deepseek/deepseek-v4-flash`. Memory carried over and trimmed to the new
campaign. Campaign folder `campaigns/extremophilia/` created with empty GM notes
and ledger. Hermex could not load the new bot: the cloned profile had no
`ui_meta.hermes-bots` roster block and no canonical "Bot Chat" session. Added
the roster title and minted the Bot Chat; the bot now answers. Module purchase noted; redeem and install pending. Musky-continuity
and Foundry-world decisions left open.

**2026-11-03 — Foundry system upgrade to 2.0.1.**
Installed Delta Green system 2.0.1 (was 1.7.0) and restarted the launchd
service. The world `deltagreen` migrated cleanly to system 2.0.1: actors,
items, scenes, journals, active effects all migrated; Musky verified at health
14/14, WP 13/15, SAN 75, 19 embedded items, 37 skills. Bridge check passes with
34 tools. Backups: `~/ttrpg_gm/backups/foundry-deltagreen-pre-system-2.0.1-2026-10-25.tgz`
and the old system tree at `~/ttrpg_gm/backups/deltagreen-system-1.7.0/`.
Foundry core is 14.365; the current release is 14.369, a minor gap left to the
app's own updater. The restart surfaced a stale license signature caused by a
machine hostname change; the EULA page was re-signed at the same version
already on file, and license verification succeeds.

**2026-10-25 — Convergence complete; the AI GM gets a Pre-Game Protocol.**
Campaign `delta-green-convergence` played to the end (barn, depot, board,
courthouse check, denouement). Doctrine added: `bot/skills/ttrpg-prep.md`
(read the adventure, write the prep, start the clock and the offscreen world
before the first scene); wind-down rule; name-the-skill-and-value rule;
prohibition 16 (no self-referential confidence admissions); doubles verified
digit by digit. Research: `docs/gemini-research-prompt-2026-10-25.md` and
`docs/architecture/offscreen-world-engine.md`; tracking issue #1. Repo survey
and reorder: `docs/REPO-MAP.md`.

**2026-10-14 — Architecture v4 note.**

**Update 2026-10-14 — the AI GM gets a persistent core.** `bot/skills/ttrpg-ai-gm.md` created: one continuing GM identity across campaigns and systems — a doctrine index (narrator, prohibitions, campaign-tools, foundry-bridge), the standing update ritual (GMing feedback folds into the owning doctrine file + a dated ledger line, same pass), and the ledger itself (pre-core history backfilled). Load path wired: `foundry-vtt-gm-operations` rules 7–8, `references/session-orientation.md`, and profile memory. Docs refreshed (`bot/README.md`, `README.md`, `docs/index.md`, architecture v4 doctrine paragraph, live-session handoff).

**Update 2026-10-14 (later) — adventure stewardship folded in; the Convergence outline is on hand.** `bot/skills/ttrpg-narrator.md` gained "Adventure Stewardship & Executive Direction" (level-two GMing: keep the adventure's outline on hand; when play drifts outside the adventure's scope — or skips something needed to stay inside it — executive decisions nudge play back within the published adventure's parameters: natural, patching blank spots, without blowing the game permanently outside them; proactive rather than reactive; missed information can arrive through an NPC, seamlessly stitched into the narrative), logged in the core ledger. The directive is realized for the running campaign: `Adventure Outline — Convergence (GM)` — a GM-only world journal (5 pages: the shape, clocks and necessary beats, drift-and-steering levers, cast/assets; distilled from the installed module text), read like a dossier (`bot/skills/ttrpg-campaign-tools.md` → *Adventure Outline — Foundry*). World journals: 7 → 8.

**Update 2026-10-14 (later still) — the anti-drift set lands in the prohibitions; the doctrine set is swept clean.** Owner ruling, same sitting: no em dashes (anywhere in the writing); no staccato sentences (write in a natural, varied cadence); the artificial "not X, it's Y" contrast is banned, with carve-outs recorded (ordinary negation, direct and meaningful contrasts, and plain short sentences all stay legal); plus the standing direction to stay away from the "sophisticated" writing vector space. Recorded as items 12-15 in `bot/skills/ttrpg-prohibitions.md` (owner-added 2026-10-14) and logged in the core ledger. Same pass: em dashes swept out of all five doctrine files in `bot/skills/`; the Convergence outline journal rebuilt clean (twice the same day) and renamed `Adventure Outline: Convergence (GM)`, current id `Fkyfm07H3PyCkBKg`. Owner addenda, same sitting: the outline steers, it is not run as the adventure (folded into the narrator doctrine and the journal's first page), and skill checks get called when the fiction warrants (folded into the table doctrine). A follow-up owner note, same sitting: make it crunch where you can (lean on the running system's mechanics wherever the fiction gives them purchase; recorded in the table doctrine and the core ledger). One more, same sitting: teach the advanced mechanics as play goes, folded into the table doctrine and the ledger.

**Update 2026-10-04 — NPC bots: maker built, first bot live.** `bot/npc-maker/` now exists (dossier standard, SOUL scaffold, `make-npc.sh`, activation/voice protocol). First NPC bot: **Billy Ray Spivey** — profile `npc-billy-ray-spivey`, verified end-to-end (`deepseek-flash` via `model.default` — same stack as the GM, owner call 2026-10-04; Bot Mode marker, canonical Bot Chat, `message_agent` + live roster proven; first voice check in character, ~7s turns). GM doctrine updated (`ttrpg-campaign-tools.md` → NPC Bots section). Old `bot/npc-template/` retired. Remaining: campaign-layer persona archive, first live scene.

**Update 2026-10-11 (later) — bridge patched: full journal reads + a journal delete tool; bot-era lines scrubbed from three dossiers.** The GM's bridge is now a **vendored patched build** (`bridge/vendor/setup.sh` vendors `foundryvtt-mcp@1.5.2` and applies two local fixes; the delta prints on every run): `get_journal`'s hard-coded 500-char page cap becomes `FOUNDRY_JOURNAL_TEXT_LIMIT` (profile env sets 20000, and pages now render readably — bullets and line breaks instead of run-together text), and a new `delete_journal_entry` tool covers the missing delete path (upstream ships create/search/read only). Profile config repointed at the vendored build (`hermes -p ttrpg config set`, absolute node path + env; timestamped backup `config.yaml.bak-20261011-223443-mcp-vendored`); `bash bridge/check.sh` and `hermes mcp test foundry --profile ttrpg` both PASS — **34 tools**. Verified live: Oakley's dossier reads back at ~15.9k chars (was ~5.9k, cut mid-sentence). Four stale bot-era lines inside the dossiers (Angel, Derringer ×2, Oakley) were fixed by delete + recreate through the new tool; the three touched journals have new ids — Angel `NvFH5rcxn4zp0s6O`, Derringer `PvKsEBS02JYiXgC9`, Oakley `HpblMVKt45NhKDuc` (Billy `03iFuNup3AnIRQ5z`, Jane `UWwckRuYYZ0WapTM`, Carincola `k7gQAI7TFzFN8t5b`, standard `rfxnUrfYBhhCdnAE` unchanged); all seven GM-only, 11 pages, world `journals: 7`, zero remaining "bot" references. Docs updated: `bridge/README.md` (vendored section + 34-tool list), `bot/README.md`, `bot/skills/ttrpg-foundry-bridge.md`, `.gitignore`.

**Update 2026-10-11 — NPC bots retired; NPC dossiers are Foundry-only.** Owner call, two steps. (1) **The bots went:** six `npc-*` Hermes profiles deleted, `message_agent` delegation, the bot-voice caret marker and `bot/npc-maker/` all removed. (2) **The duplicates went:** every NPC's Literary Build dossier is a **GM-only journal** in the `deltagreen` world and the *only* copy anywhere — `<Name> — NPC Dossier (Convergence)`, 11 pages (Brief & knowledge line + sections 1–9 + Appendix). The repo-side `campaigns/<id>/npcs/` sources, the push script, the file template, and the profile-archive tarballs were all deleted — nothing to drift, nothing to sync. The authoring standard + blank sheet now live in the world too (`NPC Dossier — Writing Standard (GM)`; duplicate it to create a new NPC). The GM looks an NPC up (`search_journals` → `get_journal`) and voices them inline. Verified live through the bridge: six dossiers created and read back by name + the standard, world count `journals: 7` — Billy `03iFuNup3AnIRQ5z`, Oakley `soalIlQljeBC5gaR`, Carincola `k7gQAI7TFzFN8t5b`, Jane `UWwckRuYYZ0WapTM`, Angel `BXbSAEPuar1jmUoi`, Derringer `fR8blydMvzrwHwOZ` (three of these ids were later replaced — see the entry above), standard `rfxnUrfYBhhCdnAE`. Caveats recorded: the bridge can create but **not update or delete** journals (superseded hours later — the bridge was patched; see the later entry), and Foundry keeps no automatic world backups (`Data/worlds/deltagreen/`) — copying that dir while Foundry is stopped is the backup. Protocol: `bot/skills/ttrpg-campaign-tools.md` → *NPC Dossiers — Foundry*; retired design kept as history in `docs/npc-bot-base-structure-v2-2026-10-09.md`.

**Update 2026-10-09 — NPC Bot Base Structure v2 (revamp, verified live).** *(Superseded 2026-10-11 — the bots are retired.)* All six bots were refreshed to the v2 base: neutral `terminal.cwd` context isolation, tool surface locked to `memory`, memory limit 1000, maker `--smoke` live checks, and `repin-model.sh` for safe session model re-pins. Docs: `docs/npc-bot-base-structure-v2-2026-10-09.md`. Pending at retirement: the six campaign-side `soul.md` canon writes and the owner's pass on the five new dossiers — the latter still stands, now against the Foundry journals.

**Update 2026-09-29 — world provisioned, first session starting.** Delta Green world `deltagreen` is live and playable: `delta-green-convergence` module installed, Agent Wizard module installed + active, and the player's Agent **Musky Jouse** is built and finished (Federal Agent; stats/skills applied). The earlier "zero add-on modules / adventure not installed" blocker is resolved — mechanics log in `docs/foundry-live-session-2026-09-28.md`. Bridge re-verified live 2026-09-29 (`hermes mcp test foundry --profile ttrpg` → connected, tools discovered).

## What's in this repo

- `pipeline/` — PDF adventure ingestion (`ingest.py` = MarkItDown → LLM → JSON; `import_foundry.py` = JSON validation + import manifest for the GM Bot to execute via its MCP client)
- `bridge/` — Foundry MCP server (foundryvtt-mcp) setup docs + `check.sh` verification harness
- `bot/` — GM Bot config docs + the AI GM doctrine set (core `ttrpg-ai-gm.md`, narrator, prohibitions, campaign-tools, foundry-bridge)
- `docs/` — architecture and research docs (published to GitHub Pages by CI)
- `scripts/setup.sh` — one-time setup helper

## Verified state — re-verified live 2026-09-25

- **Foundry VTT 14.365 is running** (`:30000`, launchd `com.hermes.foundryvtt` → `/Applications/FoundryVTT.app`); `/api/status` reports world `deltagreen` active, system `deltagreen` 1.7.0, 1 user.
- **Foundry bridge is LIVE and verified end to end.** `bash bridge/check.sh` passes all three gates: Foundry `:30000` answers → `mcp-api` credentials authenticate → the MCP server registers all **33 `mcp_foundry_*` tools**. Verified again through Hermes itself: `hermes mcp test foundry --profile ttrpg` → `✓ Connected`, `✓ Tools discovered: 33` (re-run 2026-09-25 after the env-ref fix below).
- **Launch-cwd trap fixed.** The MCP server loads `.env` from its working directory via `dotenv`; the repo `.env` carried `LOG_LEVEL=INFO`, which failed the server's lowercase enum and killed it with an opaque "Connection closed". Value corrected to `info` and `cwd: .../bridge` pinned.
- `mcp-api` service account created in the `deltagreen` world (role 3, Assistant GM). Its password lives only in `~/.hermes/profiles/ttrpg/.env` as `MCP_FOUNDRY_PASSWORD`; `config.yaml` references it as `${env:MCP_FOUNDRY_PASSWORD}`. **Fixed 2026-09-25:** the config had drifted and carried the literal password in plaintext — restored to the env ref and re-verified (`✓ Connected`, 33 tools). Backup: `config.yaml.bak-20260925-175758-mcp-envref`.
- **Memory store isolated and healthy, with embeddings live (fixed 2026-09-25).** `127.0.0.1:8421/health` → `status: ok`, store `~/.memory-tencentdb/ttrpg-memory`. The store had been running with `embeddingService: false` — every write landed as a zero vector, so recall was keyword-only. Cause: its `TDAI_GATEWAY_CONFIG` was a literal unexpanded `$HOME` path (falls back to the default store's config) and the spawn env had no `OPENROUTER_API_KEY`. Fixed via a per-store `tdai-gateway.yaml` + absolute config path + spawn command that sources the profile `.env`; all 23 L1 / 6 L0 records re-embedded. Live search now reports `strategy: hybrid`.
- `foundryvtt-mcp` **pinned to v1.5.2** in the ttrpg profile — tool names and parameter shapes are version-specific.
- `bot/skills/ttrpg-foundry-bridge.md` rewritten against the real v1.5.2 schemas. The previous version had **9 wrong parameter names and 1 nonexistent tool**, and omitted `search_compendium` (the tool that reaches purchased adventure content).
- `ingest.py` runs — needs `OPENROUTER_API_KEY` / `OPENAI_API_KEY` and MarkItDown installed
- `import_foundry.py` is a manifest generator, not a direct importer — Foundry writes happen through the GM Bot's native MCP client (foundryvtt-mcp has **no `create_actor` tool**; actors and roll tables import manually — see `pipeline/import_foundry.py` header)
- GitHub Pages CI: fixed 2026-09-04 (workflow was missing `mkdocs-material`); the deploy pipeline now builds with `--strict`

## Not yet done

- 2026-09-29: adventure module now installed; first session starting (was: no adventure imported, zero sessions played)
- 2026-09-29: add-on modules installed + active (`delta-green-convergence`, `delta-green-agent-wizard`) — earlier "zero modules installed" blocker resolved. Foundry Local REST API module still not installed.
- Owner's pass on the five dossiers from 2026-10-08 (now read as Foundry journals)
- Foundry Local REST API module not installed (compendium search + diagnostics dark)
- Delta Green module: content activation key appears registered in the profile env, but redemption + install are still pending — **suspect labeling**: the key sits in a var named `FOUNDRY_LICENSE_KEY` (with the 2026-08-05 VTT license demoted to `FOUNDRY_LICENSE_KEY_PREV`), which makes the two hard to tell apart. Worth relabeling before the next redeem attempt.
- z.ai editing loop not wired
- Foundry UPnP is enabled (`options.json` → `upnp: true`), so Foundry may be requesting a router port mapping for `:30000`. Turn it off unless remote play is actually needed.

See `docs/backlog.md`.

```


# docs/adventure-pipeline.md

```
# The adventure pipeline

A published adventure goes in, an installable module comes out, and every named
person in the book gets a voice card without anyone remembering to ask for one.

One command:

```
python3 -m adventurekit convert "adventures/inbox/Some Book.pdf" --system deltagreen --backend foundry
```

Or drop the file in `adventures/inbox/` and walk away. `scripts/install-adventure-watch.sh`
installs a launchd job that watches that directory and runs the same command when
it changes. The job picks its own interpreter, waits its turn, and says which
interpreter it used.

This replaces `pipeline/ingest.py`, `pipeline/import_foundry.py`,
`pipeline/ingest_cozyvtt.py`, `pipeline/import_cozyvtt.py` and
`scripts/pdf-to-cozyvtt.sh`. Those were two parallel pipelines with separate
readers, prompts, model ids and truncation bugs. The retired modules were kept
for a while as shims that printed the new command; they are gone now, and git
holds the story.

## The shape

Four stages, one intermediate representation, backends behind one seam. It is the
same shape as `playkit/`: the IR is the contract, and adding a virtual table
means adding one module in `render/` plus one line in its registry.

```
source  ->  extract  ->  enrich  ->  render
 pages       IR          cards       module
                        cast index   pack
                        scene graph  import plan
```

Each stage writes its artifact under `build/<name>/` and records in `run.json`
which source hash it consumed. A failure at stage three does not throw away
stages one and two: `--from enrich` picks up where it stopped, and `--only
extract` runs one stage alone. Nothing is recomputed if its artifact is on disk
and its input hash is unchanged. For extraction that input hash is the text of
the chunk itself, not of the file it came from, so repairing some pages re-reads
those pages and leaves the rest of the book alone.

### source — `adventurekit/source.py`

Reads the file page by page. PDF through `pymupdf`, markdown, text and HTML
directly. The page number travels with the text from here on, because it is the
only provenance that matters when someone later asks where a fact came from.

**A page that is a picture is read from the picture.** A scanned book has pages
with no text layer at all, and they used to arrive as empty pages and then as gaps.
Where a page holds too little text for the layer to be trusted, the page is rendered
and read with the on-device OCR reader, and the reading is kept only when it found
more than the layer did: a map or an illustration comes back as the same noise either
way, and that noise is worse than an empty page. The count of pages read this way is
reported, and with no reader on the machine the run says so rather than staying
quiet. A source with no title of its own is named after its file, so a build never
calls a book Untitled.

### extract — `adventurekit/extract.py`, `adventurekit/llm.py`

Chunked extraction, one artifact per chunk (`extract/chunk-000.json`), each
stamped with the hash of the text it read. Chunking is why the old 60,000
character truncation is gone: a long book is read in pieces and merged, and the
merge collapses a person who appears in three chapters into one record.

The model is asked for JSON and gives JSON. `adventurekit/llm.py` is stdlib only
and talks to OpenRouter directly, so the pipeline has no dependency on an SDK
being installed in whatever python runs it. `Completer` is the seam: the tests
pass a stub and run the whole pipeline with no network.

**The budget holds the thinking and the answer together.** The model is a
reasoning model, and on this route the tokens it spends thinking are billed
against `max_tokens`; a cap on that thinking is accepted and then ignored.
Measured on a 23,000-character chunk of a setting book: at 8,000 the entire budget
went on reasoning and the answer arrived empty, at 16,000 it answered in full, and
an unused ceiling costs nothing. The old default of 8,000 therefore turned every
chunk into a gap, because the retries hit the same wall, and the run finished
reporting success with an empty extraction. `DEFAULT_MAX_TOKENS` is now well clear
of the measured need, and `read_completion` reports truncation as the budget it is
rather than as a model that said nothing.

What the model returns is not trusted. Numbers that come from a printed stat
block are kept verbatim and separately from the narrative fields, and a fact with
no page behind it is marked inferred.

### enrich — `adventurekit/enrich.py`

Three things derived from the printed text, not from a template:

- a **voice card** for every named person, scored on the five axes against
  `bot/skills/references/big-five-voice-cards.md`
- a **cast index**: who appears in which scene, and who is named but never placed
- a **scene graph**: the clues each scene holds and the scenes they point at

The card markdown is byte-for-byte the format `scripts/voice-cards.py` already
parses. That was a deliberate choice: a generator with its own format would
produce cards the existing validator rejects and the existing reader cannot
print. Existing cards are never overwritten — the generator appends only people
who have no card yet, so a hand-edited card survives a re-run.

### render — `adventurekit/render/`

`RenderResult` in, files out, no shared state, the same seam shape as
`playkit/backend.py`.

The **Foundry** backend writes a module directory with a `module.json` and a
compendium pack of type `Adventure` — the pack type Foundry's own importer
consumes. Importing it creates the scenes, journals, actors, items, tables and
folders in one click, the way a sold module is imported. The document shapes come
from two authorities rather than from memory: Foundry's own
`common/documents/adventure.mjs` and the shape of a real sold pack read out of a
LevelDB copy.

The **CozyVTT** backend renders a campaign scaffold, a JSON document set and a
printed import plan naming the bridge calls in order. It does not perform the
import, because CozyVTT is a live server and a renderer that also wrote to it
could not be re-run.

Adding a backend is one module and one registry line:

```python
# adventurekit/render/myvtt.py
def render(adventure, out_dir, options) -> RenderResult: ...
```

```python
# adventurekit/render/__init__.py
BACKENDS = {"foundry": ..., "cozyvtt": ..., "myvtt": ...}
```

Nothing in `source.py`, `extract.py` or `enrich.py` changes, and no backend sees
another backend's output.

## Adding a game system

One file: `adventurekit/systems.py`. A `SystemProfile` says the Foundry system
id, the actor type, the item types, whether stats are rolled on a d100 or a d20,
and the stat block shape the extractor should look for. Extraction, enrichment
and every renderer are system-blind.

## What a PDF cannot give you

A published PDF carries prose and printed numbers. It does not carry a map as
geometry, and it does not carry art at all.

So these are recorded as gaps and never invented:

- **map images**, when a map is printed as a picture in the book
- **walls, lights and token placement** — geometry is not in the text
- **token and handout art** — the publisher ships those as image files
- **stat blocks the book does not print**, for people who only get a mention

Every gap lands in `build/<name>/GAPS.md` and in the module's `MANIFEST.md`, with
what is missing, where in the book it belongs, and why it could not be produced.
`GAPS.md` is the file to read before running the thing. A module that imports
cleanly and has fourteen gaps is honest; a module with invented wall geometry
would be a lie the table discovers in play.

## A hole is not an empty result

Gaps are expected. A stage doing *less than its whole job* is not, and the two are
tracked separately, because the failure that matters is the one that looks like
success.

The case this exists for: a chunk whose answer came back unparseable was recorded
in the stage's notes, dropped, and the run still reported `done`. The module came
out empty, the drop folder moved the file into `done/`, and nothing anywhere said
the book had not been read. A missing chunk is a missing chapter, and it has to be
as loud as a missing map.

So each stage reports a status of `done`, `reused` or `partial`, and a run is
`ok` only when no stage is partial:

- a chunk that produces nothing, after three attempts, is named in `GAPS.md` and
  in the module's `MANIFEST.md`, and makes the extraction partial
- JSON that parses and describes nothing counts as producing nothing. It is the
  same hole with a better disguise
- a voice card the structural checks refuse is not written at all. It used to be
  written with a note, which put a card the pipeline knew was broken into the
  campaign file; a score that could not be read used to become a middle 3, which
  put a number on the card that nobody had read
- a card batch that never answers names every person in it as having no card
- a compendium pack that cannot be written (no Foundry library on this machine)
  leaves the documents in `pack-documents.json`, drops the `packs` entry from
  `module.json` so Foundry never shows a pack that is not there, and records why

`convert` exits non-zero when a run is not `ok`, and the drop folder moves the
file to `inbox/failed/` rather than `done/`. A stage that is partial is never
reused: the next run redoes it, so a second attempt at the same file heals the
hole instead of baking it in.

Malformed answers are retried three times before any of that, because a model
that returns unparseable JSON usually returns parseable JSON when asked again.

## One run at a time, in an interpreter that can read the book

The drop folder has two failure modes that only show up once it runs unattended,
and both were found by watching it do exactly that.

**Two runs over one file.** launchd fires the watcher when the watched directory
changes, and moving a converted file into `done/` is a change, so a second run
starting while the first is still working is the normal case. Observed live: the
watcher and a hand-run command both converted the same PDF and the second died in
`shutil.move` with `FileNotFoundError`, because the first had already moved it.
`inbox.run()` now takes an exclusive lock for the whole run, waiting up to
`LOCK_WAIT_SECONDS` and saying so loudly if it never gets in. The lock file lives
beside the inbox, never inside it, because a file appearing in the watched
directory is the thing that starts a run. The move itself reports a file that
went away instead of raising, so one file nobody wants cannot abort a run.

**The wrong python.** launchd gives a job almost no environment, and this machine
has more than one `python3` with different packages: Homebrew's 3.15 is first on
a stock `PATH` and cannot `import pymupdf`, while `/usr/local/bin/python3` (3.14)
can. The watcher used to inherit whichever one `PATH` found, so a PDF dropped in
the folder failed there while the identical command worked by hand, and a
markdown file hid it because markdown needs no PDF reader. `scripts/pick-python.sh`
holds one resolver, sourced by the watcher and by `scripts/doctor.sh`: it tests the
candidates for both capabilities the pipeline needs, the chosen one goes in the log,
and a machine with none of them refuses to run rather than converting with a reader
that cannot do the job. `pick_python_gaps` names which capability a candidate is
missing, so a refusal says the gap instead of the symptom.
`adventurekit doctor` prints
`sys.executable` beside the version for the same reason: "3.14.0" alone cannot
tell you whether the run you are looking at is the run you tested.

**The python that trusts nothing.** The second capability was found the same way,
by watching a run. A python.org framework interpreter ships no CA bundle of its
own: its default path points at a certifi bundle that exists only once
`pip install certifi` has put one there. Until then every model call fails with
`CERTIFICATE_VERIFY_FAILED`, and because that failure is caught per chunk and
recorded as a gap, the run finishes reporting success with an empty extraction and
no error line anywhere. The resolver now tests for a populated trust store as well,
and it tests it offline, so an offline machine still converts.

`adventurekit.llm` resolves trust for itself as well, in the order the resolver
prefers: whatever the interpreter already trusts, then certifi, then
`SSL_CERT_FILE`, then the bundle the platform ships. A candidate that exists but
will not load is skipped rather than fatal. That covers a caller that never goes
through the resolver, and `adventurekit doctor` prints the store it resolved under
`ca_source`.

## The IR

`adventurekit/ir.py` is the contract, and it is VTT-neutral: metadata, chapters
and areas, scenes, journal entries with page structure, NPCs with printed
statblocks, items, roll tables, handouts.

Two rules hold everywhere in it.

**Absence is absent.** There is no empty-string placeholder and no `null` default
that reads as "no difference here". A field that is not there was not in the
source. A record that gains a dimension states its value, so a missing key never
silently means "nothing to say".

**Every fact carries provenance.** Printed page, printed heading, and where it
matters the quoted fragment. An `inferred` flag marks material the pipeline added
rather than read.

Ids are derived from printed names (`sha256` prefix), so re-importing an
adventure updates the documents it made instead of duplicating them.

## Tests

```
python3 -m unittest discover -s adventurekit/tests -t .
```

The fixture is `adventurekit/fixtures/lantern-keepers.md`, this repo's own prose,
and the suite runs the whole pipeline over it: real source reader, real IR, real
Foundry renderer, real LevelDB pack writer, and the real `scripts/voice-cards.py`
parser reading back the card file the pipeline wrote. Only the model is stubbed,
because only the model needs a network.

The pack test reads the pack back out of LevelDB with `adventurekit/tests/read-pack.mjs`.
A pack that was written is not a pack that can be read, and only the second one
matters.

## Checking the install

```
python3 -m adventurekit doctor
scripts/doctor.sh
```

`adventurekit doctor` checks the PDF reader, node, the pack writer, the Foundry
library the pack writer needs, the extraction key, both backends, and an IR round
trip. `scripts/doctor.sh` runs it as part of the repo's health check, so a broken
install is visible before it is discovered at the table.

```


# docs/adventure-support.md

```
# Adventure support: what "optimized for Foundry" means here

The GM reads the adventure from Foundry, not from a PDF. This page defines the
shape a module has to have, how the GM reads it, and what to do when a module
does not qualify.

## The rule

The written adventure is canonical. The GM reads the module's own text before
each scene, in full, and runs what is printed. Improvisation attaches to printed
material rather than replacing it. That is only possible when the text exists
inside the Foundry world.

## The supported shape

A module works out of the box when it ships:

- **A journal with the adventure text.** One journal, many pages, the printed
  chapter text on those pages.
- **Handouts.** Player-facing props as journal pages or images.
- **Stat blocks as actors or in the text.** Either is fine; actors are better
  because the GM can roll from them.
- **Scenes and maps.** Optional. Useful when position matters, unnecessary for
  theater of the mind.
- **A compendium pack.** The backstop. If the bridge cannot read a journal, the
  GM can read the pack directly from disk.

Modules from the major publishers that carry journal text and a compendium pack
qualify. Image-only modules, or modules that only bundle art and a PDF, do not.

## How the GM reads a module

1. **Bridge first.** `search_journals` and `get_journal` read the text through
   the Foundry MCP connection. For ground truth while the bridge cache lies,
   `node bridge/foundry/read-world.cjs journal <id|name>` reads the same pages from the
   world's LevelDB. The vendored bridge returns each page in full;
   there is no default cap. A cap exists only if `FOUNDRY_JOURNAL_TEXT_LIMIT`
   is set by the operator.
2. **The pack second.** When the bridge cannot reach a document, the GM reads
   the compendium LevelDB directly with Foundry's bundled `classic-level`. This
   is the path the doctrine describes for module text and embedded items.
3. **The printed page before the scene.** Not the outline, not the summary, not
   memory. The page for the scene about to be run.

## What the GM needs from you

- The module installed and enabled in the world.
- One readable journal, or a compendium pack, with the text.
- The scene name, if scenes exist, so the GM can read the right page.
- The campaign folder seeded and the clock started before the first scene.

## When the module does not qualify

Three fallbacks, in order:

1. **Buy the Foundry module** if one exists. It is the cheapest route to
   readable text and the only one that keeps the maps and handouts intact.
2. **Ingest the PDF.** Requires the PDF to have a text layer.
   `python3 -m adventurekit convert path/to/adventure.pdf --system deltagreen
   --backend foundry` reads it page by page and renders an installable module.
   Quality depends on that text layer.
3. **Type the prep.** For a short adventure, reading the PDF once and writing
   the scenario file by hand is faster and more accurate than any pipeline.

## Legal line

The repository never contains module text. Campaign folders are gitignored.
Keep purchased material private; the public repo carries code, doctrine, and
templates only.

```


# docs/foundry-operations.md

```
# Foundry operations

The deep reference behind `bot/skills/ttrpg-foundry-bridge.md`. Read the skill
first; come here when a bridge, a world, or a write misbehaves.

## Guides

- [MCP bridge](foundry-operations/mcp-bridge.md): what the bridge is, how to
  prove it, the two zero-tool causes, the shell fallback, and the diagnostics.
- [Vendored patch](foundry-operations/vendored-patch.md): how to patch the
  bridge package without forking it.
- [Content provisioning](foundry-operations/content-provisioning.md): modules,
  licenses, packs, and the fresh-world checklist.
- [Session orientation](foundry-operations/session-orientation.md): the first
  ten minutes of a session, the world state, and the journal map.
- [Published module prep](foundry-operations/published-module-prep.md): reading
  the module, the page discipline, and the prep layers.
- [Table and combat](foundry-operations/table-and-combat.md): the table
  rituals, combat pacing, and the stall protocol.
- [Delta Green 2e data model](foundry-operations/deltagreen-data-model.md): the
  system-specific appendix. The doctrine is system-agnostic; this is the
  current implementation and a template for another system.

## Helpers

- `bridge/check.sh`: the health check.
- `bridge/foundry/foundry-call.py`: call one bridge tool from a shell, no toolseat
  needed.
- `bridge/foundry/read-journals.py`: dump full journal text from a world's LevelDB.
- `bridge/foundry/read-leveldb.mjs`: read a LevelDB pack with Foundry's bundled
  `classic-level`.

## The rule

Foundry is the table, not a library. Read the page for the current scene, put
the map up, place the tokens, and move them when the fiction moves. If the
bridge is down, say so and run narrative-only; never invent a sheet, a roll, or
a token position.

```


# docs/index.md

```
# AI Game Master for Published Adventures

Play the adventures you already own with an AI game master. It reads the module,
runs it as written, narrates, voices the characters, rolls real dice, and
remembers what happened. It runs on your own computer.

A session costs a few cents. The software is free. You bring the adventure.

---

## Start here

1. **[Set up the game master](quickstart.md)** — from nothing to playing, one
   step at a time, for both tables.
2. **[Interactive setup wizard](setup-wizard.html)** — the same steps, with each
   one checked as you go. Open it in a browser.
3. **[Troubleshooting](reference/troubleshooting.md)** — when something does not
   work.

---

## What you need

- A computer (Mac, Linux, or Windows with WSL2).
- An adventure you own.
- Foundry VTT (one-time $50) or CozyVTT (free).
- A free OpenRouter account for the model.

---

## Choosing a table

Foundry VTT gives you the best maps, lighting and sheets, and the largest module
library. CozyVTT is free and open source, and does everything this system needs.
The game master works the same either way. Use whichever you have.

---

## Beyond the basics

This documentation is written for two readers. If you only want to play, the
setup guide is all you need. The rest is here for when you want to look under the
hood.

- **How it works** — [architecture](architecture/overview.md),
  [the offscreen clock](architecture/worldengine.md),
  [memory](architecture/memory.md).
- **Running a game** — [campaigns](ops/campaigns.md),
  [health checks](ops/doctor.md), [syncing skills](ops/sync-skills.md).
- **Adding content** — [game systems](dev/game-systems.md),
  [the adventure pipeline](adventure-pipeline.md).
- **Command reference** — [worldengine](reference/worldengine-cli.md),
  [Hermes](reference/hermes-commands.md),
  [configuration](reference/configuration.md).
- **[Why it is built this way](philosophy.md)**
- **[License](license.md)**

```


# docs/license.md

```
# License

## MIT License

```
Copyright (c) 2024-2026 Chris Coon (luckrucksack)

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

---

## Third-Party Licenses

This project uses several third-party components. Their licenses are reproduced below.

### Hermes Agent

Licensed under the Hermes Agent license. See https://github.com/NousResearch/hermes-agent

### Foundry VTT

Proprietary. Requires a $50 license from https://foundryvtt.com

### CozyVTT

Licensed under AGPLv3. See https://github.com/CheekyChinchilla/CozyVTT

### Delta Green

© Arc Dream Publishing. The Delta Green rulebook and modules are commercial products. You must own them to play. This engine provides a game system package for CozyVTT and reads Foundry modules — it does not redistribute Delta Green content.

### TencentDB Agent Memory

Licensed under Apache 2.0. See https://github.com/TencentDB/agent-memory

### MCP (Model Context Protocol)

MIT License. See https://github.com/modelcontextprotocol

### fastmcp

MIT License. See https://github.com/jlowin/fastmcp

### MarkItDown

MIT License. See https://github.com/microsoft/markitdown

### PyMuPDF (fitz)

AGPLv3. See https://github.com/pymupdf/PyMuPDF

### Apple Vision Framework

Proprietary Apple API. Used via PyObjC bridge.

### Docker

Apache 2.0. See https://github.com/docker/docker

### MkDocs Material

MIT License. See https://github.com/squidfunk/mkdocs-material

### All Python Dependencies

See `pyproject.toml` and `uv.lock` for full dependency tree with licenses.

---

## Adventure Content

**This repository does not include any adventure content.**

You must purchase adventure modules (Delta Green: Extremophilia, Call of Cthulhu scenarios, D&D modules, etc.) from their respective publishers. This engine reads the modules you own — it does not provide them.

---

## Attribution

If you use this engine in a project, stream, or publication, attribution is appreciated but not required:

> AI Game Master by luckrucksack/ttrpg-gm (MIT License)
> https://github.com/luckrucksack/ttrpg-gm

---

## No Warranty

This software is provided "as is" without warranty of any kind. The authors are not liable for any damages arising from its use, including but not limited to: corrupted campaign data, lost sessions, rules misinterpretation, or existential horror inflicted on your players.
```


# docs/philosophy.md

```
# Why it is built this way

## Published adventures first

You buy the adventure. The AI reads it and runs it.

The mystery, the characters and the horror stay the work of the human author.
The AI carries the parts a game master carries at the table: narration, voices,
dice, bookkeeping, and the world moving between sessions. It does not write
adventures of its own.

## You host it

The whole thing runs on your machine. There is no account to make and no service
to subscribe to. Your campaigns live in a folder on your computer and stay out of
this repository. If this project disappeared tomorrow you would still have your
campaigns, your table and your adventures.

## Everything is checkable

Nothing asks to be trusted. Every die roll is printed in the log. Every action the
game master takes is recorded with a time and a reason. A health check verifies
the whole stack before play. You can look back at any session and see what
happened and why.

## Rules and systems are separate

The game master's rules know how to run a game: pacing, voice, memory, honesty.
The game system is data: attributes, skills, dice, sheet layout. Adding a system
means adding a data file or installing a module, and nothing in the game master
changes.

## Built for one player

It is made for one player and one game master, and it works for a group as well.
More players means more voices at the table; the world runs the same way.

## The AI is the game master

The bot is not an assistant helping you run a game. It is the game master. It
writes events, voices the characters, rolls the dice, keeps the clock and
remembers. You make the choices.

## Cost

A four-hour session costs a few cents. The software is free. You pay for your
table (Foundry, one time, or CozyVTT, free), the adventures you play, and the
model, which typically runs a few dollars a month.

## License

MIT. The adventures are not included. Buy them from their publishers; this
project runs them and does not redistribute them.

```


# docs/playkit-architecture.md

```
# playkit: an architecture for running published adventures

The problem is old and has a name in every medium: how do you execute someone else's authored content while letting a participant go anywhere?

Film calls it coverage. Games call it a quest system. Interactive fiction worked it hardest, and got furthest: Emily Short's writing on **storylets**, **quality-based narrative** and **salience-based narrative** describes content as a database of units, each gated by world state, selected at runtime by what is currently true. Failbetter built entire games on it. The insight worth stealing is that authored content and improvised content are the same kind of object, differing only in provenance and gating.

This is that architecture, at tabletop scale, with no dependency on a system or a virtual tabletop.

## The two failures it exists to prevent

**Drift.** The GM invents so much connective tissue that the published adventure stops being the thing being played. The module becomes a vibe, then a memory, then a name on a folder.

**Rigidity.** The GM follows the text into a wall. The player does the one thing the author did not anticipate, and either the world refuses to answer or the game stops while the GM reads.

Fidelity and flexibility are not a trade-off to be balanced at runtime. They are separated into two surfaces, and each is handled by different machinery.

## Four kinds of object

**Canon** is declared. A scenario is data, in YAML: nodes, clues, conclusions, ticks, actors. If it is not in the file, it is not true. The declaration is derived from the printed text, and the printed text remains the authority where they differ.

**Play state** is recorded. What has been learned, where the player has been, what has been resolved, what day it is. State is a set of facts plus a log, and it is cheap to read and write.

**Intents** are how the engine asks the table for something. `activate_scene`, `place_token`, `move_token`, `push_handout`, `roll`, `write_stat`. The engine never imports Foundry. Foundry is a backend that carries out intents; so is a notebook, so is a Discord channel, so is the recorder used in tests.

**Bridge** is invented material, and it is a first-class object with a required tether. A bridge clue names the anchor it attaches to. A bridge actor names the printed thing they attach to. A bridge scene records what forced it. No tether, no admission.

## Fidelity: five invariants, checked

These are cheap boolean checks over the declaration, run before a session:

- **F1** every declaration resolves to something real. No dangling clue, anchor or clock reference.
- **F2** every truth is reachable by three routes. The three-clue rule, mechanically enforced.
- **F3** no node is stranded. Every node is either an entry point or has something pointing at it, and is reachable from an entry.
- **F4** the clock names actors that exist.
- **F5** invented material names its anchor.

A failure is a defect in the declaration, not a judgement call at the table. `contract.report()` returns violations tagged with the invariant they broke.

## Flexibility: a declared surface

Flexibility is not a loophole, it is a namespace. Invented material is legal, marked, and auditable:

```python
scn = bridge.actor(scn, id="ruiz", name="Deputy Ruiz", anchor="potter")
scn = bridge.clue(scn, id="ruiz_tip", text="Ruiz mentions the widow's brother",
                  leads_to="jacobs", anchor="body", found_at="authorities")
bridge.audit(scn)   # ['actor ruiz -> potter', 'clue ruiz_tip -> body (jacobs)']
```

`flexibility_used()` counts how much of the campaign is bridge material. `drift()` turns that count into a judgement by putting it beside the signals that actually matter:

- **ratio** of invented routes to printed routes, with an alarm threshold at 1.0
- **coverage**: the share of printed nodes the player has actually entered
- **bypassed**: printed nodes that are reachable, whose neighbours have been seen, and which have not been visited, which is the shape of a text being quietly skipped
- **alarm**: true when the ratio is over threshold or anything is bypassed

The honest limitation is that provenance counting cannot see everything. A GM can stay at a 0.2 ratio and still gut the adventure by contradicting printed facts without adding a single clue, and nothing here would notice. That is why the drift report is a smoke alarm and the page read is the actual safeguard.

## The runtime query that matters

`runtime.thin_conclusions()` returns the truths that currently have fewer than three live routes, along with the anchors available to attach new material to. That list is the invention brief: it says what the player must be able to work out, how thin the path currently is, and which pieces of canon a new route may tether to.

That single function is the whole thesis. It tells the GM when fidelity is at risk and constrains the fix to material that reconnects to the text.

## Why the shape is right

The declaration is data, so it can be authored from a module, diffed between sessions, and linted in CI.

The engine is pure functions over (scenario, state), so it has no dependencies and no lifecycle, and it is trivially testable.

Backends are a protocol, so Foundry is one implementation among many and can be swapped for a test recorder in a unit test.

Provenance is mandatory, so the fiction's authorship stays legible after fifty sessions.

None of it knows what a d20 is, which is the point. Delta Green, Call of Cthulhu, Blades in the Dark and a homebrew system differ in their resolution mechanics and agree on nodes, clues, truths, clocks and cast.

## What is deliberately not here

No combat resolution, no dice, no character sheets. Those belong to the system and the VTT, and duplicating them would guarantee drift between two sources of truth.

No prose. The engine says what is true and what is available; the voice directive says how it sounds.

No automatic generation of bridge content. The model writes the deputy; the engine only insists that the deputy attach to the sheriff's office and that the file remembers.

## Files

```
playkit/
  model.py      declared objects, frozen dataclasses, YAML loading
  state.py      facts, visits, resolved, clock, log; JSON persistence
  lint.py       static checks, one code per failure mode
  contract.py   the invariants, in fidelity and flexibility
  bridge.py     sanctioned invention, tethered and audited
  runtime.py    available(), live_clues(), thin_conclusions(), due_ticks(), brief()
  backend.py    Intent, Backend protocol, Recorder, Table facade
  cli.py        lint | brief | advance | visit
  tests/        17 tests over the invariants, the runtime and the seam
```

## Borrowed from

- **Storylets, quality-based narrative, salience-based narrative**: Emily Short's essays; Failbetter's *Fallen London*.
- **The Three Clue Rule** and **node-based scenario design**: Justin Alexander, thealexandrian.net.
- **The conspyramid**: Robin Laws and Ken Hite, *Night's Black Agents*.
- **The eight steps of the Lazy DM**: Sly Flourish.
- **Fronts and clocks**: *Apocalypse World* / *Dungeon World*.
- **Delta Green handler practice**: build the timeline first, because the printed scenarios are exacting about detail.

```


# docs/quickstart.md

```
# Set up the AI game master

Two parts. First you install the engine on your computer, then you connect it to
your table. After that you can play.

Foundry VTT and CozyVTT each have their own four or five steps. Pick one and
follow it to the end. You do not need to read the other.

Things you need before you start:

- Hermes Agent installed, and able to answer a message.
- Node 18 or newer.
- An OpenRouter account. The key goes into the setup below.
- An adventure you own.

---

## Foundry VTT

### 1. Get the repo

```bash
git clone https://github.com/luckrucksack/ttrpg-gm.git
cd ttrpg-gm
```

### 2. Create the bridge user in Foundry

The AI reads Foundry through a user account you make for it. Do this before the
next step, because the installer will ask for the password.

1. Open Foundry in a browser and launch your world.
2. **Configuration → User Management → Create User**.
3. Name it `mcp-api`, set the role to **Assistant GM**, and give it a strong
   password.

Assistant GM is the right role. It can read the world and change the things a
game needs, but it cannot touch your settings.

### 3. Run the installer

```bash
scripts/install.sh --profile ttrpg
```

It asks for the password you just set, then sets everything up and finishes with
a health check. Nothing it writes goes into the repository. Your key and the
password land in the profile's private settings file.

The installer does not make a campaign. That comes in step 5, once you have an
adventure.

### 4. Install your adventure in Foundry

1. Buy the module on the Foundry site or from the publisher, and redeem any
   content key under **Purchased Content**.
2. **Foundry Setup → Add-on Modules → Install**, filter by Premium Content,
   install it.
3. Launch the world and enable the module under **Manage Modules**.
4. Open the module's journal and check that the pages have readable text. That
   text is what the game master reads.

### 5. Make a campaign

One campaign per adventure:

```bash
scripts/new-campaign.sh my-campaign
```

This copies a starting folder into `campaigns/my-campaign/`. Fill it in before
the first scene; the game master will tell you what it still needs.

### 6. Start playing

```bash
hermes -p ttrpg
```

Send this as your first message:

> Read `START-HERE.md` in the repo, then run the pre-game protocol for
> campaigns/my-campaign. Tell me what you need from me before the first scene.

It reads its rules, inspects the module, and asks for anything missing instead of
making it up. Once it says it is ready, tell it to run the opening scene.

### 7. Check it any time

```bash
scripts/doctor.sh --profile ttrpg --campaign my-campaign
```

Every line should say PASS. If the bridge line fails, the bridge user or its
password is wrong, or Foundry is not running.

---

## CozyVTT (free)

### 1. Get the repo and install

```bash
git clone https://github.com/luckrucksack/ttrpg-gm.git
cd ttrpg-gm
scripts/install-cozyvtt.sh
```

This installs CozyVTT (Docker), starts it, and creates the game master's Hermes
profile. The first run pulls the container images, so give it a few minutes. When
it finishes it prints the next steps, which are the rest of this page.

You need Docker installed first. If you do not have it, install Docker Desktop.

### 2. Set up CozyVTT in the browser

1. Open <http://localhost:8080>.
2. Complete the setup wizard and create your admin account. Remember the email
   and password; the AI uses them too.
3. **Admin → Game Systems → Import**, and upload
   `templates/cozyvtt/game-systems/delta-green.json` from the repo. Use the full
   path the installer printed.
4. Create a campaign, open it, and copy the UUID out of the address bar. It looks
   like `http://localhost:8080/campaign/<UUID>/table`.

### 3. Point Hermes at it

Replace the placeholders with your own key, your CozyVTT login, and the UUID:

```bash
hermes -p bugbear-rodeo config set env.OPENROUTER_API_KEY "YOUR_KEY"
hermes -p bugbear-rodeo config set mcp_servers.cozyvtt.env.COZYVTT_URL "http://localhost:8080"
hermes -p bugbear-rodeo config set mcp_servers.cozyvtt.env.COZYVTT_EMAIL "your@email.com"
hermes -p bugbear-rodeo config set mcp_servers.cozyvtt.env.COZYVTT_PASSWORD "your-password"
hermes -p bugbear-rodeo config set mcp_servers.cozyvtt.env.COZYVTT_CAMPAIGN_ID "YOUR_UUID"
```

An OpenRouter key is free to get at <https://openrouter.ai/keys>. The model runs
there.

### 4. Make a campaign and check it

```bash
./scripts/sync-skills.sh --profile bugbear-rodeo
./scripts/new-campaign-cozyvtt.sh my-campaign delta-green
./scripts/doctor-cozyvtt.sh my-campaign bugbear-rodeo
```

Every line of the doctor should say PASS.

### 5. Start playing

```bash
hermes -p bugbear-rodeo
```

Send this as your first message:

> Read `START-HERE.md` in the repo, then run the pre-game protocol for
> campaigns/my-campaign. Tell me what you need from me before the first scene.

---

## When something goes wrong

- **The bridge check fails with "no tools".** The `mcp-api` user does not exist,
  its password is wrong, or Foundry is not running. Fix the user first, then run
  `bash bridge/check.sh`.
- **The game master answers like a plain assistant.** Its rules did not load. Run
  `hermes -p ttrpg skills list` and look for `ttrpg-` entries, then re-run the
  installer.
- **A model or login error.** Add your OpenRouter key to the profile with the
  `config set` line above.
- **The module has no readable text.** Some modules ship as pictures only, or as
  a PDF. Those need the [adventure pipeline](adventure-pipeline.md) first.

More in [troubleshooting](reference/troubleshooting.md).

```


# docs/setup-wizard.md

```
# Interactive setup wizard

`docs/setup-wizard.html` is one web page that walks you through setup and checks
each step against your machine as you go. Open it in a browser:

- macOS: `open docs/setup-wizard.html`
- Linux: `xdg-open docs/setup-wizard.html`
- Windows: `start docs/setup-wizard.html`

It follows the CozyVTT path. If you are setting up Foundry instead, use
[the setup guide](quickstart.md); the wizard's CozyVTT steps do not apply to you.

Each step has a button that runs a real check. Opened straight from disk (a
`file://` address) the page cannot run checks, so it shows you the command to run
by hand. To let the checks run, serve the repo first:

```bash
python3 -m http.server 8000
```

Then open <http://localhost:8000/docs/setup-wizard.html>.

```


# bridge/README.md

```
# Bridge: Foundry VTT MCP Connection

Connects the Hermes GM Bot to Foundry VTT via
[laurigates/foundryvtt-mcp](https://github.com/laurigates/foundryvtt-mcp) — an
open-source MCP server that exposes Foundry's document API as tools.

## Architecture

```
GM Bot (Hermes ttrpg profile)
  ┃ native MCP client
  ┃
  ┃ foundryvtt-mcp (Node.js process, managed by Hermes)
  ┃  ─ reads actors, journals, compendia, scenes
  ┃  ─ creates/updates documents
  ┃  ─ manages combat, initiative, conditions
  ┃  ─ rolls dice via Foundry's engine
  ┃
  ▼
Foundry VTT (:30000)
```

## Setup

### 0. Where the world runs

Foundry VTT runs on **this Mac**, not on a separate box. The launchd job
`com.hermes.foundryvtt` starts Foundry through
`bridge/foundry/foundry-host-shim.mjs` with `--world=deltagreen --port=30000`, and
four bridge processes connect to it. So "port 30000 does not answer" means that
job is down, never that the host lives elsewhere: check
`pgrep -fl 'foundry-host-shim'` and
`launchctl print gui/$(id -u)/com.hermes.foundryvtt` before concluding anything
about where Foundry is. A reading of the BOSGAME B100 mini PC in old notes is a migration
*plan* (docs/archive/migration-mini-pc-2026-11-18.md), never the live setup.

The shim is there for one reason: Foundry refuses to open a world when the
machine's hostname is not the one the license was signed for, and this Mac has
been renamed (`MacBookAir`, against a license signed for `chriss-air.lan`). The
shim reads that host out of `license.json`, overrides `os.hostname()` inside its
own process, and imports the app's `main.js`, so nothing outside the process
changes. Install or repair the job with `scripts/install-foundry-host.sh`: it
refuses to install a plist that does not name the shim, then proves the licence is
accepted. `--check` answers the same question without touching anything. Starting
`/Applications/FoundryVTT.app` by hand bypasses the shim and fails the licence
check, so the way in is the job, or the Dock launcher, which kickstarts it.

### 1. Create a Foundry user for the MCP server

In Foundry VTT, with the world running:

1. **Configuration → User Management → Create User**
2. Username: `mcp-api`
3. Password: the value of `MCP_FOUNDRY_PASSWORD` in the profile `.env`
   (see step 3 — read it from there rather than inventing one)
4. Role: **Assistant GM** (required to read world data and mutate game state)
5. Save

Foundry hashes the password server-side on create, so the same plaintext value
works for the socket login.

### 2. Build the vendored server

The GM runs a **vendored, patched** copy of the pinned package. Upstream
hard-codes a 500-character limit on journal page text, which truncates long
entries (the NPC dossiers) mid-sentence.

```bash
bash bridge/vendor/setup.sh          # vendors foundryvtt-mcp@1.5.2 + applies the local patch
node bridge/vendor/foundryvtt-mcp/dist/index.js    # bare run: attached and silent = success
```

The vendored tree is gitignored; `setup.sh` rebuilds it from npm plus the patch
and prints the delta. It speaks stdio MCP; a bare run with valid env vars stays
attached and silent. That is success. It exits non-zero on a bad URL, bad
credentials, or a stopped world.

### 3. Wire into Hermes

`~/.hermes/profiles/ttrpg/config.yaml`:

```yaml
mcp_servers:
  foundry:
    command: /Users/chriscoon/.local/bin/node
    args: [/Users/chriscoon/ttrpg_gm/bridge/vendor/foundryvtt-mcp/dist/index.js]
    env:
      FOUNDRY_URL: "http://localhost:30000"
      FOUNDRY_USERNAME: "mcp-api"
      FOUNDRY_PASSWORD: "${MCP_FOUNDRY_PASSWORD}"
      FOUNDRY_WRITE_ENABLED: "true"
      FOUNDRY_JOURNAL_TEXT_LIMIT: "20000"   # the local patch reads this; stock builds ignore it
    timeout: 120
    connect_timeout: 30
```

(Live values are set with `hermes -p ttrpg config set`; see `STATUS.md`.)

The secret itself lives in `~/.hermes/profiles/ttrpg/.env` (mode 600):

```
MCP_FOUNDRY_PASSWORD=<generated at provisioning time>
```

Hermes expands `${VAR}` from the profile's secret scope at launch, so the
password never appears in `config.yaml` or in git.

> Gotcha: an **unset** variable is passed through literally. If auth fails with
> a password that looks like `${...}`, the variable is missing from the `.env`
> the profile loads.

Pin the version (`1.5.2`, pinned in `vendor/setup.sh`). A float to latest can
rename tool parameters silently. The pin is now a **vendor pin**: the patched
build is generated from that exact version, so a version bump means re-running
`setup.sh` and re-checking the delta.

### 4. Restart the ttrpg profile, then verify

```bash
bash bridge/check.sh
```

## The hidden GM client (canvas road)

`bridge/foundry/vtt.py` parks canvas operations on a queue and waits for a client in a GM
seat to run them. With no such client every canvas command answers 503, which is
correct and also the exact condition that tempts a bot to start clicking through
the visible UI. So there is a second client that never appears on the desktop:

```bash
node bridge/foundry/gm-client.mjs ensure     # start or reuse a headless Gamemaster client
node bridge/foundry/gm-client.mjs status     # who is up, which world, which scene
node bridge/foundry/gm-client.mjs eval "game.scenes.active.name"   # read world state
node bridge/foundry/gm-client.mjs stop
```

It runs its own headless Chromium (profile `~/.ttrpg_gm/gm-client-profile`,
debugging port 9222), joins through Foundry's own join form, and needs about
fifteen seconds on a cold start before `vtt.py status` reads
`"foundry_client": true`. `--disable-gpu` breaks this: Foundry needs a WebGL
canvas, so the script passes SwiftShader flags.

## Verifying the bridge

`bridge/check.sh` proves all four links in one shot: Foundry reachable → service
account exists → credentials authenticate → the MCP server registers tools. Run
it after any Foundry or Hermes update. A bridge that is "configured" but not
"authenticated" looks identical in `config.yaml`; this is the check that tells
them apart.

## Available Tools

Verified against the vendored `foundryvtt-mcp@1.5.2` + local patch (35 tools:
33 upstream + `delete_journal_entry`).

Read / query:
- `roll_dice` — roll a formula through Foundry's dice engine
- `search_actors`, `get_actor_details` — find and inspect actors
- `search_items` — find items by name/type/rarity
- `search_compendium` — search installed compendium packs (adventure content)
- `search_journals`, `get_journal` — find and read journal entries
  (`get_journal` page text is capped at `FOUNDRY_JOURNAL_TEXT_LIMIT`; the local
  patch of upstream's hard-coded 500, set to 20000 in the profile env)
- `search_world` — one search across all collections
- `get_scene_info`, `get_world_summary`, `get_users`, `get_chat_messages`
- `refresh_world_data` — force a re-fetch after a Foundry restart
- `generate_npc`, `generate_loot` — dnd5e-shaped text generators, no world writes

Write (require `FOUNDRY_WRITE_ENABLED=true` **and** Assistant GM+ permission):
- `update_actor_attributes` — patch `actor.system` fields by dot-path
- `create_actor_item`, `update_actor_item`, `delete_actor_item`
- `create_journal_entry` — GM-only visibility unless `visibility` is passed
- `delete_journal_entry` — delete a journal by id (local patch; upstream ships
  no update and no delete — an edit is delete + recreate)
- `start_combat`, `next_turn`, `end_combat`, `set_initiative`
- `move_token`, `apply_status_effect`

Not usable as documented by upstream:
- `lookup_rule` — stub, returns a templated placeholder, consults no rules source
- `diagnose_errors` — stub, always reports "no errors detected"
- `get_recent_logs`, `search_logs`, `get_system_health`, `get_health_status` —
  require the third-party REST API module, which is **not installed** in this
  world (world.json lists zero modules)

There is **no `create_actor` tool**. Actors are created in Foundry's UI or
imported, then referenced by the bot (see `pipeline/import_foundry.py`).

Hermes prefixes every tool: `mcp_foundry_search_actors`, `mcp_foundry_roll_dice`, …

## Failure modes (verified)

- **A stray `.env` in the server's working directory can kill it.** The server
  calls `dotenv.config()`, which reads `.env` from its *cwd*. This repo's `.env`
  had `LOG_LEVEL=INFO` (uppercase) and the server's schema accepts only
  `debug|info|warn|error` — so launching with the repo as cwd died instantly
  with an opaque `Connection closed`. Fixed twice over: the value is now
  `info`, and `cwd: /Users/chriscoon/ttrpg_gm/bridge` is pinned in the profile
  config so the server never inherits an arbitrary directory. `check.sh` pins
  the same cwd and prints the server's stderr on failure.
- **Foundry down or credentials wrong ⇒ the MCP server exits.** It does not
  start in a degraded state; Hermes ends up with *no* `mcp_foundry_*` tools at
  all. Any GM logic that assumes tools exist must check first.
- **Foundry restart ⇒ stale cache.** Reads are cached and follow live document
  changes, but a restart can leave the cache cold. Call `refresh_world_data()`.
- **Auth is a socket login, not an API key.** The username must exist in the
  *running world*; a user in a different world does nothing.

## Local patch — `bridge/vendor/`

Upstream `foundryvtt-mcp` stops at 33 tools and hard-codes the journal page
text limit at 500 characters. Rather than fork the project, `bridge/vendor/setup.sh`
vendors the pinned npm package and applies a small, auditable delta (it prints
`diff -u` against `dist.pristine/` every run):

1. `get_journal` page text limit comes from `FOUNDRY_JOURNAL_TEXT_LIMIT`
   (default 500, upstream behavior) and pages render readably — bullets, line
   breaks, decoded entities — instead of run-together text.
2. `delete_journal_entry` — the missing delete path (via the core
   `modifyDocument` socket protocol, same as create).

Bump the version → re-run `setup.sh` → `bash bridge/check.sh`. Anything else the
bridge lacks gets patched the same way, not forked wholesale.

```


# bridge/check.sh

```
#!/usr/bin/env bash
# bridge/check.sh — prove the Foundry MCP bridge actually works end to end.
#
# Checks, in order:
#   1. Foundry VTT answers on its HTTP port
#   2. MCP_FOUNDRY_PASSWORD is present in the profile .env
#   3. foundryvtt-mcp starts, authenticates, and registers tools (the real path)
#
# Exit 0 = the GM Bot will see mcp_foundry_* tools. Anything else = it will not.
#
# Usage: bash bridge/check.sh [--list]
#   --list  also print every registered tool name
#
# Proving Hermes itself resolves the password (as opposed to the credential being valid):
#   hermes --profile ttrpg -z "Call the mcp_foundry_get_health_status tool and print its raw output."
# `hermes --profile ttrpg mcp test foundry` proves only that the server starts and registers its
# tools (it prints "✓ Connected" and 32 tools), because auth happens per tool call. Only the tool
# call proves the ${env:MCP_FOUNDRY_PASSWORD} ref resolved from the profile .env; the "not set
# (check ~/.hermes/.env); keeping the literal placeholder" warning is cosmetic noise from config
# loads outside a profile secret scope.

set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ENV_FILE="${HERMES_PROFILE_ENV:-$HOME/.hermes/profiles/ttrpg/.env}"
FOUNDRY_URL="${FOUNDRY_URL:-http://localhost:30000}"
FOUNDRY_USERNAME="${FOUNDRY_USERNAME:-mcp-api}"
MCP_PACKAGE="${MCP_PACKAGE:-foundryvtt-mcp@1.5.2}"

# Run the vendored patched build when it exists (bash bridge/vendor/setup.sh),
# else fall back to the pinned npm package. MCP_CMD overrides both.
if [ -z "${MCP_CMD:-}" ]; then
  if [ -f "$HERE/vendor/foundryvtt-mcp/dist/index.js" ]; then
    MCP_CMD="node $HERE/vendor/foundryvtt-mcp/dist/index.js"
  else
    MCP_CMD="npx -y $MCP_PACKAGE"
  fi
fi
export MCP_CMD
# pages are uncapped by default; only export a cap if the operator set one
[ -n "${FOUNDRY_JOURNAL_TEXT_LIMIT:-}" ] && export FOUNDRY_JOURNAL_TEXT_LIMIT

# npx lives in a few common places depending on how node was installed.
# Availability only — never reorder: ~/.local/bin is the node the profile
# config pins, so it must stay ahead of /opt/homebrew/bin, whose node keg can
# go stale against a bumped Homebrew library (dyld: libsimdjson).
for d in /usr/local/bin /opt/homebrew/bin "$HOME/.local/bin"; do
  [ -d "$d" ] && PATH="$d:$PATH"
done
export PATH

pass() { printf '  \033[32mPASS\033[0m %s\n' "$1"; }
fail() { printf '  \033[31mFAIL\033[0m %s\n' "$1"; }
info() { printf '       %s\n' "$1"; }

echo "Foundry MCP bridge check"
echo "  url:      $FOUNDRY_URL"
echo "  user:     $FOUNDRY_USERNAME"
echo "  env file: $ENV_FILE"
echo "  server:   $MCP_CMD"
echo

# --- 1. Foundry reachable -----------------------------------------------------
code="$(curl -s -o /dev/null -w '%{http_code}' --max-time 8 "$FOUNDRY_URL/" 2>/dev/null || echo 000)"
if [ "$code" = "000" ]; then
  fail "Foundry not reachable at $FOUNDRY_URL"
  info "start it: launchctl kickstart -k gui/$(id -u)/com.hermes.foundryvtt"
  exit 1
fi
pass "Foundry responds (HTTP $code)"

# --- 2. Secret present --------------------------------------------------------
if [ ! -f "$ENV_FILE" ]; then
  fail "profile .env not found: $ENV_FILE"
  exit 1
fi
if ! grep -q '^MCP_FOUNDRY_PASSWORD=.\+' "$ENV_FILE"; then
  fail "MCP_FOUNDRY_PASSWORD missing or empty in $ENV_FILE"
  info "the MCP server will be launched with a literal \${MCP_FOUNDRY_PASSWORD} and auth will fail"
  exit 1
fi
pass "MCP_FOUNDRY_PASSWORD present"

# --- 2b. Journal text limit set (dossiers must not truncate) -------------------
# Pages are uncapped in the vendored build. A cap is opt-in and reported, not
# required.
if grep -q '^FOUNDRY_JOURNAL_TEXT_LIMIT=.\+' "$ENV_FILE"; then
  pass "operator journal cap set ($(grep '^FOUNDRY_JOURNAL_TEXT_LIMIT=' "$ENV_FILE" | cut -d= -f2))"
else
  pass "journal pages uncapped"
fi

# --- 3. Real launch: does the server register tools? --------------------------
FOUNDRY_URL="$FOUNDRY_URL" \
FOUNDRY_USERNAME="$FOUNDRY_USERNAME" \
ENV_FILE="$ENV_FILE" \
BRIDGE_CWD="$HERE" \
python3 - "$@" <<'PY'
import json, os, re, shlex, subprocess, sys, select, tempfile, time

url = os.environ["FOUNDRY_URL"]
bridge_cwd = os.environ["BRIDGE_CWD"]
user = os.environ["FOUNDRY_USERNAME"]
cmd = shlex.split(os.environ["MCP_CMD"])
env_file = os.environ["ENV_FILE"]
show_list = "--list" in sys.argv

pw = None
with open(env_file) as fh:
    for line in fh:
        m = re.match(r"^MCP_FOUNDRY_PASSWORD=(.*)$", line.rstrip("\n"))
        if m:
            pw = m.group(1).strip().strip('"').strip("'")
if not pw:
    print("  FAIL could not read MCP_FOUNDRY_PASSWORD")
    sys.exit(1)

env = dict(os.environ)
env.update({
    "FOUNDRY_URL": url,
    "FOUNDRY_USERNAME": user,
    "FOUNDRY_PASSWORD": pw,
    "FOUNDRY_WRITE_ENABLED": "true",
})

# The server calls dotenv.config(), which reads .env from its *working
# directory*. A stray .env there (e.g. LOG_LEVEL=INFO) kills it at startup
# with an opaque "Connection closed", so pin cwd to the bridge dir --
# exactly what mcp_servers.foundry does in the profile config.
errlog = tempfile.NamedTemporaryFile("w+", prefix="bridge-check-", suffix=".log", delete=False)
err_path = errlog.name
proc = subprocess.Popen(
    cmd,
    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=errlog,
    text=True, bufsize=1, env=env, cwd=bridge_cwd,
)

def dump_stderr():
    """Print the server's own error output -- the actual reason it died."""
    try:
        errlog.flush()
        with open(err_path) as fh:
            lines = [l.rstrip() for l in fh if l.strip()]
    except OSError:
        lines = []
    if lines:
        print("       --- server stderr (last 8) ---")
        for line in lines[-8:]:
            print(f"       {line}")

def send(obj):
    proc.stdin.write(json.dumps(obj) + "\n")
    proc.stdin.flush()

def read_until(pred, timeout=90):
    """Read newline-delimited JSON-RPC until pred(msg) is true or timeout."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        r, _, _ = select.select([proc.stdout], [], [], 1.0)
        if not r:
            if proc.poll() is not None:
                return None
            continue
        line = proc.stdout.readline()
        if not line:
            return None
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            continue
        if pred(msg):
            return msg
    return None

send({"jsonrpc": "2.0", "id": 1, "method": "initialize",
      "params": {"protocolVersion": "2024-11-05", "capabilities": {},
                 "clientInfo": {"name": "bridge-check", "version": "1.0"}}})
init = read_until(lambda m: m.get("id") == 1)
if not init or "result" not in init:
    print("  FAIL MCP server did not complete the initialize handshake")
    print("       it exits immediately when Foundry is unreachable, the")
    print("       credentials are wrong, or its cwd holds a bad .env")
    launcher = os.path.join(bridge_cwd, "..", "scripts", "install-foundry-host.sh")
    try:
        d = subprocess.run(["bash", launcher, "--check"], capture_output=True,
                           text=True, timeout=60)
        print("  ---- Foundry host job ----")
        print(d.stdout.rstrip())
    except Exception as exc:
        print(f"       could not check the Foundry host job: {exc}")
    proc.kill()
    dump_stderr()
    sys.exit(1)

send({"jsonrpc": "2.0", "method": "notifications/initialized"})
send({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
tl = read_until(lambda m: m.get("id") == 2)
if not tl or "result" not in tl:
    proc.kill()
    print("  FAIL no tool list returned")
    dump_stderr()
    sys.exit(1)

tools = [t["name"] for t in tl["result"].get("tools", [])]
if not tools:
    proc.kill()
    print("  FAIL server started but registered zero tools")
    sys.exit(1)

print(f"  PASS bridge live — {len(tools)} tools registered as mcp_foundry_*")
if show_list:
    for name in sorted(tools):
        print(f"       mcp_foundry_{name}")

# --- 4. Is the bridge module enabled in this world? --------------------------
# A module that is not enabled never runs, and every roll that depends on it
# degrades without saying so. The tool is idempotent: it turns the module on
# when it is off, writes nothing when it is already on, and re-reads the world
# setting either way, so this check both proves and repairs the state.
module_ok = False
module_text = ""
if "ensure_module_enabled" in tools:
    send({"jsonrpc": "2.0", "id": 3, "method": "tools/call",
          "params": {"name": "ensure_module_enabled", "arguments": {}}})
    mc = read_until(lambda m: m.get("id") == 3)
    if mc and "result" in mc:
        module_text = " ".join(
            part.get("text", "") for part in mc["result"].get("content", [])
        ).strip()
        module_ok = "— enabled in this world" in module_text
proc.kill()
if module_ok:
    first = module_text.splitlines()[0].replace("**", "").strip()
    print(f"  PASS module enabled in the world — {first}")
    if "Turned on now" in module_text:
        print("       it was off; it is on now (a reload of open clients picks it up)")
else:
    print("  FAIL the bridge module is NOT enabled in this world")
    print("       skill and stat rolls cannot run through the system without it")
    for line in (module_text or "no response from ensure_module_enabled").splitlines():
        print(f"       {line}")
    sys.exit(1)
PY
status=$?

echo
if [ $status -eq 0 ]; then
  echo "Bridge OK — the GM Bot will see Foundry tools."
else
  echo "Bridge DOWN — the GM Bot will have no mcp_foundry_* tools."
fi
exit $status

```

# WHAT TO SAMPLE IN THE REPO

- `adventurekit/` and `playkit/`: the authoring and play engines, and their tests.
- `bot/skills/` plus the ttrpg profile skills: narration, NPC dossiers, pacing, prohibitions, voice, table ops. This is the game-mastering doctrine.
- `campaigns/`: sample one campaign for its structure, not its prose.
- `bridge/vendor/` is a vendored third-party MCP package, ignore it.
