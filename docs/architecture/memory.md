# Memory System — NPCs Remember, Locations Remember

The memory system has three layers that work together. No "remember to remember" — the world holds the memory.

---

## Three Layers

```
┌─────────────────────────────────────────────────────────────────┐
│                    OFFSCREEN LEDGER (GM's log)                  │
│  Narrative summary of every tick — what NPCs did offscreen      │
│  Written by GM bot at every tick --append-ledger                │
└────────────────────────────┬────────────────────────────────────┘
                             │ same events, two indexes
              ┌──────────────┴──────────────┐
              ▼                             ▼
┌─────────────────────────┐   ┌─────────────────────────────────┐
│   EXPERIENCE STORE      │   │      LOCATION CARDS             │
│   (per-NPC)             │   │      (per-place)                │
│                         │   │                                 │
│  • Direct: witnessed    │   │  • Aggregated from experiences  │
│  • Hearsay: flag react  │   │  • Read on scene entry          │
│  • Inference: deduced   │   │  • Self-correcting (auto-write) │
│  • Emotional: felt      │   │                                 │
│  • Action consequence   │   │  Created at campaign start,     │
│                         │   │  updated at every event fire    │
└─────────────────────────┘   └─────────────────────────────────┘
                             │
                             ▼
              ┌─────────────────────────────────┐
              │        NPC PROFILES             │
              │  • Baseline expectation model   │
              │  • Relationships (sentiment/trust)│
              │  • Beliefs (topic/confidence)   │
              │  • Grudges/obligations          │
              │  • Reflection (evolves from     │
              │    high-surprise experiences)   │
              └─────────────────────────────────┘
```

---

## Experience Store

**File:** `campaigns/<name>/experiences.jsonl` (append-only, one JSON per line)

### Experience Record

```json
{
  "npc": "Dr. Lora Ghent",
  "scene_break": 2,
  "session": 1,
  "clock_at": "2017-03-07T20:00:00Z",
  "clock_label": "Day 1, evening autopsy",
  "type": "direct",
  "summary": "Autopsy reveals the victim's lungs were replaced with gill-like tissue",
  "event_id": "ev-0002",
  "consequence": "high",
  "source": "gm",
  "location": "Benthic Morgue",
  "flag_name": null,
  "witnesses": [],
  "surprise_score": 87
}
```

### Types

| Type | When | Source |
|------|------|--------|
| `direct` | Actor witnessed event fire | `gm` |
| `hearsay` | Actor reacted to flag | `reaction` |
| `inference` | GM deduces | `gm` |
| `emotional` | Strong feeling | `gm` |
| `action_consequence` | Result of player action | `convergence` |

### Consequence Levels

| Level | Meaning | Decay |
|-------|---------|-------|
| `low` | Routine | Normal |
| `medium` | Significant | Slow |
| `high` | Pivotal | Never (durable) |

---

## Location Cards

**File:** `campaigns/<name>/location_cards.jsonl`

### Card Record

```json
{
  "location": "Benthic Morgue",
  "entries": [
    {
      "clock_at": "2017-03-07T20:00:00Z",
      "clock_label": "Day 1, evening autopsy",
      "scene_break": 2,
      "type": "direct",
      "consequence": "high",
      "npc": "Dr. Lora Ghent",
      "summary": "Autopsy reveals the victim's lungs were replaced with gill-like tissue",
      "event_id": "ev-0002"
    }
  ],
  "last_scene_break": 2,
  "last_clock_at": "2017-03-07T20:00:00Z"
}
```

### Lifecycle

1. **Campaign start:** `location prep` seeds empty cards for every location in `templates/campaign/locations.txt`
2. **Event fires:** Experience recorded → `_update_location_card()` appends to that location's card
3. **Scene entry:** GM runs `status --location "Place"` → reads card → knows what happened here
4. **Self-correcting:** No manual step — the world writes the card when the GM authors the event

---

## NPC Profiles

**File:** Embedded in experience store (loaded on demand)

### Profile Components

| Component | Purpose |
|-----------|---------|
| **Baseline** | "What this NPC expects from the world" — written by GM at creation |
| **Relationships** | `target → {sentiment: -1..1, trust: 0..1, notes}` |
| **Beliefs** | `topic → {text, confidence: 0..1, sources: [event_ids]}` |
| **Grudges** | `target → {type: betrayal|threat|obligation, intensity: 1..10, since: event_id}` |
| **Obligations** | `target → {type: debt|promise|duty, intensity: 1..10}` |

### Reflection

```bash
python3 -m worldengine experience reflect CAMPAIGN [--npc NPC]
```

- Scans high-surprise experiences (score > 70)
- Updates beliefs, relationships, grudges
- Runs automatically at scene breaks for ACTIVE NPCs
- GM can trigger manually

### Surprise Scoring

```
score = type_base × (1 - keyword_overlap_with_recent)
```

| Type | Base |
|------|------|
| direct | 60 |
| hearsay | 40 |
| inference | 50 |
| emotional | 70 |
| action_consequence | 80 |

High-consequence events are durable regardless of surprise.

---

## Retrieval (Trigger-Based)

```bash
python3 -m worldengine experience retrieve CAMPAIGN \
  --location "Benthic Morgue" \
  --actors "Dr. Lora Ghent,Sheriff Potter" \
  --flags feds_asking_water \
  --min-surprise 50
```

Returns experiences matching:
- Location card for the scene location
- Actors present in the scene
- Active flags in the scene
- Filtered by minimum surprise score

The GM bot calls this at scene start via `status --npc-memory --location "Place"`.

---

## Doctor Check

```bash
./scripts/doctor-cozyvtt.sh my-campaign bugbear-rodeo
```

Validates:
- `experiences.jsonl` — valid JSONL, all records have required fields
- `location_cards.jsonl` — valid JSONL, locations match `locations.txt`
- `offscreen-ledger.md` — exists, has standing rules section
- Worldengine can load all three without errors

---

## Files

| File | Format | Updated By |
|------|--------|------------|
| `experiences.jsonl` | JSONL (append-only) | `tick`, `event add`, `flag set`, `experience add` |
| `location_cards.jsonl` | JSONL | `_update_location_card()` on every experience |
| `offscreen-ledger.md` | Markdown | `tick --append-ledger` |
| `npc-dossiers.md` | Markdown | Manual (GM updates) |

All gitignored. Campaign data never leaves your machine.