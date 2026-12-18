# How it works

Six pieces, each one you can check on its own.

- **Hermes Agent** — the AI runtime. Holds the conversation, calls the model,
  runs tools.
- **The table** — Foundry VTT or CozyVTT. Maps, tokens, character sheets, and the
  adventure text in its journals.
- **The bridge** — a small server that lets Hermes read and change the table.
- **Worldengine** — the offscreen clock. Tracks fictional time, fires scheduled
  events, advances what the people you cannot see are doing.
- **Memory** — what each character and each place remembers.
- **Doctrine skills** — the game master's rules for writing, voicing and running
  a table.

## A turn at the table

1. You say what your character does.
2. Hermes sends it to the model along with the scene, what the present characters
   remember, and what is known about this place.
3. The model decides on an action and calls a tool on the table or the clock.
4. The tool answers: the item was there, or was not, or something else happened.
5. The model narrates the result.
6. You answer. It repeats.

## Between scenes

```bash
python3 -m worldengine tick my-campaign --by 4h --label "Day 1, evening" --append-ledger
```

The clock moves forward, anything due now happens, the people who were not in the
scene act on what they know, and the ledger records what changed. You read the
ledger to see what happened while you were away.

## Four decisions worth knowing

**Time only moves when you ask.** There are no background threads. The clock is
the story's clock, not your computer's.

**The model writes events; the engine only fires them.** Nothing simulates on its
own. A scheduled event goes off when its time comes; a reaction goes off when its
trigger is met. Both were written down in advance.

**Places remember.** Every event is recorded at the place it happened. When you
return somewhere, the game master reads what that place holds. Nobody has to
remember to remember.

**State is not hidden.** Every roll is printed, every action is logged with a
reason, and the health check is the same one you can run before any session.

## Profiles and campaigns

- A **profile** is one isolated AI: its own settings, rules and memory. This repo
  uses `ttrpg` for Foundry and `bugbear-rodeo` for CozyVTT.
- A **campaign** is a folder under `campaigns/` holding one adventure's state.
- A **game system** is the rule set: Delta Green, Call of Cthulhu, D&D. It comes
  as a Foundry module or a CozyVTT JSON file.

Both profiles share the same rules, synced from this repo, and the same campaign
format.

## Checking it

```bash
./scripts/doctor.sh --campaign my-campaign --profile ttrpg
./scripts/doctor-cozyvtt.sh my-campaign bugbear-rodeo
```

These check that Hermes is installed, the profile exists, the model is set, the
bridge answers, the table responds, the campaign folder is present, the clock
runs, and the rules are synced.

## Adding things

**A game system for CozyVTT:** add a JSON file under
`templates/cozyvtt/game-systems/`, import it in the CozyVTT admin, and make a
campaign with it. The game master needs no changes.

**A game system for Foundry:** install the system's Foundry module and check the
bridge can read its actors, items and journals.

**A new table:** write a bridge that exposes actors, items, journals, scenes,
dice and chat. The game master uses the same tool names for any table.
