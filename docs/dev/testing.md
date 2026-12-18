# Testing

## Worldengine Tests

```bash
cd ~/ttrpg_gm
python3 -m unittest discover -s tests
```

### Test Coverage (63 tests)

| Module | Tests | Coverage |
|--------|-------|----------|
| `test_clock.py` | ISO8601 parsing, duration parsing | 100% |
| `test_store.py` | JSON persistence, actor states, convergence | 95% |
| `test_engine.py` | Tick loop, event firing, actor state machine | 90% |
| `test_experience.py` | Experience store, location cards, NPC profiles, surprise, retrieval, reflection | 85% |
| `test_cli.py` | All CLI commands | 80% |

### Running Specific Tests

```bash
# All tests
python3 -m unittest discover -s tests

# Single module
python3 -m unittest tests.test_engine

# Single test
python3 -m unittest tests.test_engine.TestEngine.test_tick_fires_scheduled_event

# Verbose
python3 -m unittest discover -s tests -v
```

---

## Doctor Tests

```bash
# Foundry path
./scripts/doctor.sh --campaign CAMPAIGN [--profile PROFILE]

# CozyVTT path
./scripts/doctor-cozyvtt.sh CAMPAIGN [PROFILE]
```

The doctor is the integration test — it verifies the entire stack:
- Hermes installed
- Profile configured
- Model reachable
- MCP bridge connected
- VTT responding
- Campaign scaffold valid
- Worldengine runs

---

## Manual Play Testing

### Pre-Session Checklist

```bash
# 1. Health check
./scripts/doctor.sh --campaign my-campaign --profile ttrpg

# 2. Review offscreen ledger
cat campaigns/my-campaign/offscreen-ledger.md

# 3. Check opening location memories
python3 -m worldengine status my-campaign --npc-memory --location "Benthic Morgue"

# 4. Start session
hermes -p ttrpg
```

### During Play

| What to Watch | Good Sign | Bad Sign |
|---------------|-----------|----------|
| Narration quality | Prose, sensory, distinct NPC voices | Boxed text, robotic, "not X, it's Y" |
| NPC memory | References past events, location cards | Forgets what happened 5 minutes ago |
| Mechanics | Rolls printed, HP tracked, conditions applied | Silent rolls, HP not updating |
| World reactivity | NPCs react to flags, offscreen ledger advances | Static world, nothing happens offscreen |
| Pacing | Scene moves, tension builds | Stalls, GM asks "what do you do?" repeatedly |

### Post-Session

```bash
# 1. Advance time (fires events, records memories)
python3 -m worldengine tick my-campaign --by 4h --label "Day 1, evening" --append-ledger

# 2. Verify ledger updated
tail -20 campaigns/my-campaign/offscreen-ledger.md

# 3. Check NPC memories
python3 -m worldengine experience list my-campaign "Sheriff Potter"

# 4. Sync skills if repo updated
./scripts/sync-skills.sh --profile ttrpg
```

---

## CI/CD

`.github/workflows/ci.yml`:

```yaml
name: CI
on: [push, pull_request]
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: { python-version: '3.11' }
      - run: pip install -e .[dev]
      - run: python -m unittest discover -s tests
      - run: ./scripts/doctor.sh --campaign test-campaign --profile ttrpg || true
      - run: ./scripts/doctor-cozyvtt.sh test-campaign bugbear-rodeo || true
```

The doctor runs in CI but tolerates failures (VTT not running in CI).

---

## Test Campaign

`campaigns/test-campaign/` — minimal campaign for testing:

```bash
# Create if missing
./scripts/new-campaign-cozyvtt.sh test-campaign delta-green

# Run all tests against it
python3 -m worldengine status test-campaign
python3 -m worldengine tick test-campaign --by 1h --label "Test"
python3 -m worldengine experience add test-campaign "Test NPC" "Test memory" --type direct
```

---

## Debugging Tests

```bash
# Verbose unittest
python3 -m unittest tests.test_experience -v

# Debug specific failure
python3 -c "
from worldengine.experience import ExperienceStore
store = ExperienceStore('campaigns/test-campaign/experiences.jsonl')
print(store.load_all())
"
```

---

## Test Data

Never commit test campaign data. Use `campaigns/test-campaign/` locally only.

The CI creates a temporary test campaign, runs doctor, and cleans up.