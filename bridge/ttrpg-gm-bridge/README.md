# TTRPG GM Bridge — Foundry module

A Foundry VTT module that tells a local receiver what the players did, and that
runs dice checks on the GM's behalf through the game system's own roll code. It
never mirrors state and never updates the campaign record: Foundry stays the only
authority.

```
player client (Foundry)          bridge/foundry/events.py            GM (agent)
  module.js  ──POST /events──►  campaigns/active/events.jsonl  ──read──►
```

## Authority

Foundry owns game state. This module only reports that something happened, and
the GM **must re-read authoritative state through the MCP bridge** before acting
on any event. An event is a hint that a player did something — never a value to
act on directly. A token-move event does not tell the GM where the token is now;
it tells the GM to look.

## Emitter placement

The module loads on **every** client and forwards only events where the acting
user is a player (`role` PLAYER or TRUSTED). GM and assistant-GM actions are
dropped:

- the GM's own writes are already known, and echoing them back would double
  every action;
- the MCP bridge connects as an assistant-GM account (`mcp-api`, role 3), so its
  writes are excluded by the same rule and never loop back as player events.

Because the filter is on the *acting user* rather than on "is this a GM client",
player actions reach the GM even when no GM tab is open. A module that only ran
on the GM client would see nothing at all while the GM was away.

### Events

| type | source | id |
| --- | --- | --- |
| `chat` | `createChatMessage`, not a roll | `chat:<messageId>` |
| `roll` | `createChatMessage` with rolls | `chat:<messageId>` |
| `combat-turn` | `combatTurnChange` | `turn:<combatId>:<round>:<turn>` |
| `token-move` | `updateToken` (x/y), coalesced 400 ms | `move:<tokenId>:<x>:<y>:<5 s bucket>` |

Ids are stable across clients, so several connected clients reporting the same
turn or the same drop collapse to one line in the log. Chat events carry the
message id Foundry already assigned.

`combatTurnChange` has no acting user, so a turn is attributed to the
combatant's owning player when the sheet's ownership says who that is, else to
the reporting client's user.

### Delivery

The receiver can be down indefinitely. Events queue in memory and in
`localStorage` (bounded at 500, oldest dropped first with a counter), and are
retried with exponential backoff (1 s → 30 s). Nothing is silently lost; the
queue survives a page reload.

## Install

1. Symlink into the data directory (or copy):

   ```sh
   ln -s ~/ttrpg_gm/bridge/ttrpg-gm-bridge \
         "$HOME/Library/Application Support/FoundryVTT/Data/modules/ttrpg-gm-bridge"
   ```

2. The receiver runs as a launchd agent — it starts at login, restarts itself if
   it dies, and needs nothing from you at the table:

   ```sh
   cp deploy/com.hermes.ttrpg-events.plist ~/Library/LaunchAgents/
   launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.hermes.ttrpg-events.plist
   curl -s http://127.0.0.1:8765/health      # {"ok": true, ...}
   ```

   It is an HTTP sink with no dependency on Foundry: it runs whether or not a
   world is open, sits idle at zero CPU, and never reads or writes game state.
   With Foundry closed it simply receives nothing.

   ```sh
   launchctl kickstart -k gui/$(id -u)/com.hermes.ttrpg-events   # restart
   launchctl bootout gui/$(id -u)/com.hermes.ttrpg-events        # stop
   tail -f ~/.hermes/logs/ttrpg-events.log
   ```

3. Enable it from the bridge, not by hand. `ensure_module_enabled` (exposed as
   `mcp_foundry_ensure_module_enabled`) writes the world setting
   `core.moduleConfiguration`, preserving every other module entry, and writes
   the module's two settings — receiver URL and shared token — from the
   environment. It is idempotent and it verifies by reading the setting back.

   ```sh
   bash bridge/check.sh     # PASS means it is enabled; it repairs it if not
   ```

   Enabling is a **world setting**: it persists in the world, so there is nothing
   to re-run per session and nothing to remember at the table. A running client
   must reload once after the module is first enabled, because Foundry builds a
   client's module list when it joins.

   The token is `TTRPG_EVENTS_TOKEN` in `~/.hermes/profiles/ttrpg/.env`; it is
   never printed, because a terminal transcript is the wrong place for a secret.

