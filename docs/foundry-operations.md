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
