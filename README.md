# AI Game Master for Published Adventures

Play the adventures you already own with an AI game master. It reads the module,
runs it as written, narrates, voices the characters, rolls real dice, and
remembers what happened. It runs on your own computer.

A session costs a few cents. The software is free (MIT). You bring the adventure.

---

## What it does

Hand it a published adventure you bought, Delta Green, Call of Cthulhu, D&D or
similar, and it runs the table for you:

- Reads the module and follows it as written.
- Narrates in prose instead of reading boxed text aloud.
- Voices every named character, each with their own memory of you.
- Rolls real dice on your character sheet and tracks hit points, sanity and will
  honestly, in the open.
- Keeps the world moving between sessions, so the people you ignored are still
  doing things when you come back.

It is built for one player and one game master. It works with a group too.

---

## What you need

- A computer. Mac, Linux, or Windows with WSL2.
- An adventure you own. Buying it is what makes its text readable to the AI.
- One of the two tables below.
- A free OpenRouter account for the model. The free tier is enough to try it,
  and a few dollars a month covers regular play.

Optional: a second machine (an old laptop or a mini PC) to leave running as the
table, so your main computer stays yours.

---

## Pick a table

**Foundry VTT.** A one-time $50 license. The best maps, lighting and character
sheets, and the biggest library of community modules. Choose this if you already
own it.

**CozyVTT.** Free and open source. Basic maps, tokens, sheets and dice, and it
does everything this system needs. Choose this if you do not want to spend
anything to get started.

The game master works the same either way. Use whichever you have.

---

## Start here

The **[setup guide](docs/quickstart.md)** goes from nothing to playing, one step
at a time, for both tables.

If you would rather have each step checked as you go, open
`docs/setup-wizard.html` in a browser.

This README is the way into the repository. `docs/status.md` says what is live
right now, `CHANGELOG.md` says what changed, and a session that is about to run
the game starts at `docs/ops/session-start.md`.

---

## How it works

Your computer runs two things. Hermes is the AI runtime, and a small bridge that
lets it read and change your table. The game master reads the adventure from the
table's own journals, so it sees the text you paid for. Dice are rolled for real
and printed in the log, and every action is recorded, so you can look back at any
session and see exactly what happened.

There is no service to sign up for and no server we control. Your campaigns stay
on your machine and never enter this repository.

---

## Proven on

- **Delta Green: Extremophilia** (running)
- **Delta Green: Convergence** (finished)

The engine is not tied to one game system. Delta Green is simply the one it has
been tested on most.

---

## What is in this repository

Three libraries, one job each. `adventurekit` reads an adventure you own and
turns it into a module your table can import. `playkit` runs it: the scenario,
the state, the loop that walks from scene to scene. `worldengine` keeps the world
moving while you are not playing. Around them sit the parts that know about you:
`bot/skills/` is the game master's doctrine, `bridge/` is how it reaches Foundry
or CozyVTT, `scripts/` installs and checks the whole thing, `templates/` is what
a new campaign starts from, and `campaigns/` is your own data, kept out of git.
`docs/dev/layout.md` is the map, entry by entry, if you want the whole shape at
once.

---

## License

MIT. Use it however you like.

The adventures themselves are not included. Buy them from their publishers. This
project runs them; it does not redistribute them.