Read the feed with `python3 bridge/foundry/events.py read --limit 20` (or `stats`).

## Rolls

A skill or stat check is executed **inside a Foundry client**, by the game
system's own roll entry point — for Delta Green that is
`createDGRollFromDataset` → `processDGRoll`, named as data in
`bridge/systems/<id>.json`. The module receives
`{actorId, module: {import, factory, process, dataset}, modifier, messageMode}`,
imports the system's roll module, builds the roll, sets `roll.modifier` from the
request, sets `options.messageMode`, and lets the system evaluate and post. It
reports back `{total, target, baseTarget, modifier, formula, messageMode,
chatMessageId}`.

What that buys, and why it is not done in the bridge:

- **The system owns the target.** The roll class reads the actor's sheet, applies
  active effects, and clamps the result. A bridge-side calculation would be a
  second, disagreeing implementation of the rules.
- **The system owns the card.** Visibility is `options.messageMode`, a key of
  `CONFIG.ChatMessage.modes` — `public` by default, `gm` when the GM says why.
- **The system owns the dice.** Foundry's evaluator produces the number; no
  model invents one.

**Rolls need a GM page client open; the feed does not.** The feed queues and
delivers later. A check cannot: with no client connected the request fails
loudly (`503 no Foundry client is connected`), nothing is posted, and the GM is
told the check did not happen. A bare die is never substituted for a check —
that would look like a result while silently dropping the target.

A GM client polls `GET /roll/queue` every second and identifies itself with
`x-foundry-client: 1`; only that header refreshes the heartbeat, so a health
probe or a test cannot make a roll look deliverable when nobody is there to run
it.

## Why the WebSocket relay design is rejected

A second design was proposed: a `bridge/live-relay.py` WebSocket service that
mirrors Foundry actor updates into `campaigns/<campaign>/engine.json`, treating
the offscreen JSON as the canonical ledger. It is not used, and should not be
re-proposed. Reasons, in order of how much damage each would do:

1. **It re-creates the desync trap.** Merging live actor updates into
   `engine.json` makes the campaign record a mirror of live stats. Two stores
   then describe the same actor, and they drift the moment either is written
   outside the relay. Foundry must stay the only authority.
2. **It rebuilds a write path that already exists.** The MCP bridge already
   writes to Foundry, and its write path is proven (`FOUNDRY_WRITE_ENABLED`,
   validated patches, over-max writes refused). A second writer means two
   writers, two validation rules, and two ways to be wrong.
3. **It writes `engine.json` non-atomically.** A truncated or interleaved write
   corrupts the campaign record.
4. **It hardcodes the campaign name** (`"extremophilia"`) while presenting
   itself as generic. The repo is system- and campaign-agnostic.
5. **No auth on `:8765`.** Anything on the machine could write into the campaign
   log. This receiver requires a bearer token.
6. **No request ids.** Concurrent calls cross-talk on one socket and acks land
   on the wrong call. Here every event carries a stable id, and the reply
   carries the accepted/skipped counts and the log sequence.
7. **A `websockets` handler signature that no longer exists** in current
   releases, so the service would fail on the first message.

What was taken from that design, because it was better than the original brief:

- **Emitter inversion.** Capture on every client, filter by acting user, not on
  "is this the GM's tab" — otherwise nothing is captured while the GM is away.
- **Secret rolls, as an exception.** The mechanism was right — a GM roll can be
  whispered to the GM's user ids (`ChatMessage.getWhisperRecipients("GM")` is the
  browser-side call; the MCP server has no `ChatMessage` class, so it whispers to
  the world's GM user ids) — but the default it implied was wrong. The owner's
  rule is that GM rolls are seen by the players, and only a roll whose number
  would settle a question should be secret. So the whisper is now opt-in per
  roll, and public chat is the ordinary path.

Nothing else from that design is wanted.
