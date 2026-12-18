# Doctor & Health Checks

The doctor is your pre-flight checklist. Run it before every session.

---

## Foundry Path

```bash
./scripts/doctor.sh --campaign CAMPAIGN [--profile PROFILE]
```

### Checks (13 total)

| Check | What It Verifies |
|-------|------------------|
| `hermes on PATH` | `hermes` command available |
| `profile exists` | `~/.hermes/profiles/PROFILE/` exists |
| `doctrine skills registered` | All 14+ GM skills loaded |
| `installed skills match the repo` | No drift from `bot/skills/` |
| `model set` | `model.default` configured |
| `MCP_FOUNDRY_PASSWORD present` | Env var in profile `.env` |
| `Foundry MCP server configured` | `mcp_servers.foundry` in profile config |
| `Foundry responds (HTTP 302)` | Foundry running on :30000 |
| `bridge live — 32 tools` | MCP bridge registered 32 tools |
| `world reader works` | Can read journals from Foundry world |
| `campaign scaffold present` | `campaigns/CAMPAIGN/` exists with all files |
| `model reachable` | Model API responds (via OpenRouter) |
| `disk space` | Enough free space for session |

### Example Output

```
AI GM health check
  profile: ttrpg
  foundry: http://localhost:30000
  campaign: extremophilia

  PASS hermes on PATH (Hermes Agent v1.0.4)
  PASS profile exists
  PASS doctrine skills registered (14)
  PASS installed skills match the repo
  PASS model set (deepseek/deepseek-v4.1-flash)
  PASS MCP_FOUNDRY_PASSWORD present
  PASS Foundry MCP server configured
  PASS Foundry responds (HTTP 302)
  PASS bridge live — 32 tools registered as mcp_foundry_*
  PASS world reader works (journals readable from the world data)
  PASS campaign scaffold present

AI GM check PASSED.
```

### Common Failures

| Failure | Fix |
|---------|-----|
| `installed skills drifted from the repo` | `./scripts/sync-skills.sh --profile ttrpg` |
| `Foundry responds (HTTP 302)` FAIL | Start Foundry: `foundryvtt` or check port 30000 |
| `bridge live` FAIL | Check `MCP_FOUNDRY_PASSWORD`, restart Hermes |
| `world reader works` FAIL | Check `mcp-api` user exists with Assistant GM role |

---

## CozyVTT Path

```bash
./scripts/doctor-cozyvtt.sh CAMPAIGN [PROFILE]
```

### Checks (19 total)

| Check | What It Verifies |
|-------|------------------|
| `hermes on PATH` | `hermes` command available |
| `profile exists` | `~/.hermes/profiles/PROFILE/` exists |
| `model set` | `model.default` configured |
| `cozyvtt bridge exists` | `bridge/cozyvtt/launch_cozyvtt_mcp.py` present |
| `cozyvtt venv exists` | Python venv with deps installed |
| `campaign dir exists` | `campaigns/CAMPAIGN/` exists |
| `engine.json present` | Valid schema v1 |
| `game-system.json present` | Delta Green package copied |
| `experiences.jsonl present` | Valid JSONL |
| `location_cards.jsonl present` | Valid JSONL |
| `offscreen-ledger.md present` | Exists with standing rules |
| `npc-dossiers.md present` | Exists |
| `COZYVTT_URL in profile config` | `mcp_servers.cozyvtt.env.COZYVTT_URL` set |
| `COZYVTT_EMAIL in profile config` | Email configured |
| `COZYVTT_PASSWORD in profile config` | Password configured |
| `COZYVTT_CAMPAIGN_ID in profile config` | Campaign UUID configured |
| `CozyVTT responds` | `/health` endpoint (if not placeholder URL) |
| `worldengine runs` | `python3 -m worldengine status CAMPAIGN` succeeds |

### Example Output

```
CozyVTT AI GM health check
  profile: bugbear-rodeo
  campaign: my-campaign

  PASS hermes on PATH
  PASS profile exists
  PASS model set
  PASS cozyvtt bridge exists
  PASS cozyvtt venv exists
  PASS campaign dir exists
  PASS engine.json present
  PASS game-system.json present
  PASS experiences.jsonl present
  PASS location_cards.jsonl present
  PASS offscreen-ledger.md present
  PASS npc-dossiers.md present
  PASS COZYVTT_URL in profile config
  PASS COZYVTT_EMAIL in profile config
  PASS COZYVTT_PASSWORD in profile config
  PASS COZYVTT_CAMPAIGN_ID in profile config
  SKIP CozyVTT reachability (using placeholder URL)
  PASS worldengine runs

CozyVTT AI GM check PASSED.
```

---

## When to Run

| Moment | Command |
|--------|---------|
| Before first session | `doctor.sh` / `doctor-cozyvtt.sh` |
| After repo pull | `doctor.sh` (catches skill drift) |
| After Hermes update | `doctor.sh` (catches config drift) |
| Before convention/game day | Both (full confidence) |
| CI/CD | `doctor.sh` in GitHub Actions |

---

## Exit Codes

| Code | Meaning |
|------|---------|
| 0 | All PASS |
| 1 | One or more FAIL |
| 124 | Timeout (usually CozyVTT /health check) |

---

## CI Integration

`.github/workflows/doctor.yml`:
```yaml
name: Doctor Check
on: [push, pull_request]
jobs:
  doctor:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - name: Install Hermes
        run: curl -fsSL https://hermes-agent.nousresearch.com/install.sh | bash
      - name: Run doctor (Foundry)
        run: ./scripts/doctor.sh --campaign test-campaign --profile ttrpg
      - name: Run doctor (CozyVTT)
        run: ./scripts/doctor-cozyvtt.sh test-campaign --profile bugbear-rodeo
```

---

## Extending the Doctor

Add checks by editing the script:

```bash
check "my custom check" my_custom_command

# Or with eval for complex commands
check "complex check" eval "hermes -p $PROFILE config get some.nested.key"
```

The `check` function handles PASS/FAIL counting and output formatting.