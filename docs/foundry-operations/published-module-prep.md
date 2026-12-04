# Running a published investigation: prep that survives contact

For running a published adventure the way it was written while still giving the
player room. Two layers of prep, four borrowed methods, one reset procedure.

## Layer 1: the outline (session start)

One page. Read it before the first scene of a session so each scene sits inside
the whole. Contents, in this order:

1. **The spine as nodes.** The adventure's major locations and events in the
   order the book assumes, each with: what it is, what it yields, and what
   happens if the player never goes there.
2. **Routes into each node.** Two or three findable ways in. This is where the
   three-clue rule gets applied.
3. **Side nodes.** Recurring NPCs, factions, the press, whoever is moving
   underneath the main line.
4. **The conspiracy's shape.** Bottom to top, each level carrying a clue that
   points upward.
5. **The conclusions the player must be able to reach**, each with its live
   clues. If any has fewer than three routes, add one inside the fiction.
6. **The clock.** Pointer to the dated schedule, not a copy of it.
7. **Open threads**, appended as play creates them.

## Layer 2: the page (every scene)

Before narrating a scene, read that scene's printed page from the module text in
full — not last session's notes, not the outline. Page reads cost a few
thousand tokens; whole-module reads do not scale, and page reads are the thing
that makes it the written adventure rather than a paraphrase. Keep an offline
mirror of the extracted pages for recovery, but read from the world when it is
available.

## The four methods, with credit

- **The Three Clue Rule** (Justin Alexander, thealexandrian.net). For any
  conclusion the players must reach, provide at least three clues. Published
  investigations are routinely thinner than they read; the fix is to add a
  route, never to lower the bar or let one roll gate the story.
- **Node-based design** (same source). Model the adventure as nodes and links,
  not a line of scenes. Every node links to at least two others so the
  investigation cannot dead-end when the players skip one.
- **The conspyramid** (Robin Laws and Ken Hite, *Night's Black Agents*). Build
  the conspiracy in layers, each node carrying a clue pointing up. Climbing it
  is the campaign.
- **The eight steps of the Lazy DM** (Sly Flourish): strong start, potential
  scenes, secrets and clues, fantastic locations, important NPCs, meaningful
  monsters, treasure, session notes. The secrets-and-clues step is the session
  check: if there is nothing to find this session, the session has no engine.

Delta Green handler practice contributes one more, and for these scenarios it
is the load-bearing one: **write the timeline of past and future events first.**
The book's schedule of who does what on which day is what keeps NPCs moving
while the agents are elsewhere, and it is what makes the world feel indifferent
to them.

## Steering without railroading

- Player agency is absolute: never veto an action, never retcon a choice, never
  tell them they have gone the wrong way.
- Steer with pull. Give the written thread a new cost, urgency, or reward; make
  the detour expensive or let it run dry rather than blocking it.
- Use the world's own logic to say no: jurisdiction, warrants, chain of
  custody, weather, a person who refuses. Never the narrator.
- Let a detour yield one true fact before it dead-ends. A dead end that pays
  nothing reads as punishment.
- Keep a written nudge plan per campaign: the two or three likely detours and
  the in-world device for each. Devices ranked by subtlety: a phone call with a
deadline in it, a person who will not cooperate without something, then
  logistics, then the thing they need walking away while they are elsewhere.

## The contract: fidelity checked, flexibility counted

The two failure modes are drift (invention slowly replaces the text) and
rigidity (the text cannot answer the player). They are not balanced at runtime;
they are separated into different surfaces, and the campaign repo's `playkit/`
package implements the split. Design: `docs/playkit-architecture.md`.

Four kinds of object, none of them system-specific:

- **Canon** is declared, not remembered. A scenario is a data file: nodes,
  clues, conclusions, clock ticks, cast. If it is not in the declaration it is
  not canon. Derive it from the pack text, not from memory or a recap.
- **Play state** is recorded: facts learned, nodes visited, things resolved,
  day, clock, log. JSON, cheap to read and write.
- **Intents** are how the engine asks the table for something —
  `activate_scene`, `place_token`, `move_token`, `push_handout`, `roll`,
  `write_stat`. The engine never imports a VTT; Foundry is one backend, a
  notebook or a chat channel is another. This is what keeps the prep
  system-agnostic while the table stays concrete.
- **Bridge** is invented material as a first-class object with a mandatory
  anchor (see rule 12). The helpers refuse an anchor that is not declared
  canon, which is the enforcement that matters: improvisation cannot enter the
  record untethered.

Five fidelity invariants, cheap to check before a session rather than argued
about at one:

1. every reference resolves to something real;
2. every conclusion the player must reach has three routes;
3. no node is stranded (entry point, or something points at it, and reachable);
4. the clock names actors that exist;
5. invented material names its anchor.

Commands: `python3 -m playkit lint <scenario.yaml>` before a session,
`python3 -m playkit brief <scenario.yaml>` at the top of one. The brief reports
open nodes, ticks that have come due, and the **thin conclusions** — the truths
currently short of three live routes, where their existing routes live, and what
a new route may attach to. That list is the invention brief, generated instead
of guessed, and it is the whole thesis: it says when fidelity is at risk and
confines the fix to material that reconnects to the text.

Run the linter on your own declaration the moment you write it. On a first
pass it found two nodes in the author's own scenario with no route in —
nobody could ever reach them — which is exactly the defect a summary-based
campaign never notices until the player is at the table asking for the third
scene.

## When a campaign has to be reset

Symptom: the played campaign cannot be reconciled with the module's clock, cast
or ending, because someone filled the front end with invention.

1. Delete the invented content everywhere it lives — campaign files, world
   journals, actor dossiers — and verify world-side deletions against the
   collection LevelDB, not the bridge cache.
2. Re-extract the module text from the pack and write the campaign files from
   it in one pass: cast, briefing, timeline, ledger, NPC voices.
3. Keep the player character and their bonds; those are campaign, not module.
4. Say plainly what was removed and what survived, and name the cost of the
   reset.
