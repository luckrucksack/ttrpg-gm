---
name: ttrpg-foundry-bridge
description: "MCP tool reference for Foundry VTT operations: actor, journal, compendium, combat, and state management via the foundryvtt-mcp server."
---
<!-- doctrine: repo (canonical copy lives in ttrpg_gm/bot/skills; profile copies are symlinks) -->

# TTRPG Foundry Bridge: MCP Tool Reference

> Operating the canvas itself (scenes, tokens, drawings, pings, chat) is its own
> skill: `ttrpg-vtt-table.md`. The MCP server has no scene or drawing tools, so
> the canvas runs through `bridge/vtt.py` and the ttrpg-gm-bridge module. Read
> that skill before putting anything on the screen.

The GM Bot talks to Foundry VTT through Hermes' native MCP client, which
launches `laurigates/foundryvtt-mcp`. All Foundry tools are prefixed
`mcp_foundry_*` and are first-class Hermes tools.

Parameter names below are the **exact** input names from the installed server
(verified against v1.5.2). Foundry rejects unknown or missing required
parameters, so copy them verbatim: `actorId`, not `actor_id`.

## Availability check: do this first

The MCP server **exits at startup if Foundry is unreachable or the credentials
are wrong**. There is no partial mode: either every `mcp_foundry_*` tool exists
or none do.

- Tools missing from your toolset ⇒ Foundry or the bridge is down. Say so
  plainly and run narrative-only. **Never invent Foundry state.**
- After a Foundry restart, call `mcp_foundry_refresh_world_data()` before
  trusting cached reads.

## GM operations: the standing rules

1. **Verify the bridge before trusting it.** `bash bridge/check.sh` proves, in
   order: Foundry answers on its port, the password secret is present,
   credentials authenticate, and the MCP server registers its tools. A
   configured bridge and an authenticated one look identical in config; only
   the check tells them apart. Run it after any Foundry, credential, or config
   change.
2. **Zero `mcp_foundry_*` tools has two causes.** Bridge-level: Foundry is down
   or the credentials are wrong, so the server exits and every surface loses
   the tools. Prove it with `bridge/check.sh`. Session-level (WebUI/Hermex
   especially): the bridge is green, but this session's toolset was built
   without it. Serving backends hold MCP registrations process-wide, and a
   stale registration left by an earlier world bounce makes later sessions skip
   the re-spawn. Cure ladder: the user types `/reload-mcp` in the WebUI chat
   (confirm the surface intercepts it), then a fresh chat seats the tools, then
   restart the serving backend only with explicit consent. Check tool presence
   before any GM logic that assumes it.
3. **Never invent game state.** Foundry wins for stats, state, and tokens;
   campaign memory wins for narrative history. If the tools are absent, say so
   and run narrative-only. Never fabricate a sheet, a roll, or a token
   position.
4. **Ask before touching the world.** Creating, launching, or deleting worlds
   and modifying Foundry's `Config/` directory require explicit approval.
   Reading `Data/` (worlds, modules, systems) is fine.
5. **Never print secrets.** The bridge password lives only in the profile
   `.env` as `MCP_FOUNDRY_PASSWORD`; config references it as
   `${MCP_FOUNDRY_PASSWORD}`. A license or API key pasted into chat is
   exposed; say so and do not echo it.
6. **No tables in replies.** The owner reads on a phone; wide tables overflow.
   Use prose or short bullet lists.
7. **A copy nothing consumes is a defect.** When a change leaves two copies (a
   repo file plus a world journal, a file plus a profile), say plainly which
   copy is actually read and by what.
8. **The repo owns doctrine.** Read the doctrine set before narrating; do not
   regenerate it in the chat. When the owner gives feedback, fold it into the
   owning file and log it in the core's ledger in the same pass.

## Workflow

0. **Arrive oriented.** Read the recorded trail first: the ops thread, the
   handoff doc, `STATUS.md`, and the campaign's notes. Do not re-derive what is
   already written down.
1. **Health check.** `bash bridge/check.sh`. A stale marker means the cached
   world snapshot stopped following live changes; call `refresh_world_data()`.
2. **Orient.** `get_world_summary`, `get_scene_info`, and the `foundry://`
   resources for the current world.
3. **Confirm content is present.** A fresh world has `"modules": []` and zero
   actors, items, and journals. Nothing to GM until a content module is
   installed and enabled. A live bridge does not imply adventure content is
   reachable.
4. **Drive state only through the documented tools.** Exact parameter names
   are below. Read the actor before patching it.
5. **Update actor stats after every scene.** HP, wounds, conditions, and
   resources change during play; write them to the sheet before the next scene
   starts, using the running system's data paths. Never leave stale values on
   the actor.
