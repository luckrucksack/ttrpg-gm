# Review brief — the TTRPG gaming system

This is a tabletop roleplaying system built to be run by an AI game master against a live Foundry VTT server: a bridge from the agent to Foundry, an adventure-authoring kit, a play kit, campaign data, and a set of agent skills that carry the actual game-mastering doctrine.

Read locally at `/Users/chriscoon/ttrpg_gm`, or over the web at `https://github.com/luckrucksack/ttrpg-gm`.

## Reading order

1. `START-HERE.md`, `STATUS.md`, `README.md`, `AGENTS.md` — the owner's standing rules bind any agent working here, and are worth reading as a design document in their own right.
2. `docs/` — the design and operations documentation.
3. `bridge/` — the Foundry MCP bridge. `bridge/check.sh` is the proof it works: Foundry answers, the secret exists, credentials authenticate, the tool server registers its tools.
4. `adventurekit/` and `playkit/` — how an adventure is authored and how a session is run.
5. `bot/skills/` and the profile skills — the game-mastering doctrine: narration, NPC dossiers, pacing, prohibitions, voice.
6. `campaigns/` — real campaign state. Sample it for shape, not for content.

## What to answer

- Impressions, observations, opinions, suggestions, prescriptions, and an overall feeling.
- Is it elegant, efficient, modern, functional?
- Are there obvious tells that it was vibe coded?
- Is it actually cutting edge for a tabletop system run by an AI, or a well-dressed chatbot with dice?
- Would a friend with thirty years of coding experience think it is cool?

Do not flatter. Quote files and lines when you make a claim. Judge the system as a system: how the doctrine, the tools and the campaign state fit together, and where the joints are weak.
