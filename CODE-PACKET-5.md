# Offscreen World Engine

The deterministic half of the AI GM's hidden-timeline simulation, in
`~/ttrpg_gm/worldengine/` (stdlib Python, run as `python3 -m worldengine`). It
owns time, triggers, and bookkeeping. It never invents fiction: the GM authors
events and narrates pay-backs; the engine fires what is due and reports what it
cannot resolve.

The play contract lives in the campaign repo, not here:
`bot/skills/ttrpg-campaign-tools.md` owns the session hooks and the ledger
routine. This skill is for operating the engine and changing its code.

## When to Use

- A session starts, resumes, or breaks a scene in a campaign that has an
  `engine.json`.
- The GM needs world state before narrating: what fired, which ACTIVE actor has
  gone quiet, what the table is owed.
- A hand-written ledger is being imported, or imported actors are being triaged.
- The engine's code, commands, or tests are being extended.

## Standing rules

1. **The engine bookkeeps, the model narrates.** Never put a model call inside
   a tick. Events are authored at scene breaks (and the moment the player
   leaves an NPC); convergence is narrated once when it lands. Cost stays O(1)
   per break instead of O(events).
2. **Fiction time only.** `tick --by/--to` moves the clock; nothing reads the
   system clock. Do not add cron ticks, background daemons, or "while you were
   away" advancement: a week away must not age an operation a week. Rationale
   and the rejected alternatives are in `references/engine-design.md`.
3. **The ledger is a mirror.** `campaigns/<id>/offscreen-ledger.md` is appended
   from the tick block and never regenerated. `engine.json` is the state; the
   markdown is the story. Regenerating it destroys prose nobody can re-derive.
4. **Never guess state.** Imported actors stay `UNREVIEWED` until a human
   assigns ACTIVE / WAITING-ON / STILLED-BY / DONE. The engine reports
   unreviewed actors; it does not invent a flag or a next action.
5. **Owed beats are explicit and they close.** `--owed` at event creation,
   `converge pay|drop` when the table meets it. A campaign cannot wrap while an
   owed beat or a queued event is open.
6. **A command is not landed until doctrine carries it.** Add the shape to
   `bot/skills/ttrpg-campaign-tools.md` and refresh STATUS and CHANGELOG in the
   same pass (repo AGENTS rule). The GM instance reads doctrine; a command that
   exists only in `--help` is invisible at the table.
7. **NPC memory is authored, not perceived.** The GM does not know what an NPC
   experienced unless the GM writes it. So experience is recorded explicitly at
   the point of authorship: `event add` auto-records a *direct* experience for
   its actor when the event fires, and a `reaction` records a *hearsay*
   experience when its flag trips. Nothing reads the played scene and infers
   what a bystander saw — that would need a second model pass per break and
   would invent perception the GM never wrote. `status --npc-memory` surfaces
   the recent experiences of ACTIVE actors back into the opener. Design and the
   rejected "autonomous cognition" alternative: `references/npc-experience-layer.md`.
8. **Location memory is the same experience log indexed by place.** Every
experience an actor records also updates that actor's `where` location card
(`campaigns/<id>/location_cards.jsonl`), so returning to a place auto-surfaces
what happened there — `status --location "<place>"`. Cards are seeded from the
adventure's location list at prep (`location prep`), then grown by play. The
memory is not a separate thing the GM must remember to save: authoring the
event *is* saving it. Design and the ledger relationship:
`references/npc-experience-layer.md`.
7. **A scheduled reminder reports; a live go-ahead executes.** When a cron
   check reports the build unstarted, it reports and stops. A reply of "Do it"
   or "Make it so" supersedes that run's read-only constraint, and the build
   proceeds end to end.

## Where things live

- `worldengine/` and `tests/` are tracked code.
- `campaigns/<id>/engine.json` is campaign state and is deliberately untracked
  (`.gitignore` excludes `campaigns/*`). Never expect it in git.
- `campaigns/<id>/offscreen-ledger.md` is the human narrative, untracked too.

## Session procedure

Before the opener:

```
cd ~/ttrpg_gm
python3 -m worldengine status <campaign>
```

`status` is advance-on-read: it fires anything that came due since the last
break. Read the freeze audit and the convergence queue before narrating, then
carry them into the opener.

