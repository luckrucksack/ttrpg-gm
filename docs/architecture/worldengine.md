# Worldengine — Offscreen Timeline Engine

The worldengine is the GM's clock and event scheduler. It runs only when you invoke it. No background threads.

---

## Core Concepts

### Clock
Fictional time. You set it, advance it, label it.

```bash
# Set clock deliberately
python3 -m worldengine clock set my-campaign "1970-01-01T18:00" --label "Session 1 start"

# Advance by duration
python3 -m worldengine tick my-campaign --by 4h --label "Day 1, evening" --append-ledger

# Advance to specific time
python3 -m worldengine tick my-campaign --to "1970-01-01T23:00" --label "Midnight"
```

### Events
Two kinds:

| Kind | Trigger | Example |
|------|---------|---------|
| **scheduled** | Absolute time (`at`) | "Autopsy at 18:00" |
| **semantic** | Flag condition (`when`) | "When `feds_asking_water` is true" |

Events have:
- `actor` — who does it (or "world")
- `text` — what happens (GM-authored prose)
- `owed` / `payoff` — something the player must see
- `apply` — state changes on fire (actor state, location, etc.)

### Convergence
"Owed to the table" — narrative beats the player must experience. Created when an event has `owed: true`. Paid off when the player encounters the payoff text.

### Actors
NPCs with state machine:

| State | Meaning |
|-------|---------|
| `UNREVIEWED` | Just added, GM hasn't set a state flag |
| `ACTIVE` | In play, taking actions |
| `WAITING-ON` | Blocked on a flag or event |
| `STILLED-BY` | Suppressed by another actor/event |
| `DONE` | Arc complete |

Actors have `where` (location), `wants` (goal), `next` (next action hint), `tick_count`.

### Flags
Boolean switches that trigger semantic events. Set by GM or by event firing.

```bash
# Set a flag
python3 -m worldengine flag set my-campaign feds_asking_water

# Actor reacts to flag (configured in event)
# When flag fires, actor's reaction event queues
```

---

## The Tick Loop

```bash
python3 -m worldengine tick my-campaign --by 4h --label "Day 1, evening" --append-ledger
```

Does this, in order:

1. **Advance clock** by duration
2. **Fire scheduled events** due at or before new clock time
4. **Evaluate semantic events** — check flag conditions, fire if true
5. **Record experiences** for each actor who witnessed a fired event
6. **Update location cards** from actor's `where`
7. **Append to offscreen ledger** — narrative summary of what happened
8. **Freeze audit** — warn if any ACTIVE actor hasn't ticked in 3 scene breaks

### Experience Recording (Automatic)

When an event fires with an actor:
- Type: `direct` (witnessed) or `hearsay` (reacted to flag)
- Consequence: `high` if `kind=="semantic"`, `medium` if `owed`, else `low`
- Location: pulled from actor's `where`
- Stored in `experiences.jsonl` (append-only JSONL)

---

## CLI Reference

```bash
# Status
python3 -m worldengine status CAMPAIGN [--npc-memory] [--memory-limit N] [--location "NAME"] [--json]

# Clock
python3 -m worldengine clock set CAMPAIGN "ISO_TIME" --label "LABEL"

# Tick
python3 -m worldengine tick CAMPAIGN --by DURATION --label "LABEL" [--append-ledger]
python3 -m worldengine tick CAMPAIGN --to ISO_TIME --label "LABEL" [--append-ledger]

# Events
python3 -m worldengine event add CAMPAIGN --at "ISO_TIME" --text "TEXT" [--actor ACTOR] [--owed] [--payoff "TEXT"] [--apply.key VALUE]
python3 -m worldengine event add CAMPAIGN --when-flag FLAG --text "TEXT" [--actor ACTOR] [--owed] [--payoff "TEXT"]
python3 -m worldengine event list CAMPAIGN [--all]
python3 -m worldengine event cancel CAMPAIGN EVENT_ID

# Flags
python3 -m worldengine flag set CAMPAIGN FLAG_NAME [--false] [--note "TEXT"]
python3 -m worldengine flag list CAMPAIGN

# Actors
python3 -m worldengine actor add CAMPAIGN "NAME" [--kind npc|pc] [--state STATE] [--where "LOCATION"]
python3 -m worldengine actor set CAMPAIGN "NAME" [--state STATE] [--detail "TEXT"] [--where "LOCATION"] [--wants "TEXT"] [--next "TEXT"]
python3 -m worldengine actor list CAMPAIGN

# Convergence
python3 -m worldengine converge pay CAMPAIGN CV_ID
python3 -m worldengine converge drop CAMPAIGN CV_ID

# Experiences
python3 -m worldengine experience add CAMPAIGN "NPC" "SUMMARY" [--type TYPE] [--consequence LEVEL] [--event-id ID] [--flag-name NAME] [--witnesses A,B] [--session N]
python3 -m worldengine experience list CAMPAIGN "NPC" [--limit 10]
python3 -m worldengine experience retrieve CAMPAIGN --location "LOC" --actors A,B --flags F --min-surprise N

# Location Cards
python3 -m worldengine location prep CAMPAIGN "LOC" [--from-file FILE]
python3 -m worldengine location show CAMPAIGN "LOC"

# NPC Profiles
python3 -m worldengine experience profile CAMPAIGN "NPC" --show
python3 -m worldengine experience profile CAMPAIGN "NPC" --baseline "TEXT"
python3 -m worldengine experience profile CAMPAIGN "NPC" --relationship TARGET SENTIMENT TRUST
python3 -m worldengine experience profile CAMPAIGN "NPC" --belief TOPIC "TEXT"
python3 -m worldengine experience profile CAMPAIGN "NPC" --grudge TARGET TYPE INTENSITY

# Reflection
python3 -m worldengine experience reflect CAMPAIGN [--npc NPC]
```

---

## Files

| File | Purpose |
|------|---------|
| `engine.json` | World state (clock, actors, events, flags, convergence, log) |
| `experiences.jsonl` | Append-only NPC experiences (one JSON per line) |
| `location_cards.jsonl` | Per-location memory cards (one JSON per line) |
| `offscreen-ledger.md` | GM's narrative log (markdown) |
| `npc-dossiers.md` | Index of NPC journal IDs in VTT |

All files live in `campaigns/<campaign-name>/` and are **gitignored**.

---

## Integration with GM Bot

The GM bot uses worldengine via tools:

| Tool | Purpose |
|------|---------|
| `tick` | Advance time, fire events, record experiences |
| `status` | Read world state, NPC memories, location cards |
| `event add` | Schedule future events, queue flag reactions |
| `flag set` | Trigger semantic events |
| `actor set` | Update NPC state, location, goals |
| `experience add` | Manually record memory (if GM forgot) |
| `location show` | Read location card on scene entry |

The doctrine skill `ttrpg-campaign-tools.md` mandates:
- `status --location "<place>"` at session start (if opener at known location)
- `status --location "<place>"` before scene transitions
- `tick --append-ledger` at every scene break

---

## Freeze Audit

If an ACTIVE actor goes 3 scene breaks without a tick, the freeze audit warns:

```
Freeze audit — resolve these before the next scene:
- Sheriff Potter: 4 breaks untouched
```

This prevents NPCs from going stale. You resolve by ticking them or setting a state flag.

---

## Testing

```bash
cd ~/ttrpg-gm
python3 -m unittest discover -s tests
```

63 tests covering: clock, events, flags, actors, convergence, experience store, location cards, NPC profiles, surprise scoring, retrieval, reflection.