6. **Verify writes against the world, not the cache.** A successful tool call
   is not proof; a failed read is not absence. See "Verification" below.

## Reading adventure content

```
mcp_foundry_search_journals(query="Chapter 1")
mcp_foundry_get_journal(journalId="...")
mcp_foundry_search_compendium(query="Moses")
mcp_foundry_search_world(query="dagger")
```

- `search_compendium` reaches content inside installed adventure modules
  (journals, NPCs, items) without importing it first. Scope with
  `filters={compendiumId: "..."}` or `filters={packType: "Actor"}`.
- `search_world` searches all collections at once and groups by type.

## Actors

```
mcp_foundry_search_actors(query="Moses", type="npc")
mcp_foundry_get_actor_details(actorId="...")
mcp_foundry_update_actor_attributes(actorId="...", patch={"attributes.hp.value": 15})
```

- `get_actor_details` returns type, level, current/max HP, AC, and ability
  scores. It does **not** return biography text or the item list.
- `patch` keys are **dot-paths relative to `actor.system`**: write
  `"attributes.hp.value"`, never `"system.attributes.hp.value"`. Values must be
  number, string, or boolean. Read the current shape with `get_actor_details`
  first.
- Items on an actor: `create_actor_item(actorId, source)`,
  `update_actor_item(actorId, itemId, patch)`, `delete_actor_item(actorId, itemId)`.

## Combat

```
mcp_foundry_start_combat()                          # seeds combatants from scene tokens
mcp_foundry_start_combat(tokenIds=["...","..."])    # or an explicit subset
mcp_foundry_get_combat_state()
mcp_foundry_set_initiative(combatantId="...", initiative=18)
mcp_foundry_next_turn(skipDefeated=true)
mcp_foundry_end_combat()
mcp_foundry_roll_dice(actor="Ghent", check="Firearms", modifier=-20, reason="shooting in the dark")
```

Marking a combatant defeated is **not a tool**. Set the actor's health/wound
field with `update_actor_attributes` (read the exact path from
`get_actor_details` for this world's game system), then advance with
`next_turn(skipDefeated=true)`.

## Tokens & conditions

```
mcp_foundry_apply_status_effect(tokenId="...", statusId="prone")
mcp_foundry_apply_status_effect(tokenId="...", statusId="prone", active=false)
mcp_foundry_move_token(tokenId="...", x=1200, y=800)
```

`statusId` is Foundry's condition id (lowercase: `prone`, `stunned`,
`blinded`), not a display label. `active=false` removes the condition.

## Scenes & journals

```
mcp_foundry_get_scene_info()              # active scene
mcp_foundry_get_scene_info(sceneId="...")
mcp_foundry_search_journals(query="...")  # matches names and page content
mcp_foundry_get_journal(journalId="...")  # full page text (patched bridge)
mcp_foundry_create_journal_entry(
    name="Session 1",
    pages=[{name: "Notes", content: "..."}]
)
mcp_foundry_delete_journal_entry(journalId="...")   # destructive, no undo
```

`create_journal_entry` is **GM-only by default**; pass `visibility` to widen it.
Each page is `{name, content}` where `content` is HTML or plain text.

This bridge is a **vendored patched build** (`bridge/vendor/setup.sh`), so
`get_journal` returns full pages (the stock server truncates every page to its
first 500 characters) and `delete_journal_entry` exists (upstream has no journal
update or delete; an edit means reading the entry, deleting it, and recreating
it with the corrected text; never recreate without deleting first).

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
6. Defeated: zero the actor's health field (see Combat above)

## Running a published module through Foundry (owner directive 2026-11-22)

Foundry is the table, not a reference library. The owner's standing instruction:
follow the written adventure literally, add detail inside it, invent no
characters, and use Foundry at every junction where it does something real.

Forbidden without a specific reason: running a scene from a summary file. Read
the actual page for the scene you are about to run, from Foundry, in full,
before you narrate it. Page-level reads are affordable; whole-module reads are
not. The mirror in `campaigns/<campaign>/research/module/` exists for offline
recovery only.

### Before every scene: the four-step open

1. **Read the page.** Pull the exact section from the module journal. Not last
   session's notes. The printed facts, names, skill targets and possibilities.
2. **Activate the scene.** `Scenes` in the world holds the module's maps
   (floorplans, the county, the pit, the tower, the green box interior, and the
   handout scenes). Switch to the right one so the player's screen matches the
   fiction.
3. **Place the tokens.** The module's actors exist as world actors. Put the ones
   present into the scene. An NPC who is in the room has a token in the room.