At each scene break:

1. `flag set` one flag per thing the player learned or saw.
2. `tick <campaign> --by 2h --label "Day 4, dusk" --note "one line" --append-ledger`.
3. Resolve every actor the freeze audit names, now: give it a move, or set
   `STILLED-BY(<cause>)` / `DONE` with a named detail.
4. `converge pay|drop` what the scene just paid; `event add --owed` what it owes.

At campaign end: run `wrapup <campaign> --strict` until it exits 0.

## Commands that matter

```
status   <campaign> [--json] [--npc-memory [--memory-limit N]] [--location "<place>"]
tick     <campaign> --by 2h | --to ISO  [--label L] [--note N] [--append-ledger] [--md]
actor    add|set|list <campaign> ...
actor    reaction <campaign> NAME --on-flag F --does "..." [--after 30m] [--owed]
event    add <campaign> --actor A (--at ISO | --when-flag F) --text "..." [--owed] [--create]
flag     set <campaign> F [--note "..."] [--false]
converge add|list|pay|drop <campaign> ...
experience add <campaign> NPC --summary "..." [--type direct|hearsay] [--consequence low|medium|high]
experience list <campaign> NPC [--limit N]
location prep <campaign> "Place A" "Place B" ... [--from-file PATH]
location show <campaign> "<place>"
wrapup   <campaign> [--strict] [--json]
migrate  <campaign> --from campaigns/<campaign>/offscreen-ledger.md [--clock ISO]
```

`status --npc-memory` appends each ACTIVE / WAITING-ON actor's most recent
experiences (default 3) to the snapshot; `experience list` reads the raw log for
one NPC. The log is append-only JSONL at `campaigns/<id>/experiences.jsonl`.
`status --location "<place>"` appends that place's card (its recent events) to
the snapshot; `location show` reads one card, `location prep` seeds empty cards
for the adventure's locations so a card exists before first visit. Cards live at
`campaigns/<id>/location_cards.jsonl`, one per place, grown automatically from
the experiences authored at that place.

