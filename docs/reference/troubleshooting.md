# Troubleshooting

Common problems and fixes.

---

## Hermes Won't Start

| Symptom | Fix |
|---------|-----|
| `command not found: hermes` | `export PATH="$HOME/.hermes/hermes-agent/venv/bin:$PATH"` or restart terminal |
| `Error: Profile not found` | `hermes profile list` → check name, `hermes profile create NAME` |
| `Gateway failed to start` | Check `hermes logs errors`, usually a config or plugin issue |
| `Model error: 401 Unauthorized` | Check API key in `~/.hermes/profiles/PROFILE/.env` |
| `Model error: 429 Rate limited` | Wait, or check OpenRouter credits |

---

## Foundry Bridge Issues

| Symptom | Fix |
|---------|-----|
| `Foundry responds (HTTP 302)` FAIL | Foundry not running. Start: `foundryvtt` or check port 30000 |
| `bridge live — 32 tools` FAIL | 1. Check `MCP_FOUNDRY_PASSWORD` in `.env` 2. Restart Hermes 3. Check Foundry module `foundryvtt-mcp` enabled |
| `world reader works` FAIL | 1. Check `mcp-api` user exists with Assistant GM role 2. Check Foundry world has journals/actors |
| `search_journals` returns empty | Module not installed, or wrong world active |
| Dice rolls not showing | `FOUNDRY_WRITE_ENABLED=true` in MCP env |

### Rebuild Foundry Bridge

```bash
cd ~/ttrpg_gm/bridge
./vendor/setup.sh
# Regenerates patched build with full journal reads + delete_journal_entry
```

---

## CozyVTT Issues

| Symptom | Fix |
|---------|-----|
| `docker compose up -d` hangs | Check Docker Desktop running, `docker compose logs -f` |
| CozyVTT not at `http://localhost:8080` | Check `CORS_ORIGIN=http://localhost:8080` in `.env`, restart containers |
| "Game system not found" | Admin → Game Systems → Import `delta-green.json` |
| "Campaign UUID invalid" | Copy full UUID from URL: `/campaign/<UUID>/table` |
| MCP bridge fails | Check `COZYVTT_URL=http://localhost:8080` (CozyVTT's web port, not 80) |
| Bridge venv missing | `cd ~/ttrpg_gm/bridge/cozyvtt && python3 -m venv .venv && .venv/bin/pip install -e .` |

### CozyVTT Logs

```bash
cd ~/CozyVTT
docker compose logs -f backend
docker compose logs -f frontend
docker compose logs -f postgres
```

---

## Worldengine Issues

| Symptom | Fix |
|---------|-----|
| `error: campaigns/.../engine.json: schema None, expected 1` | Old schema. Delete `engine.json` and re-run `new-campaign.sh` |
| `error: unknown actor 'NAME'` | `python3 -m worldengine actor add CAMPAIGN "NAME" --kind npc` first |
| `Experience.__init__() got unexpected keyword argument 'entries'` | `experiences.jsonl` has old format. Delete it: `: > campaigns/NAME/experiences.jsonl` |
| `location_cards.jsonl` parse error | Delete and reseed: `: > campaigns/NAME/location_cards.jsonl && python3 -m worldengine location prep CAMPAIGN --from-file templates/campaign/locations.txt` |
| Freeze audit warnings | Normal. Tick the stale actors or set their state. |

---

## Skill Sync Issues

| Symptom | Fix |
|---------|-----|
| `Permission denied` copying skills | `rm -rf ~/.hermes/profiles/PROFILE/skills/ttrpg/ttrpg-world-engine && ./scripts/sync-skills.sh --profile PROFILE` |
| `installed skills drifted from the repo` | `./scripts/sync-skills.sh --profile PROFILE` |
| Doctor passes but skills feel old | Check `hermes -p PROFILE config get plugins.enabled` — plugins may need reinstall |

---

## Plugin Issues

| Symptom | Fix |
|---------|-----|
| `camofox` tools not appearing | Set `CAMOFOX_URL` in profile `.env`, restart Hermes |
| `conduit_push` not notifying | Check `CONDUIT_DEVICE_ID` and `CONDUIT_PUSH_TOKEN` in `.env` |
| `memory_tencentdb` not storing | Check `TENCENTDB_API_KEY`, `TENCENTDB_GATEWAY_HOST:8420` |
| `hermex-push` duplicate notifications | `hermes plugins disable hermex-push` (already done) |

---

## Model Issues

| Symptom | Fix |
|---------|-----|
| Model switches to Nemotron | Check `fallback_providers` in config.yaml — remove Nemotron or move to end |
| "Model not found" | Check model name in OpenRouter: `deepseek/deepseek-v4.1-flash` |
| High latency | Try Groq (`gpt-oss-120b`) for speed, or check OpenRouter routing |
| Embedding 429 errors | Primary Gemini key over quota. Failover to `GEMINI_API_KEY_2` works automatically |

---

## Performance

| Issue | Fix |
|-------|-----|
| Slow narration | Reduce `file_read_max_chars`, disable unused plugins |
| High memory | Restart Hermes gateway weekly (`hermes -p PROFILE gateway restart`) |
| Disk full | Run `~/.hermes/scripts/start-tencentdb-gateway.sh` cleanup, or `./scripts/doctor.sh` shows disk space |

---

## Reset Everything (Nuclear Option)

```bash
# 1. Stop all gateways
hermes -p ttrpg gateway stop
hermes -p bugbear-rodeo gateway stop

# 2. Backup campaigns
tar -czf ~/backup-campaigns-$(date +%F).tar.gz ~/ttrpg_gm/campaigns/

# 3. Remove Hermes install
rm -rf ~/.hermes

# 4. Reinstall
curl -fsSL https://hermes-agent.nousresearch.com/install.sh | bash

# 5. Recreate profiles
hermes profile create ttrpg
hermes profile create bugbear-rodeo

# 6. Reconfigure (see quickstart guides)

# 7. Restore campaigns
tar -xzf ~/backup-campaigns-*.tar.gz -C ~/ttrpg_gm/

# 8. Sync skills & doctor
./scripts/sync-skills.sh --profile ttrpg
./scripts/sync-skills.sh --profile bugbear-rodeo
./scripts/doctor.sh --campaign my-campaign --profile ttrpg
./scripts/doctor-cozyvtt.sh my-campaign bugbear-rodeo
```

---

## Getting Help

1. **Check the logs first:** `hermes logs errors`
2. **Run doctor:** tells you exactly what's wrong
3. **GitHub Issues:** https://github.com/luckrucksack/ttrpg-gm/issues
4. **Discord/Community:** (if exists)

When filing an issue, include:
- `hermes --version`
- `hermes -p PROFILE config get` (redact secrets)
- `./scripts/doctor.sh` output
- What you were doing when it failed