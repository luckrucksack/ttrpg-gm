# Who owns the state

Three stores, three jobs, no copies between them. When two of them disagree,
this page says which one is right.

**Foundry's world database owns live game state.** Actor HP, WP and sanity,
token positions, initiative order, the chat and dice log — anything the table
can see and change in the VTT. It is the only copy of what is true right now,
and Foundry writes it itself, whether the change came from a player's sheet, a
macro, or a tool call.

**`worldengine`'s `engine.json` owns the campaign record.** The clock, the event
table, evidence flags, the offscreen ledger: what happens away from the table
and what is queued to happen. It never holds actor stats. The campaign folder
(`campaigns/<campaign>/`) holds the same kind of material in prose — timeline,
GM notes, NPC voices.

**Hermes reads live state through the bridge and writes only through it.** The
`mcp_foundry_*` tools, or `bridge/foundry/foundry-call.py`, which speaks the same
JSON-RPC to the same server, go over Foundry's own socket and update documents
as Foundry documents. For verification, `bridge/foundry/read-world.cjs` opens a copy of
the LevelDB and reports what Foundry actually persisted.

## Why a mirror is a desync trap

A second copy of actor state is wrong the moment anyone touches the sheet, and
that happens constantly: damage in combat, WP spent on a roll, sanity loss, a
player editing their own sheet between sessions. A mirror only stays true if it
observes every write, and no observer sees all of them — a socket hook sees
only writes that pass through that socket, a poll sees only what it asks for,
and a missed write fails silently.

The result is worse than stale. The bot narrates from numbers nobody else can
see, then argues with the sheet when a player corrects it, and there is no way
to tell which copy drifted first. Every sync bug after that is a repair job on
state that should never have existed twice.

The same reasoning rules out driving play from a token-move hook. A token move
is a rendering event, not a decision: players narrate in chat, and the combat
tracker holds the order. Reading `get_chat_messages` and `get_combat_state`
when the turn needs them costs one call and cannot be out of date.

## What follows in practice

- Before narrating a consequence that depends on a number, read it:
  `get_actor_details`, `get_chat_messages`, `get_combat_state`, `get_scene_info`.
- Write a number only with `update_actor_attributes`, whose patch keys are
  dot-paths into `actor.system` (`health.value`, `wp.value`), then read it back.
- The offscreen engine ticks its own clock and ledger. When a scene needs world
  state it asks Foundry at that moment; it caches nothing.
- A journal is campaign record, not game state: it is written through the
  bridge and read back, and the world is the copy that counts.

## Verified

2026-12-05, world `deltagreen`: `health.value` 3 → 2 on an NPC through
`update_actor_attributes`, read back as 2/3 from both `get_actor_details` and
`read-world.cjs` (the latter reading Foundry's LevelDB, not the bridge's
cache), then written back to 3 and confirmed 3/3 from both. The world was left
as found.