A reaction is a standing rule imported from a dossier ("hears X, does Z after
D"). Setting the flag schedules the event; the rule fires once. Use `--owed`
when the consequence is something the table must eventually see.

## Extending the engine

- Modules: `clock.py` (durations, ISO, no wall time), `store.py` (schema,
  atomic save, actor factory), `engine.py` (conditions, evaluate, tick, freeze,
  convergence, rendering), `migrate.py`, `cli.py`. Tests live in
  `tests/test_worldengine.py`; run `python3 -m unittest discover -s tests`.
- Bump `SCHEMA_VERSION` when the state shape changes and handle the old version
  in `Store.load`; otherwise live campaigns fail with an error and no path.
- Every read command calls `evaluate()` first. Keep that invariant: a reader
  that skips it shows a world that has not moved.
- CLI depth stays at one subcommand (`actor set`, `event add`), never two, so
  an invocation is guessable from `--help` without reading source.
- Tests use temp directories and never touch `campaigns/`. Keep real campaign
  data out of the suite; a test that needs a campaign copies a fixture string.

## Pitfalls

- **Stamp new actors with the current scene-break counter.** Idle time is
  `scene_breaks - last_tick_break`, so an actor created mid-campaign with a
  zero counter reads as frozen forever. Create through
  `Store.actor(create=True)`, which stamps it.
- **Gate prose imports on entity shape.** A colon-headed bullet is not
  automatically an actor: "Their network moved within the hour: ..." parses as
  a character unless the candidate is title-case, an acronym, or a known name.
  Fake actors persist, pollute the audit, and read as sloppy bookkeeping.
- **One person, several seeds.** "Sheriff Dan Oakley" and "Oakley" stay
  separate records until triage merges them. Report the duplicates; never
  auto-merge by surname.
- **A fired event already ticks its actor and clears WAITING-ON.** Do not model
  "the wait ended" as a second update. Set `apply.state` only when the outcome
  is something other than ACTIVE.
- **Wrap-up readiness includes queued events.** Closed actors and paid debts can
  still leave scheduled events that would fire for nobody. Cancel them, or the
  close is false.
- **`clock set` is the deliberate correction path; `tick` must not rewind.**
  Keep the split. Replaying history is not a scene break.

## References

- `references/engine-design.md` — why the split is deterministic, the patterns
  behind it, the cost model per break, known v1 simplifications, and the
  rejected alternatives.
- `references/ledger-migration.md` — importing a hand-written ledger: the parse
  rules, the entity-shape gate, verification counts, and the triage pass.
- `references/npc-experience-layer.md` — the authored-memory layer: the NPC
experience log (two auto-record triggers, the loop that records and surfaces
it), the location-card view indexed by place, how cards seed at prep and feed
the ledger, and the rejected "autonomous cognition" alternative.

```


# bot/skills/references/session-flow.md

```
# Worked session flows

Two worked call sequences. These are examples of the standing rules in the
SKILL.md body, not replacements for them.

## Session flow

### Player says "I go see the blacksmith"

1. `mcp_foundry_search_actors(query="blacksmith")` to find the NPC
2. `mcp_foundry_get_actor_details(actorId)` for current stats and state
3. Check campaign memory (TencentDB) for prior interactions
4. Narrate the scene and NPC dialogue via the narrator skill
5. Significant NPC ⇒ look the sheet up (`mcp_foundry_search_journals` → `mcp_foundry_get_journal` on the NPC's dossier journal) and voice them from it

### Combat starts

1. `mcp_foundry_start_combat()` (seeds combatants from the scene)
2. `mcp_foundry_roll_dice(formula=...)` for initiative, then
   `set_initiative(combatantId, initiative)`
3. Narrate the opening
4. Each turn: `get_combat_state()` → tactics → `next_turn(skipDefeated=true)`
5. Damage/conditions: `update_actor_attributes` and
   `apply_status_effect(tokenId, statusId)`
6. Defeated: zero the actor's health field (see `mcp-tools-combat.md`)

```


# bot/skills/references/table-craft.md

```
# Table craft: combat, creatures, stalls, and pressure

Topic depth for `ttrpg-campaign-tools`; the always-on rules stay in the skill body. The table habits that make the mechanics feel like a game.

## Table craft: combat, creatures, stalls, and pressure (owner directives 2026-11-07 to 2026-11-22)

These are the table habits that make the mechanics feel like a game instead of
a narration with dice attached. They generalize across systems; use the running
system's equivalents for initiative, reactions, armor, and skills.

- **Teach the first combat before it starts.** When the campaign's first real
  fight is about to begin, teach the round structure in plain table talk before
  the player commits: initiative order, what one turn can do, how reactions and
  defensive options work, and the order armor and damage resolve. Use the
  running system's action economy. The player should be making a tactical choice,
  not guessing what the numbers mean.
- **Put the board on the page.** Combatants in initiative order, current values
  visible, arithmetic shown, GM dice open with the skill and target stated. Plan
  a round's rolls in one batch, then narrate the results. Leave the player's
  reaction decision as the stopping point.
- **Honor a retcon into real combat.** If the player asks to rewind a fight that
  was narrated abstractly and play it turn by turn, do it: rewind, put the tokens
  on the board, and run it properly. The table's fun outranks the sunk narration.
- **Describe a creature fully on first sight.** The first encounter gets a real
  in-fiction description: what it looks like, how it moves, what it does to the
  room. Keep game terms out of the prose; the statblock is for the table, the
  image is for the player. Later sightings can be shorthand.
- **Stall protocol.** When the player stalls and asks the GM to continue their
  notebook, write numbered notes in the player's voice: real clues buried among
  peripheral facts and open questions, never the solution. End on diegetic
  imminence and hand the choice back.
- **Pin weapon models to the sheet.** When the player asks what model a weapon
  is, choose a real-world model consistent with the sheet's stats, record it in
  the sheet mirror, and keep it consistent. The model is characterization and
  logistics, not a stat change.
- **NPCs under pressure give up the story.** A successful intimidation or
  interrogation check gets the information plainly in dialogue. The mystery
  lives in finding the facts and in what the facts cost, not in withholding them
  after a success.
- **Roll the contest when an NPC lies or hides something.** Do it proactively,
  at the moment the player asks a question the NPC would rather not answer.
  Use the NPC's own sheet value for the opposed roll, name the skill and the
  target, and let the result shape what the player sees. Do not narrate a
  "tell" as a substitute for the mechanic.
- **Chargen uses real dice.** Character creation rolls come from a real random
  number generator, not a chosen array or a narrative fit. Use the system's own
  character creator when it exists, and record the rolls. The same goes for
  every GM-side roll: real RNG, shown openly.
- **Keep the sheet current.** HP, wounds, conditions, resources, and any other
  value that changes in play get written to the actor sheet in the scene where
  they change, before the next scene starts. The player checks; stale values are
  a lie.

```


# bot/skills/references/pitfalls.md

```
# Pitfalls that cost time

Operational failures, each with the fix. Read this when the bridge misbehaves,
not before every call.

## Pitfalls that cost time

- **A stray `.env` in the server's working directory kills it at startup** with
  an opaque "Connection closed." The server's `dotenv.config()` reads `.env`
  from its cwd. Pin the cwd and keep its values valid.
- **Pin the bridge package version** and copy parameter names verbatim from the
  installed server; a float-up to latest can rename parameters silently.
- **Diagnostics and compendium search return nothing without the local REST API
  module** plus `FOUNDRY_API_KEY`. That is a provisioning gap, not a broken
  tool. Install recipe in `docs/foundry-operations/mcp-bridge.md`.
- **A purchased module's license key is redeemed outside the world** and cannot
  be used through the bridge. See `docs/foundry-operations/content-provisioning.md`.
- **Adventure packs with `locked: true` block `importAll()` silently.** The
  pack returns empty success and writes zero documents; only the Adventure
  folder shell appears. Unlock first (ownership dialog or the Compendium
  context menu), then import. The `pack.locked = false` assignment is in-memory
  only and does not persist.
- **Before diagnosing a bridge or seat failure, clear defunct `foundryvtt-mcp`
  leaves** (`pgrep -fl foundryvtt-mcp`, then sweep ppid-1 strays). Lingering
  strays read as active connections and mislead.
- **Never coach or adjudicate rules from memory.** The installed system is
  greppable ground truth: `lang/en.json` holds skill tooltips, and
  `module/roll/roll.js` defines crit and fumble behavior. Check before stating
  odds.
- **The bridge's cached snapshot lies in BOTH directions.** A successful write
  is not proof; a failed read is not absence. Observed: `create_journal_entry`
  returned an ID, `get_journal` on that ID said "not found," and three deletes
  returned success while the entries still read back intact. Every one was the
  stale cache; the writes had all applied. Ground truth comes from a fresh
  server spawn: `python3 bridge/foundry/foundry-call.py <tool> '<json>'` (or
  `--file calls.json`). Re-read through that script before reporting any write
  as failed or any delete as a no-op. `refresh_world_data` timing out proves
  nothing.
- **Check what a read tool actually returns for your content shape before
  designing content around it.** Upstream `get_journal` hard-codes a 500-char
  page cap. The vendored build returns pages in full; the env var is only an
  optional operator cap. On a stock server, long pages truncate mid-sentence;
  author under ~450 chars per page, or read full text from a copy of the world
  data with `bridge/foundry/read-journals.py`.
- **The printed module is the only authority for module canon; secondary
  sources garble names.** Actual-play episodes, recaps and reviews mishear
  proper nouns constantly. Derive cast, dating and structure from the pack
  text, not from a podcast, a video, or your own earlier notes.
- **Run a published adventure from its own text, or expect to reset it.**
  Filling a published module's front end with invented NPCs and a parallel plot
  because the printed opening felt slow is the expensive mistake: the invention
  reads fine in play and then cannot be reconciled with the module's clock,
  cast, or ending. Read the module's pages before scene one, write prep notes
  from them, and mark homebrew as gap-filler in the campaign notes.
- **Campaign content is gitignored by design; doctrine is what gets tracked.**
  `campaigns/*` is excluded in the repo. A clean `git status` right after
  "committing" campaign files means they were never staged, not that they went
  up. Check with `git ls-files <path>` or `git check-ignore -v <path>`, and say
  plainly which copy is durable when a change spans both trees.
- **A hard limit or a missing tool in the bridge is patchable.** Patch the tool,
  don't reshape the content around it. The vendored build
  (`bridge/vendor/setup.sh`) regenerates from the pinned npm package and prints
  the delta; the journal page cap and the missing journal delete were both
  fixed there. Read the installed `dist/` source first to confirm the limit is
  real, then extend `setup.sh`. Recipe:
  `docs/foundry-operations/vendored-patch.md`.
- **Retiring a subsystem means grepping the world's content too.** Repo files,
  docs, and doctrine get cleaned first; journal pages, actor bios, and other
  in-world documents are forgotten and keep referring to machinery that no
  longer exists. Grep every artifact class that can reference it
  (`search_journals` matches page content), and plan the content pass as
  delete plus recreate per entry.
- **Driving the Foundry UI in the browser:** join with the passwordless GM
  seat. The page's own JS objects (`game`, `ui`) are not reachable from the
  browser tool's page evaluation; drive the DOM instead (for example
  `document.querySelector('#sidebar-tabs [data-tab="journal"]').click()`). If
  the canvas renders blank (WebGL unavailable), journals, sheets, directories,
  and forms still work via the DOM; do not burn time chasing map visuals.
- **Verify every new doctrine file actually loads as a skill.** Files in
  `bot/skills/` load by name. An unquoted colon in the frontmatter
  `description` breaks the YAML parse, and the fallback parser then misreads
  `platforms`. Quote scalars containing colons; after adding, renaming, or
  editing any file there, check `skill_view(name)` returns
  `readiness_status: available`. The CLI `hermes skills list` does not
  enumerate these external files; loading by name is the check.
- **Adding a doctrine file is a sweep, not a single write.** The set is
  enumerated by hand in `README.md`, `bot/README.md`, `docs/index.md`,
  `STATUS.md`, and the current architecture doc; refresh them all in the same
  pass, or stale rosters linger.

```


# bot/skills/references/big-five-voice-cards.md

```
# Voice cards on the Big Five

The reference behind the per-character voice cards in `ttrpg-dialogue-craft.md`.
Read it when you are scoring a new character or revising an old one. The card
itself is short; this is where the detail lives.

## Why this exists

The failure it targets is the safe middle of the genre. A cast where everybody is
competent, clipped, and matter-of-fact is one person wearing different jobs, and
the reason it happens is that the same two or three traits get reached for every
time: low agreeableness for the hard professional, high conscientiousness for the
competent one, high neuroticism for whoever is cracking. The five axes make the
tendency visible and give you somewhere else to go.

## The five axes

Score 1 to 5. Three is the ordinary middle, and it is a real score: most people
are middling on most things, and a card with five 3s is a character the module
gave you nothing to score from.

- **Openness (O)** — appetite for the unfamiliar, in ideas, aesthetics and
  experience. 1: prefers what already works and what he already knows. 5: is
  drawn to the strange and the untried, and is bored by the ordinary.
- **Conscientiousness (C)** — order, follow-through, and planning against
  impulse. 1: starts things and leaves them. 5: finishes, keeps the record, and
  arrives early with the paperwork done.
- **Extraversion (E)** — reward from other people: warmth, talk, company,
  assertiveness. 1: a room costs him something. 5: a room gives him something.
- **Agreeableness (A)** — how much other people's interests weigh against his
  own. 1: competitive, sceptical, blunt. 5: accommodating, trusting, and slow to
  see a reason to fight.
- **Neuroticism (N)** — reactivity to threat and stress. 1: hard to unsettle,
  slow to worry. 5: the alarm is always on and it is always looking for a reason.

## The facets, and why they matter more than the axis

Each axis is six narrower facets, and the facets disagree inside a person. That
disagreement is where a character stops being a type, so score the axis first and
then name the two or three facets that pull against it. This is the public-domain
IPIP-NEO facet set (Johnson 2014, `ipip.ori.org`), which follows Costa and
McCrae's NEO-PI-R structure. NEO-PI-R's name is in brackets where it differs.

- **O** — Imagination, Artistic Interests, Emotionality [Feelings], Adventurousness [Actions], Intellect [Ideas], Liberalism [Values]
- **C** — Self-Efficacy [Competence], Orderliness [Order], Dutifulness, Achievement-Striving, Self-Discipline, Cautiousness [Deliberation]
- **E** — Friendliness [Warmth], Gregariousness, Assertiveness, Activity Level, Excitement-Seeking, Cheerfulness [Positive Emotions]
- **A** — Trust, Morality [Straightforwardness], Altruism, Cooperation [Compliance], Modesty, Sympathy [Tender-Mindedness]
- **N** — Anxiety, Anger [Angry Hostility], Depression, Self-Consciousness, Immoderation [Impulsiveness], Vulnerability

The two combinations that come up most and are worth looking for:

- **O high with C high** is the rigorous person drawn to strange ideas, and it
  reads very differently from the stock dreamer (O high, C low).
- **A low with C high** is fair and abrasive, and it is not a villain. The
  competence is real, the sympathy is missing, and the person is often right.

Other pairs that break the stock cluster: A high with O low is kind, incurious,
and often complicit; A high with N low is the saint unless something else is
wrong with him; E high with A low is the room-winner nobody trusts; N high with
C high is the person who suffers and still delivers.

## Scoring from the printed text

Every score needs a line of evidence, and the evidence is a fragment of what the
adventure actually prints, with where it came from. If the module does not print
it, the score is a guess and does not go on the card. A score with no evidence
line fails validation.

The module prints behaviour, not psychology. Score the behaviour:

- What the person is employed to do, and what they do past the point it works.
- What the module says they are bad at, or that a job is beyond them.
- What they want that is not their job.
- What they do when the thing they want is threatened.
- Who they choose to protect, and who they spend.

Ages, titles and statblocks are not evidence on their own. A 58-year-old retired
federal agent is not conscientiousness 5 until the text shows him keeping
something.

## What the numbers are for

Three uses, and no others.

1. **Predicting a reaction.** Given a new event, the card says what this person
   would credibly do next, which is the question a scene actually asks. Score it,
   then work out how it plays out in this specific person.
2. **Keeping a person consistent** across sessions without re-reading the module.
3. **Showing the pattern in the cast.** The tally across the cards says which
   axes you have been leaning on, so "don't stick to the same two or three" is
   something you can see.

## What the numbers are not

- **Not a type.** Five axes with five values are 3,125 combinations. Collapsing
  them into a handful of labels (the brooding loner, the mean girl, the company
  man) throws away the only thing the model was for.
- **Not a licence to narrate the score.** "He was high in openness" is a
  prohibition, not a shorthand. The card is for the writer; the reader gets the
  choice, the line of speech, or the action.
- **Not a fence.** The numbers inform the writing and never hem it in. A 2
  extraversion does not forbid the one scene where the character talks for two
  minutes. If a scene needs the person to act off the card, write the scene and
  note the shift.
- **Not fixed.** A card records where the person is now, and which axis is most
  likely to move under pressure. Emotional events move traits; write the move
  when the story causes it.
- **Not the character.** The dossier in the world is where the depth lives. The
  card is a delivery instrument for voice, and a card that tries to be a dossier
  is a card nobody reads at the table.

## The card

Fifteen seconds, read standing up. Anything longer does not get read before a
scene, and an unread card is the same as no card.

```
## Dr. Brent McCaslan
C5 O4 E2 A3 N4   ·  lean C  ·  facets O4 high / O6 low
- O 4 — reads the equipment before the people, asks what a thing does
- C 5 — arrives with the procedure already written, and follows it past the point it stops working
- E 2 — answers in the order asked, then stops talking
- A 3 — courteous by default, and it costs him nothing
- N 4 — his hands are the tell; he checks a thing twice
tell: what he does with his hands once he has decided something he has not said
evidence: "he is a man who reads the manual" — <file, printed heading>
```

- **The axis line** carries the scores in fixed order, O C E A N, so two cards can
  be compared at a glance.
- **lean** names the one axis doing the work for this person. It is a judgement,
  not arithmetic, and it is what the tally counts.
- **facets** names the two or three that disagree with the axis, with the
  direction.
- **in the room** is one short clause per axis, written as behaviour. This is the
  part that gets used during the scene.
- **tell** is the single observable that carries the person when you have no time
  to think.
- **evidence** is the printed fragment and where it came from.

## Variation, and how the tool enforces it

The lean axis is the thing that drifts. A run of characters who all lean on C, or
all lean on low A, is the failure the owner named, and it is invisible from
inside a single card. So the tool tallies the leans across the cast and flags it
when the last several characters share an axis, or when one axis is the lean for
more than half the cast.

The fix when it fires is not to invert the score. It is to go back to the printed
text and find the thing you skipped because it did not fit the person you had
already started writing.

```


# INVENTORY

```
adventurekit/runner.py
adventurekit/systems.py
adventurekit/enrich.py
adventurekit/tests/test_ir.py
adventurekit/tests/__init__.py
adventurekit/tests/__pycache__/test_ir.cpython-314-pytest-9.2.0.pyc
adventurekit/tests/__pycache__/test_pipeline.cpython-314-pytest-9.2.0.pyc
adventurekit/tests/__pycache__/test_ir.cpython-315.pyc
adventurekit/tests/__pycache__/test_ir.cpython-314.pyc
adventurekit/tests/__pycache__/test_ir.cpython-312-pytest-9.2.0.pyc
adventurekit/tests/__pycache__/test_pipeline.cpython-315.pyc
adventurekit/tests/__pycache__/test_pipeline.cpython-312-pytest-9.2.0.pyc
adventurekit/tests/__pycache__/test_pipeline.cpython-314.pyc
adventurekit/tests/__pycache__/__init__.cpython-314.pyc
adventurekit/tests/__pycache__/__init__.cpython-315.pyc
adventurekit/tests/__pycache__/__init__.cpython-312.pyc
adventurekit/tests/read-pack.mjs
adventurekit/tests/test_pipeline.py
adventurekit/render/__init__.py
adventurekit/render/__pycache__/base.cpython-314.pyc
adventurekit/render/__pycache__/base.cpython-315.pyc
adventurekit/render/__pycache__/base.cpython-312.pyc
adventurekit/render/__pycache__/foundry.cpython-312.pyc
adventurekit/render/__pycache__/cozyvtt.cpython-315.pyc
adventurekit/render/__pycache__/cozyvtt.cpython-314.pyc
adventurekit/render/__pycache__/foundry.cpython-315.pyc
adventurekit/render/__pycache__/foundry.cpython-314.pyc
adventurekit/render/__pycache__/cozyvtt.cpython-312.pyc
adventurekit/render/__pycache__/__init__.cpython-314.pyc
adventurekit/render/__pycache__/__init__.cpython-315.pyc
adventurekit/render/__pycache__/__init__.cpython-312.pyc
adventurekit/render/cozyvtt.py
adventurekit/render/foundry.py
adventurekit/render/base.py
adventurekit/render/pack-leveldb.mjs
adventurekit/__init__.py
adventurekit/llm.py
adventurekit/__pycache__/ir.cpython-315.pyc
adventurekit/__pycache__/ir.cpython-314.pyc
adventurekit/__pycache__/ir.cpython-312.pyc
---
     670 bot/skills/ttrpg-campaign-tools.md
     162 bot/skills/ttrpg-cozyvtt-bridge.md
     184 bot/skills/ttrpg-dialogue-craft.md
     257 bot/skills/ttrpg-foundry-bridge.md
     347 bot/skills/ttrpg-narrator.md
     104 bot/skills/ttrpg-owner-directives.md
     159 bot/skills/ttrpg-prep.md
     219 bot/skills/ttrpg-prohibitions.md
     211 bot/skills/ttrpg-screen-ops.md
     156 bot/skills/ttrpg-voice-directive.md
     175 bot/skills/ttrpg-vtt-table.md
    7483 total
```


# CAMPAIGN SHAPE (names and sizes only)

```
README.md
_inbox
active
delta-green-convergence
dying_earth
eberron
extremophilia
extremophilia2
test-cozyvtt-campaign
4.0K	campaigns/README.md
  0B	campaigns/_inbox
4.0K	campaigns/active
100K	campaigns/delta-green-convergence
172M	campaigns/dying_earth
6.1M	campaigns/eberron
300K	campaigns/extremophilia
5.6M	campaigns/extremophilia2
 48K	campaigns/test-cozyvtt-campaign
```
