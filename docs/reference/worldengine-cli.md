# Worldengine CLI Reference

All commands follow: `python3 -m worldengine COMMAND CAMPAIGN [ARGS]`

Campaign is the directory name under `campaigns/`.

---

## Global Options

| Option | Description |
|--------|-------------|
| `--json` | Output machine-readable JSON |
| `--help` | Show help for command |

---

## Status

```bash
python3 -m worldengine status CAMPAIGN [OPTIONS]
```

### Options

| Option | Description |
|--------|-------------|
| `--npc-memory` | Include NPC experience summaries |
| `--memory-limit N` | Max experiences per NPC (default: 3) |
| `--location "NAME"` | Include location card for place |
| `--json` | JSON output |

### Example

```bash
$ python3 -m worldengine status extremophilia --npc-memory --location "Benthic Morgue"

# World engine — extremophilia
Clock: 2017-03-07T20:00 (Day 1, evening autopsy)
Scene breaks: 2
Actors: 2 active, 0 waiting-on, 0 stilled-by, 10 unreviewed

## Pending
- ev-0001 Dr. Lora Ghent — 2017-03-07T18:00: Performs autopsy...

## Location: Benthic Morgue
Last scene break: 2
Last clock: 2017-03-07T20:00
Entries: 2
  - 2017-03-07T19:00 [direct] Dr. Lora Ghent: Performs autopsy...
  - 2017-03-07T20:00 [direct] Dr. Lora Ghent: Autopsy reveals...
```

---

## Clock

### Set Clock

```bash
python3 -m worldengine clock set CAMPAIGN "ISO_TIME" --label "LABEL"
```

```bash
python3 -m worldengine clock set extremophilia "2017-03-07T18:00" --label "Session 1 start"
```

### Tick (Advance Time)

```bash
python3 -m worldengine tick CAMPAIGN --by DURATION --label "LABEL" [--append-ledger]
python3 -m worldengine tick CAMPAIGN --to ISO_TIME --label "LABEL" [--append-ledger]
```

| Option | Description |
|--------|-------------|
| `--by DURATION` | Relative (e.g., `4h`, `30m`, `1d`) |
| `--to ISO_TIME` | Absolute target time |
| `--label "TEXT"` | Required label for this tick |
| `--append-ledger` | Append narrative to offscreen-ledger.md |

```bash
# Advance 4 hours
python3 -m worldengine tick extremophilia --by 4h --label "Day 1, midnight" --append-ledger

# Advance to specific time
python3 -m worldengine tick extremophilia --to "2017-03-08T06:00" --label "Dawn" --append-ledger
```

### What Tick Does

1. Advances clock
2. Fires scheduled events due now
3. Evaluates semantic events (flag triggers)
4. Records experiences for actors who witnessed fired events
5. Updates location cards from actor `where`
6. Appends to offscreen-ledger.md (if `--append-ledger`)
7. Runs freeze audit (warns if ACTIVE actors stale)

---

## Events

### Add Scheduled Event

```bash
python3 -m worldengine event add CAMPAIGN --at "ISO_TIME" --text "TEXT" [OPTIONS]
```

### Add Semantic Event (Flag Trigger)

```bash
python3 -m worldengine event add CAMPAIGN --when-flag FLAG_NAME --text "TEXT" [OPTIONS]
```

### Options

| Option | Description |
|--------|-------------|
| `--actor NAME` | Actor who performs it (or "world") |
| `--owed` | Creates convergence item (player must see) |
| `--payoff "TEXT"` | What player sees when convergence paid |
| `--apply.key VALUE` | State changes on fire: `state`, `detail`, `where`, `next` |
| `--kind scheduled\|semantic` | Auto-set by `--at` or `--when-flag` |

```bash
# Scheduled
python3 -m worldengine event add extremophilia --at "2017-03-07T18:00" --text "Autopsy begins" --actor "Dr. Lora Ghent" --owed --payoff "Player sees autopsy report"

# Semantic (triggered by flag)
python3 -m worldengine event add extremophilia --when-flag feds_asking_water --text "Bostwick locks down the facility" --actor "Security Chief Bostwick"
```

### List Events

```bash
python3 -m worldengine event list CAMPAIGN [--all]
```

### Cancel Event

```bash
python3 -m worldengine event cancel CAMPAIGN EVENT_ID
```

---

## Flags

### Set Flag

```bash
python3 -m worldengine flag set CAMPAIGN FLAG_NAME [--false] [--note "TEXT"]
```

```bash
python3 -m worldengine flag set extremophilia feds_asking_water --note "Potter heard from Hayes"
python3 -m worldengine flag set extremophilia cleanup_started --false
```

### List Flags

```bash
python3 -m worldengine flag list CAMPAIGN
```

---

## Actors

### Add Actor

```bash
python3 -m worldengine actor add CAMPAIGN "NAME" [--kind npc|pc] [--state STATE] [--where "LOCATION"]
```

```bash
python3 -m worldengine actor add extremophilia "Agent Torres" --kind npc --state UNREVIEWED --where "Benthic Morgue"
```

### Set Actor Properties

```bash
python3 -m worldengine actor set CAMPAIGN "NAME" [OPTIONS]
```

| Option | Description |
|--------|-------------|
| `--state STATE` | UNREVIEWED, ACTIVE, WAITING-ON, STILLED-BY, DONE |
| `--detail "TEXT"` | State detail (why waiting, etc.) |
| `--where "LOCATION"` | Current location |
| `--wants "TEXT"` | Current goal |
| `--next "TEXT"` | Next action hint |

