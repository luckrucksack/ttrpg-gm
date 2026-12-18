# Campaign Management

Everything you need to run campaigns day to day.

---

## Creating a Campaign

### Foundry Path
```bash
./scripts/new-campaign.sh my-campaign
```

### CozyVTT Path
```bash
./scripts/new-campaign-cozyvtt.sh my-campaign delta-green
```

Both create `campaigns/my-campaign/` with:
```
my-campaign/
├── engine.json           # Worldengine state (schema v1)
├── game-system.json      # Delta Green package (CozyVTT only)
├── experiences.jsonl     # NPC memories (append-only)
├── location_cards.jsonl  # Per-place memories (append-only)
├── offscreen-ledger.md   # GM's narrative log
├── npc-dossiers.md       # NPC journal ID index
└── README.md             # Campaign-specific notes
```

**Campaign data is gitignored.** Never committed. Private to your machine.

---

## Campaign Structure

### engine.json (Worldengine State)
```json
{
  "schema": 1,
  "campaign": "my-campaign",
  "clock": { "at": "2017-03-07T20:00:00Z", "label": "Day 1, evening autopsy" },
  "settings": { "freeze_after_breaks": 3 },
  "scene_breaks": 2,
  "flags": { "feds_asking_water": { "value": true, "note": "Potter heard from Hayes" } },
  "actors": {
    "Dr. Lora Ghent": {
      "kind": "npc",
      "state": "ACTIVE",
      "where": "Benthic Morgue",
      "wants": "Complete autopsy, report to Benthic",
      "next": "File preliminary report",
      "tick_count": 2,
      "last_tick": "2017-03-07T20:00:00Z",
      "last_tick_break": 2
    }
  },
  "events": [...],
  "log": [...],
  "convergence": [...]
}
```

### experiences.jsonl (NPC Memories)
One JSON per line, append-only:
```json
{"npc":"Dr. Lora Ghent","scene_break":2,"session":1,"clock_at":"2017-03-07T20:00:00Z","clock_label":"Day 1, evening autopsy","type":"direct","summary":"Autopsy reveals gill-like tissue","event_id":"ev-0002","consequence":"high","source":"gm","location":"Benthic Morgue"}
```

### location_cards.jsonl (Per-Place Memories)
One JSON per line:
```json
{"location":"Benthic Morgue","entries":[{"clock_at":"2017-03-07T20:00:00Z","clock_label":"Day 1, evening autopsy","scene_break":2,"type":"direct","consequence":"high","npc":"Dr. Lora Ghent","summary":"Autopsy reveals gill-like tissue","event_id":"ev-0002"}],"last_scene_break":2,"last_clock_at":"2017-03-07T20:00:00Z"}
```

### offscreen-ledger.md (GM's Log)
```markdown
# Offscreen Ledger — Campaign: my-campaign

## Standing rules
- NPCs who witness something report it at realistic delay.
- The world does not wait for the player. Advance this ledger at every scene break.

## Day 1, evening (2017-03-07T19:00)
- **Dr. Lora Ghent**: Performs autopsy on the Benthic victim, notes unusual organ displacement

## Day 1, evening autopsy (2017-03-07T20:00)
- **Dr. Lora Ghent**: Autopsy reveals the victim's lungs were replaced with gill-like tissue
```

### npc-dossiers.md (NPC Journal Index)
```markdown
# NPC Dossiers — Campaign: my-campaign

| NPC | CozyVTT Character ID | Game System | Dossier Status |
|-----|---------------------|-------------|----------------|
| Dr. Lora Ghent | abc123... | delta-green | READY |
| Sheriff Potter | def456... | delta-green | READY |
```

---

## Session Workflow

### Before Session
```bash
# 1. Health check
./scripts/doctor.sh --campaign my-campaign --profile ttrpg
# or
./scripts/doctor-cozyvtt.sh my-campaign bugbear-rodeo

# 2. Review offscreen ledger
cat campaigns/my-campaign/offscreen-ledger.md

# 3. Check NPC memories for opening location
python3 -m worldengine status my-campaign --npc-memory --location "Benthic Morgue"
```

### During Session
- Play: `hermes -p ttrpg` or `hermes -p bugbear-rodeo`
- The GM narrates, you respond
- All rolls printed, all tool calls visible

### After Session (Scene Break)
```bash
# 1. Advance time (fires events, records experiences, updates ledger)
python3 -m worldengine tick my-campaign --by 4h --label "Day 1, midnight" --append-ledger

# 2. Optional: add manual memories
python3 -m worldengine experience add my-campaign "Sheriff Potter" "Heard from Hayes about federal interest" --type hearsay --consequence high --flag-name feds_asking_water

# 3. Sync skills if repo updated
./scripts/sync-skills.sh --profile ttrpg
./scripts/sync-skills.sh --profile bugbear-rodeo
```

---

## Managing NPCs

### Add an NPC
```bash
python3 -m worldengine actor add my-campaign "Agent Torres" --kind npc --state UNREVIEWED
```

### Set NPC State/Location
```bash
python3 -m worldengine actor set my-campaign "Agent Torres" --state ACTIVE --where "Benthic Morgue" --wants "Investigate the water supply"
```

### Record a Memory
```bash
python3 -m worldengine experience add my-campaign "Agent Torres" "Saw the player at the morgue" --type direct --consequence medium --session 2
```

### Read NPC Memories
```bash
python3 -m worldengine experience list my-campaign "Agent Torres" --limit 10
```

### Update NPC Profile
```bash
python3 -m worldengine experience profile my-campaign "Agent Torres" --relationship "Player" 0.3 0.7
python3 -m worldengine experience profile my-campaign "Agent Torres" --belief "The water is contaminated" "Player's blood tests showed anomalies" 0.8
```

---

## Managing Events

### Schedule an Event
```bash
python3 -m worldengine event add my-campaign --at "2017-03-08T06:00" --text "Benthic cleanup crew arrives, begins destroying evidence" --actor "world" --owed --payoff "Player sees cleanup trucks"
```

### Queue a Flag Reaction
```bash
python3 -m worldengine event add my-campaign --when-flag feds_asking_water --text "Benthic security increases patrols, locks down the facility" --actor "Security Chief Bostwick"
```

### List Pending Events
```bash
python3 -m worldengine event list my-campaign
```

---

## Convergence (Owed to Table)

When an event has `owed: true`, it creates a convergence item:

```bash
# List owed items
python3 -m worldengine status my-campaign

# Pay off (player encountered it)
python3 -m worldengine converge pay my-campaign cv-0001

# Drop (no longer relevant)
python3 -m worldengine converge drop my-campaign cv-0002
```

---

## Syncing Skills

After pulling repo updates:
```bash
cd ~/ttrpg-gm
./scripts/sync-skills.sh --profile ttrpg
./scripts/sync-skills.sh --profile bugbear-rodeo
```

Doctor will fail with "installed skills drifted from the repo" if you forget.

---

## Backups

Campaign data is on your machine only. Back it up:

```bash
# Quick backup
tar -czf ~/backups/ttrpg-campaign-$(date +%F).tar.gz ~/ttrpg_gm/campaigns/

# Or use the built-in worldengine backup (if implemented)
```

---

## Moving Campaigns Between Machines

1. Copy `campaigns/my-campaign/` to new machine
2. Clone repo on new machine
3. Run `sync-skills.sh` for the profile
4. Run `doctor.sh` — all checks should PASS
5. Play

The repo is the portable part; campaigns are the private part.