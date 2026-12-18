# Running a campaign

One campaign is one adventure. Everyday commands, in the order you use them.

## Make a campaign

```bash
./scripts/new-campaign.sh my-campaign                       # Foundry
./scripts/new-campaign-cozyvtt.sh my-campaign delta-green   # CozyVTT
```

Either one creates `campaigns/my-campaign/` holding that campaign's state: the
clock, what each character remembers, what each place remembers, the offscreen
ledger, and the dossier index. Campaign folders stay out of git and never leave
your machine.

## Around a session

**Before.**

```bash
./scripts/doctor.sh --campaign my-campaign --profile ttrpg
cat campaigns/my-campaign/offscreen-ledger.md
python3 -m worldengine status my-campaign --npc-memory --location "Benthic Morgue"
```

The doctor proves the stack is healthy. The ledger tells you what moved while you
were away. The status line shows what the people at your opening location
remember.

**During.** Play, as usual: `hermes -p ttrpg`.

**After, at a scene break.**

```bash
# Move the clock forward. Fires due events, records what happened, writes the ledger.
python3 -m worldengine tick my-campaign --by 4h --label "Day 1, midnight" --append-ledger

# Add something by hand if the game master missed it.
python3 -m worldengine experience add my-campaign "Sheriff Potter" \
  "Heard from Hayes about federal interest" --type hearsay --consequence high \
  --flag-name feds_asking_water

# If you pulled repo updates, refresh the rules.
./scripts/sync-skills.sh --profile ttrpg
```

## People

```bash
python3 -m worldengine actor add my-campaign "Agent Torres" --kind npc --state UNREVIEWED
python3 -m worldengine actor set my-campaign "Agent Torres" --state ACTIVE \
  --where "Benthic Morgue" --wants "Investigate the water supply"
python3 -m worldengine experience add my-campaign "Agent Torres" \
  "Saw the player at the morgue" --type direct --consequence medium
python3 -m worldengine experience list my-campaign "Agent Torres" --limit 10
```

## Events

```bash
# Happens at a set time
python3 -m worldengine event add my-campaign --at "2017-03-08T06:00" \
  --text "Cleanup crew arrives and starts destroying evidence" --actor "world" \
  --owed --payoff "Player sees the trucks"

# Happens when a flag is raised
python3 -m worldengine event add my-campaign --when-flag feds_asking_water \
  --text "Security locks the facility down" --actor "Security Chief Bostwick"

python3 -m worldengine event list my-campaign
```

## What the table is owed

An event marked `owed` becomes a debt to the story, tracked until it is paid off.

```bash
python3 -m worldengine status my-campaign            # what is owed
python3 -m worldengine converge pay my-campaign cv-0001   # the player met it
python3 -m worldengine converge drop my-campaign cv-0002  # it no longer fits
```

## Backups

There is no copy anywhere but your machine.

```bash
tar -czf ~/backups/ttrpg-campaign-$(date +%F).tar.gz ~/ttrpg_gm/campaigns/
```

## Moving to another machine

1. Copy `campaigns/my-campaign/` across.
2. Clone this repo there.
3. Run `sync-skills.sh` for the profile.
4. Run the doctor. It should pass.
5. Play.

The repo is the part you share. Campaigns are the part you keep.
