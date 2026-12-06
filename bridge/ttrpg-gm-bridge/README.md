# TTRPG GM Bridge — Foundry module

A Foundry VTT module that tells a local receiver what the players did. It is an
emitter, nothing else: no state is mirrored, no writes are made, no campaign
record is updated.

```
player client (Foundry)          bridge/events.py            GM (agent)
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

3. In Foundry: **Manage Modules → TTRPG GM Bridge → Enable**. The world's
   enabled-module list is a world setting; this repo does not touch it.

4. Module settings (world scope):
   - **Receiver URL** — default `http://127.0.0.1:8765/events`, correct as-is
   - **Shared token** — `python3 bridge/events.py token --clipboard`, then paste
     once. The token is `TTRPG_EVENTS_TOKEN` in
     `~/.hermes/profiles/ttrpg/.env`; it is never printed, because a terminal
     transcript is the wrong place for a secret.

Read the feed with `python3 bridge/events.py read --limit 20` (or `stats`).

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