```bash
python3 -m worldengine actor set extremophilia "Agent Torres" --state ACTIVE --where "Benthic Morgue" --wants "Find the water source"
```

### List Actors

```bash
python3 -m worldengine actor list CAMPAIGN
```

---

## Convergence

### Pay Off (Player Saw It)

```bash
python3 -m worldengine converge pay CAMPAIGN CV_ID
```

### Drop (No Longer Relevant)

```bash
python3 -m worldengine converge drop CAMPAIGN CV_ID
```

---

## Experiences

### Add Experience

```bash
python3 -m worldengine experience add CAMPAIGN "NPC" "SUMMARY" [OPTIONS]
```

| Option | Description |
|--------|-------------|
| `--type TYPE` | direct, hearsay, inference, emotional, action_consequence |
| `--consequence LEVEL` | low, medium, high |
| `--event-id ID` | Link to event (e.g., ev-0001) |
| `--flag-name NAME` | For hearsay: flag that triggered it |
| `--witnesses A,B` | Other NPCs present |
| `--session N` | Session number |

```bash
# Direct witness
python3 -m worldengine experience add extremophilia "Dr. Lora Ghent" "Player asked about the victim's tattoos" --type direct --consequence medium --session 1

# Hearsay (flag reaction)
python3 -m worldengine experience add extremophilia "Sheriff Potter" "Heard feds asking about water" --type hearsay --consequence high --flag-name feds_asking_water --session 1
```

### List Experiences

```bash
python3 -m worldengine experience list CAMPAIGN "NPC" [--limit 10]
```

### Retrieve (Trigger-Based)

```bash
python3 -m worldengine experience retrieve CAMPAIGN [OPTIONS]
```

| Option | Description |
|--------|-------------|
| `--location "NAME"` | Location card to read |
| `--actors A,B` | Actors present |
| `--flags F1,F2` | Active flags |
| `--min-surprise N` | Minimum surprise score (0-100) |

```bash
python3 -m worldengine experience retrieve extremophilia --location "Benthic Morgue" --actors "Dr. Lora Ghent,Sheriff Potter" --flags feds_asking_water --min-surprise 50
```

---

## Location Cards

### Prep (Seed at Campaign Start)

```bash
python3 -m worldengine location prep CAMPAIGN "LOC1" "LOC2" ...
python3 -m worldengine location prep CAMPAIGN --from-file FILE
```

File format: one location per line, `#` comments ignored.

```bash
python3 -m worldengine location prep extremophilia --from-file templates/campaign/locations.txt
```

### Show Location Card

```bash
python3 -m worldengine location show CAMPAIGN "LOCATION"
```

```bash
$ python3 -m worldengine location show extremophilia "Benthic Morgue"
Location: Benthic Morgue
Last scene break: 2
Last clock: 2017-03-07T20:00
Entries: 2
  - 2017-03-07T19:00 ⚠️ [direct] Dr. Lora Ghent: Performs autopsy...
  - 2017-03-07T20:00 ⚠️ [direct] Dr. Lora Ghent: Autopsy reveals...
```

---

## NPC Profiles

### Show Profile

```bash
python3 -m worldengine experience profile CAMPAIGN "NPC" --show
```

### Set Baseline

```bash
python3 -m worldengine experience profile CAMPAIGN "NPC" --baseline "Expects professional courtesy, fears contamination"
```

### Set Relationship

```bash
python3 -m worldengine experience profile CAMPAIGN "NPC" --relationship "TARGET" SENTIMENT TRUST
```

Sentiment: -1.0 (hate) to 1.0 (love). Trust: 0.0 to 1.0.

```bash
python3 -m worldengine experience profile extremophilia "Sheriff Potter" --relationship "Player" 0.3 0.7
```

### Set Belief

```bash
python3 -m worldengine experience profile CAMPAIGN "NPC" --belief "TOPIC" "BELIEF TEXT" [CONFIDENCE]
```

```bash
python3 -m worldengine experience profile extremophilia "Sheriff Potter" --belief "The water is contaminated" "Player's blood tests showed anomalies" 0.8
```

### Set Grudge

```bash
python3 -m worldengine experience profile CAMPAIGN "NPC" --grudge "TARGET" TYPE INTENSITY
```

Types: `betrayal`, `threat`, `obligation`. Intensity: 1-10.

```bash
python3 -m worldengine experience profile extremophilia "Security Chief Bostwick" --grudge "Player" threat 8
```

---

## Reflection

```bash
python3 -m worldengine experience reflect CAMPAIGN [--npc NPC]
```

Scans high-surprise experiences, updates beliefs/relationships/grudges. Runs automatically at scene breaks for ACTIVE NPCs. Can be triggered manually.

---

## Exit Codes

| Code | Meaning |
|------|---------|
| 0 | Success |
| 1 | General error |
| 2 | Usage error / invalid arguments |

---

## JSON Output

Most commands support `--json` for machine parsing:

```bash
$ python3 -m worldengine status extremophilia --json
{
  "campaign": "extremophilia",
  "clock": {"at": "2017-03-07T20:00:00Z", "label": "Day 1, evening autopsy"},
  "scene_breaks": 2,
  "actors": {"active": 2, "waiting_on": 0, "stilled_by": 0, "unreviewed": 10},
  "pending": [...],
  "owed": [...]
}
```