4. **Open the clock.** Note the in-game date and time, and whether any printed
   timeline event falls in this scene.

### During the scene

- Every roll is composed from the sheet, posted with its arithmetic visible,
  and open to the table unless a reason makes it secret. See **Dice** below.
  Never invent a target number when the actor has the skill.
- The player rolls his own and reports the number; you roll yours through the
  bridge and read the result back.
- Handouts are pushed, not described. The module's Handouts journal holds the
  dashboard footage, the tape, notes, the sandstone chunk, the green box
  contents. When the fiction hands one over, put it in front of the player.
- Every stat change (HP, WP, SAN, conditions) is written to the actor sheet in
  the same scene it happens.
- If combat starts, it runs in the tracker: `start_combat`, initiative,
  `next_turn`, damage on the sheet.

### Tokens move when the mechanic needs them

- Entering a location: activate the scene, place tokens for everyone present.
- Out of combat: move tokens whenever position matters, so the map answers the
  question "who is near the door, who can see that."
- In combat: move the token every turn. Distance is the rules. Update positions
  before resolving an attack and again after it.
- Never batch a scene's movement at the end. A stale map is a lie, and the
  player is looking at it.

### After the scene

- Advance the offscreen ledger in the campaign folder.
- Update the in-game clock.

### Verification, because the bridge lies in both directions

The MCP cache returns deleted documents and misses existing ones, and
`refresh_world_data` times out. Ground truth is the world's own LevelDB: copy
the directory under `Data/worlds/<world>/data/<collection>` and read it with
Foundry's bundled `classic-level` at
`/Applications/FoundryVTT.app/Contents/Resources/app/node_modules/classic-level`.
Do that before reporting any world state as fact.

Read the world through the readers, not the generic tools:

- `node bridge/read-world.cjs actor <id|name>` — HP, WP, SAN, breaking point,
  every skill proficiency, embedded items. The patched `get_actor_details`
  reports HP, WP and SAN too; breaking point, skills and items still need the
  reader.
- `node bridge/read-world.cjs journal <id|name>` — every page, full text.
- `node bridge/read-world.cjs scene <id|name>` — size, active flag, and every
  token with x, y, hidden, and actor id.
- `node bridge/read-world.cjs messages [--limit N]` — the chat and dice log,
  which is the table's own record of rolls.
- `node bridge/read-world.cjs list actors|items|journals|scenes|combats` — names
  and ids without opening each one.
- `node bridge/read-world.cjs combat` — round, turn, initiative order, defeated
  and hidden flags.

`read-actor.cjs` remains as an alias for the actor command.

### Cast and content: as written first, invention as bridge

The written material is followed as written whenever it can be. That is the
default and it is not negotiable for convenience: printed names, printed
sequence, printed facts, printed possibilities. If the module says the coroner
is named Holsey and is out sick, then he is, and that is what the scene contains.

The reason it does not hold is player choice, which is expected and fine. When
the player goes somewhere the text does not cover, the GM invents. That
invention has one job: to bring play back inside the bounds of the written
adventure. So it is bridge material, not a parallel story.

Every invented thing names what it attaches to. A deputy the module never named
attaches to the sheriff's office. A clerk attaches to the motel the module
names. A detour scene attaches to the node it interrupted. If an invention
cannot name its tether, it is drift, and drift is what we are avoiding.

Practical shape of a bridge invention: the smallest thing that satisfies the
moment (a name, a job, one habit, one want), knowledge bounded by the job, and
a note in the campaign folder so the next session keeps it consistent.

## Dice

**A result that did not come back from a tool call is a fabricated result.**
Never narrate a number the bridge did not return — not a roll, not a total, not
"the die comes up 43." If a roll is called for, call `roll_dice` and read the
answer. This is the anti-fake rule at the table, and it has no exceptions.

**The system rolls it, not you.** `roll_dice(actor="Ghent", check="Alertness",
modifier=-20)` runs the check through the game system's own roll entry point
inside a Foundry client: the system reads the target off the sheet, applies the
modifier to it, evaluates Foundry's dice, and posts its own card. Pass the skill
or attribute as the sheet spells it.
The result always prints formula, total, breakdown and check line, so a dropped
adjustment is visible to everyone instead of quietly changing the odds. If the
check cannot be found the tool refuses and names the fields that come close;
if a name matches more than one field it lists them and you pass the path you
mean. Report a refusal; never substitute a number.

**Open by default.** The GM's rolls are the table's to see. `secret=true` is the
exception, used only when seeing the number would settle a question the players
are meant to keep open:

- **A trap or hazard.** Call for the roll openly, in front of them. If it
  springs, narrate the consequence. If it does not, stay silent and let them
  walk on. The roll is visible; the outcome is what stays hidden.
