# AI Game Master for Published Adventures

Play the adventures you already own with an AI game master. It reads the module,
runs it as written, narrates, voices the characters, rolls real dice, and
remembers what happened. It runs on your own computer.

A session costs a few cents. The software is free. You bring the adventure.

---

## Start here

1. **[Set up the game master](quickstart.md)** — from nothing to playing, one
   step at a time, for both tables.
2. **[Interactive setup wizard](setup-wizard.html)** — the same steps, with each
   one checked as you go. Open it in a browser.
3. **[Troubleshooting](reference/troubleshooting.md)** — when something does not
   work.

---

## What you need

- A computer (Mac, Linux, or Windows with WSL2).
- An adventure you own.
- Foundry VTT (one-time $50) or CozyVTT (free).
- A free OpenRouter account for the model.

---

## Choosing a table

Foundry VTT gives you the best maps, lighting and sheets, and the largest module
library. CozyVTT is free and open source, and does everything this system needs.
The game master works the same either way. Use whichever you have.

---

## Beyond the basics

This documentation is written for two readers. If you only want to play, the
setup guide is all you need. The rest is here for when you want to look under the
hood.

- **How it works** — [architecture](architecture/overview.md),
  [the offscreen clock](architecture/worldengine.md),
  [memory](architecture/memory.md).
- **Running a game** — [campaigns](ops/campaigns.md),
  [health checks](ops/doctor.md), [syncing skills](ops/sync-skills.md).
- **Adding content** — [game systems](dev/game-systems.md),
  [the adventure pipeline](adventure-pipeline.md).
- **Command reference** — [worldengine](reference/worldengine-cli.md),
  [Hermes](reference/hermes-commands.md),
  [configuration](reference/configuration.md).
- **[Why it is built this way](philosophy.md)**
- **[License](license.md)**
