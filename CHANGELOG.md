# CHANGELOG

**2026-12-22 (ir): merge no longer drops a record for a shared id.**
`merge()` keyed its working set by record id alone, so two records in
different collections sharing an id made the second replace the first
silently: an NPC and an item with the same id lost the NPC. The key is now
collection plus id, both records survive, and `validate` still flags the
id collision. `test_same_id_in_two_collections_keeps_both_records` pins
it: the old code returned 0 NPCs and 1 item.

**2026-12-21 (scripts): one pattern per kind.** Two python entry styles ran side
by side. `scripts/voice-cards.py` parsed a positional command and dispatched
through a chain of `if`s, `scripts/module-pack.py` built an ordinary parser, and
the packages were split between `sys.exit(main())` and `raise SystemExit(main())`.
One pattern now, the one `adventurekit`, `playkit` and `worldengine` already use:
argparse with subcommands, `main() -> int`, `raise SystemExit(main())`. Every
subcommand has its own `--help`, and `stage` with no name is a usage error rather
than a hand-written message. `playkit/__main__.py`, `evals/record.py`,
`evals/score.py` and `bridge/foundry/foundry-call.py` moved to the same line.

- `scripts/setup.sh` deleted. It was five lines that `exec`d `install.sh` and
  said so in its own header; `scripts/install.sh` is the installer. Nothing
  referenced it.

**2026-12-21 (top level): one way in.** The top level held eleven markdown files,
six of them a whole repository pasted into markdown for a reviewer with no shell
access. `README.md` is the way in now; the rest moved or went.

- `START-HERE.md` -> `docs/ops/session-start.md`, the session boot file.
- `STATUS.md` -> `docs/status.md`, what is live right now.
- `REVIEW-BRIEF.md` -> `docs/reviews/brief-2026-12-21.md`.
- `REVIEW-PACKET.md` -> `docs/reviews/packet-2026-12-21.md`.
- `CODE-PACKET.md` and `CODE-PACKET-1.md` through `CODE-PACKET-5.md` deleted,
  411KB. They inlined the source for a reviewer with no shell; the packet above
  replaced them and covers more, the repository is public, and git history keeps
  every byte. Nothing referenced them.

Every reference in `docs/`, `bot/skills/` and `bridge/README.md` was updated to
the new paths, and `docs/status.md` is in the published navigation.

Chronological project history, newest first. Formerly the status file. For the
current state, see `docs/status.md`.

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