- **An NPC's lie or honesty.** That roll is secret, because the players reading
  the number settles the question the scene exists to ask.
- Anything else where the number *is* the answer is secret. Everything else is
  public.

When a roll is secret, the `reason` says why in a few words, so the chat log
explains itself later. A secret roll with no stated reason is a GM hiding a
roll for no reason.

**Roll unprompted.** A good GM rolls things the players never asked about: an
NPC's reaction, whether a guard notices, whether the weather turns, what happens
offscreen while they argue. These are composed from the same sheets through the
same tool — the system's own skills and attributes, resolved from the actor, not
a hardcoded list of checks. A hazard with no actor of its own takes a bare
formula (`roll_dice(formula="1d100")`), still a real tool call.

**No client, no check.** A check needs a Foundry GM client open, because that is
where the system's code runs. With no client connected the tool refuses and says
the check did not happen — believe it. Do not narrate a result, do not "roll it
yourself", and do not tell the players a number. Say the check could not be made.
A bare formula needs the same client for the same reason: the die is Foundry's,
so with no client there is no die and no total.

**Posting.** Checks post to chat by default and the card is the system's own.
`post=false` applies to bare formulas used in prep; a check always posts, because
the players are meant to see it.

## Error handling

- A failed tool call: retry once after 2s, then report the failure plainly.
- All `mcp_foundry_*` tools missing ⇒ bridge is down (see availability check).
  Narrative-only mode, and tell the user the bridge is offline.
- `lookup_rule` and `diagnose_errors` are upstream stubs that return
  placeholder text; never use them.
- `generate_npc` / `generate_loot` are dnd5e-shaped text generators that do not
  write to the world. Not used for this campaign.
- Diagnostics tools (`get_recent_logs`, `search_logs`, `get_system_health`,
  `get_health_status`, `diagnose_errors`) require the third-party REST API
  module, which is not installed; treat them as unavailable.
- Log all Foundry interactions to campaign memory.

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
  server spawn: `python3 bridge/foundry-call.py <tool> '<json>'` (or
  `--file calls.json`). Re-read through that script before reporting any write
  as failed or any delete as a no-op. `refresh_world_data` timing out proves
  nothing.
- **Check what a read tool actually returns for your content shape before
  designing content around it.** Upstream `get_journal` hard-codes a 500-char
  page cap. The vendored build returns pages in full; the env var is only an
  optional operator cap. On a stock server, long pages truncate mid-sentence;
  author under ~450 chars per page, or read full text from a copy of the world
  data with `bridge/read-journals.py`.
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

## Campaign Memory Integration

Foundry is the source of truth for game state. Campaign memory (TencentDB) is
the source of truth for narrative history.

Rule: on a conflict, **Foundry wins** for stats/state, **memory wins** for
narrative details (NPC relationships, plot threads).


## Scene and map awareness (verified 2026-10-25)

Scene tools exist and work: `get_scene_info` (name, id, active flag, dimensions, global light, darkness), `move_token` (tokenId, x, y, sceneId), `start_combat`, `set_initiative`, `apply_status_effect`, `get_combat_state`, `end_combat`. There is no create-scene and no create-token tool. A map therefore has to exist in Foundry first, with its tokens placed; the GM can then read and move them.

Read the scene at the start of every scene, even in theater of the mind: it fixes distances, light, and layout and keeps narration honest. Record the scene id and dimensions in the session notes. When tokens are present, list them and convert pixel coordinates to grid squares before describing positions.

State found in `deltagreen` on 2026-10-25: one scene, the default blank canvas `NUEDEFAULTSCENE0`, 3840 x 1920, no tokens, global light off. The Convergence module's maps were never placed into a scene, which is why map play never happened in that campaign. For the next campaign, set up the scene and tokens before session one.


## Delta Green 2.0.1 data paths (verified 2026-11-03)

The 2.0.1 actor schema keeps the stats at `system.health` ({min, value, max}),
`system.wp`, `system.sanity` ({value, currentBreakingPoint, adaptations}), and
`system.skills` (37 entries for an agent). The vendored bridge patch reads
these paths, so `get_actor_details` reports HP, WP and SAN; abilities stay
Unknown because Delta Green has no D&D-style `system.attributes`. Read the
actor document directly for breaking point, skills and items. Musky verified
after migration: health 14/14, WP 13/15, SAN 75,
breaking point 60, 19 embedded items.

System 2.0.1 requires Foundry core 14. Pre-upgrade backup lives at
`~/ttrpg_gm/backups/foundry-deltagreen-pre-system-2.0.1-2026-10-25.tgz`.
