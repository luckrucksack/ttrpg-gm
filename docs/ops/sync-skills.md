# Syncing Skills

The repo is the source of truth. Profiles copy skills from the repo.

---

## How It Works

```
~/ttrpg_gm/bot/skills/          →  ~/.hermes/profiles/PROFILE/skills/ttrpg/
    ttrpg-ai-gm/                    ttrpg-ai-gm/
    ttrpg-campaign-tools/           ttrpg-campaign-tools/
    ttrpg-dialogue-craft/           ttrpg-dialogue-craft/
    ...                             ...
```

**One-way copy:** Repo → Profile. Profile changes are overwritten.

---

## sync-skills.sh

```bash
# Sync all doctrine skills to a profile
./scripts/sync-skills.sh --profile PROFILE
```

### What It Does

1. Reads `bot/skills/` for directories matching `ttrpg-*` and `foundry-vtt-gm-operations`
2. Copies each to `~/.hermes/profiles/PROFILE/skills/ttrpg/`
3. Backs up existing profile skills to `campaigns/.skill-sync/TIMESTAMP/`
4. Reports which skills synced

### Example Output

```
profile: ttrpg
  synced ttrpg/ttrpg-ai-gm
  synced ttrpg/ttrpg-campaign-tools
  synced ttrpg/ttrpg-dialogue-craft
  synced ttrpg/ttrpg-foundry-bridge
  synced ttrpg/ttrpg-narrator
  synced ttrpg/ttrpg-owner-directives
  synced ttrpg/ttrpg-prep
  synced ttrpg/ttrpg-prohibitions
  synced ttrpg/ttrpg-screen-ops
  synced ttrpg/ttrpg-voice-directive
  synced ttrpg/ttrpg-vtt-table
  synced ttrpg/foundry-vtt-gm-operations
  synced ttrpg/ttrpg-npc-dossiers
  synced ttrpg/ttrpg-world-engine
backups: campaigns/.skill-sync/20261217-145927
```

---

## When to Sync

| Trigger | Command |
|---------|---------|
| After `git pull` | `./scripts/sync-skills.sh --profile ttrpg` |
| After editing skills in repo | `./scripts/sync-skills.sh --profile ttrpg` |
| After Hermes update | `./scripts/sync-skills.sh --profile ttrpg` |
| Before play session | `./scripts/sync-skills.sh --profile ttrpg` |
| For CozyVTT profile | `./scripts/sync-skills.sh --profile bugbear-rodeo` |

---

## Doctor Catches Drift

```bash
./scripts/doctor.sh --campaign my-campaign --profile ttrpg
```

If skills diverged:
```
FAIL installed skills drifted from the repo
```

Fix:
```bash
./scripts/sync-skills.sh --profile ttrpg
```

---

## Permission Issues (Fixed)

If you see:
```
cp: .../SKILL.md: Permission denied
```

The profile directory has root-owned files from an old Hermes version. Fix:
```bash
rm -rf ~/.hermes/profiles/PROFILE/skills/ttrpg/ttrpg-world-engine
./scripts/sync-skills.sh --profile PROFILE
```

---

## Multiple Profiles

```bash
# Sync all at once
for p in ttrpg bugbear-rodeo; do
  ./scripts/sync-skills.sh --profile $p
done
```

Each profile gets its own copy. Changes to one don't affect others.

---

## What Gets Synced

| Source | Destination |
|--------|-------------|
| `bot/skills/ttrpg-ai-gm/` | `~/.hermes/profiles/PROFILE/skills/ttrpg/ttrpg-ai-gm/` |
| `bot/skills/ttrpg-campaign-tools/` | `.../ttrpg-campaign-tools/` |
| `bot/skills/ttrpg-dialogue-craft/` | `.../ttrpg-dialogue-craft/` |
| `bot/skills/ttrpg-foundry-bridge/` | `.../ttrpg-foundry-bridge/` |
| `bot/skills/ttrpg-narrator/` | `.../ttrpg-narrator/` |
| `bot/skills/ttrpg-owner-directives/` | `.../ttrpg-owner-directives/` |
| `bot/skills/ttrpg-prep/` | `.../ttrpg-prep/` |
| `bot/skills/ttrpg-prohibitions/` | `.../ttrpg-prohibitions/` |
| `bot/skills/ttrpg-screen-ops/` | `.../ttrpg-screen-ops/` |
| `bot/skills/ttrpg-voice-directive/` | `.../ttrpg-voice-directive/` |
| `bot/skills/ttrpg-vtt-table/` | `.../ttrpg-vtt-table/` |
| `bot/skills/foundry-vtt-gm-operations/` | `.../foundry-vtt-gm-operations/` |
| `bot/skills/ttrpg-npc-dossiers/` | `.../ttrpg-npc-dossiers/` |
| `bot/skills/ttrpg-world-engine/` | `.../ttrpg-world-engine/` |

---

## Backups

Every sync creates a timestamped backup:
```
campaigns/.skill-sync/20261217-145927/
  ttrpg/
    ttrpg-ai-gm/
    ...
```

To restore:
```bash
cp -r campaigns/.skill-sync/20261217-145927/ttrpg/* ~/.hermes/profiles/ttrpg/skills/ttrpg/
```

---

## CI Check

GitHub Actions runs doctor on push, which fails on skill drift. The fix is always `sync-skills.sh`.