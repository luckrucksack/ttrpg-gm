# Containers

Every top-level directory answers one question, and a thing is exactly one kind.
This is the page to read before adding a file: it says where the file goes, how
each container is entered, and why the odd ones are the way they are.

## The five kinds

**Source** — tracked code and doctrine the repo exists for. Edit it, test it,
commit it.

**Live state** — the owner's data and the running system's memory: campaigns,
printed module text, the inbox, the events log. Never tracked, never
regenerated, never rewritten by a refactor. If a change could touch it, that is
a question, not a commit.

**Generated** — rebuildable from source at any time. Ignored on purpose. Delete
freely; the build command is the entrance.

**Archive** — a record of what was, kept out of the way and read-only in
practice.

**Docs** — the story, including the story of things that no longer exist.

## The map

| Container | Kind | What it holds | The one entrance | In git |
|---|---|---|---|---|
| `worldengine/` | source | the offscreen clock: tick, events, actor state, NPC memory | `python3 -m worldengine <cmd>` | yes |
| `playkit/` | source | the adventure runtime: the neutral adventure and the play loop | `python3 -m playkit <cmd>` | yes |
| `adventurekit/` | source | a published adventure in, an installable VTT module out | `python3 -m adventurekit <cmd>` | yes |
| `bot/skills/` | source | GM doctrine. This copy is canonical; the profiles link to it | `scripts/sync-skills.sh` | yes |
| `bridge/foundry/` | source | every reader and client that speaks to Foundry | `bash bridge/check.sh`, `python3 bridge/foundry/foundry-call.py` | yes |
| `bridge/systems/` | source | dice, roll requests, the Delta Green rules for the table | `node bridge/systems/cli.mjs` | yes |
| `bridge/ttrpg-gm-bridge/` | source | the module that runs inside Foundry | installed into the world | yes |
| `bridge/cozyvtt/` | source | the CozyVTT MCP bridge, with its own AGENTS.md and pyproject | `scripts/doctor-cozyvtt.sh` | yes, except its venv |
| `bridge/vendor/` | generated | the patched Foundry MCP build | `bash bridge/vendor/setup.sh` | no |
| `scripts/` | source | installers, health checks, the skill sync, the inbox watcher | each script is its own entrance | yes |
| `deploy/` | source | the tracked copy of the launchd jobs | `scripts/install-*.sh` (or `launchctl bootstrap`) | yes |
| `templates/` | source | campaign and CozyVTT scaffolds | copied by the `new-campaign` scripts | yes |
| `tests/` | source | the suite: pytest plus the `.mjs` table tests | `pytest`, `node tests/*.mjs` | yes |
| `docs/` | docs | the story, served by mkdocs | `mkdocs serve` | yes |
| `notes/` | docs | working notes: backlog, future, development | read directly | yes |
| `campaigns/` | live state | every campaign, the events log, skill-sync backups | the GM's own tools | README only |
| `prep/` | live state | printed module text, licensed | `scripts/module-pack.py` | no |
| `adventures/` | live state | the drop folder and its logs | `scripts/adventure-watch.sh` | README and `.gitkeep` only |
| `build/` | generated | adventurekit run output | rerun adventurekit | no |
| `site/` | generated | the built docs | `mkdocs build` | no |
| `backups/` | archive | migration archives from earlier moves | read only | no |

Top-level markdown is a container too, and it has three jobs: `README.md` is the
one way in and says what the project is, `docs/status.md` says what is live right
now, `CHANGELOG.md` says what changed, `AGENTS.md` binds the agent, `mkdocs.yml`
and `pytest.ini` configure the two tools.

## Which containers deserve a tool surface

Three already have one and should keep it: `worldengine`, `playkit` and
`adventurekit` each expose `python3 -m <package>` with subcommands, which is the
right shape for something a human and an agent both drive by hand.

`bridge/foundry/` should not become a package. Its members are standalone
readers whose job is to touch a running Foundry over stdio or LevelDB; wrapping
them in an installable package would add an install step and a version to keep
in step, and buy nothing, because they are always run from a shell against a
live server.

`bridge/systems/` is entered through `cli.mjs` and that is enough. `scripts/` is
a bag of one-shot operator commands and should stay one: each script is its own
entrance, and turning the bag into a framework would make every future one-shot
cost a decision.

## The library and its consumers

`adventurekit` is a library. It turns a source file into an intermediate
representation and a module, and it knows nothing about which campaign, profile,
bot or table it is doing that for. Everything that does know is a consumer:
`playkit` (the play runtime), `bot/` (the doctrine the GM runs on), `scripts/`
(the operator commands), `bridge/` (the table connections) and `evals/` (the
on-demand measurements). A consumer names the campaign and the profile; the
library is told.

The dependency runs one way. A consumer may import the library; the library may
not import a consumer, and it may not hold a campaign name, a profile path or a
home directory of this machine in its source. `tests/test_architecture.py`
enforces exactly that, and it reads the names off the tree, so a campaign added
tomorrow is covered the day its directory appears. Fixtures are exempt: a
recorded answer for a named adventure has to name it.

The seam this replaced: `adventurekit/llm.py` used to open two Hermes profile
`.env` files by name, one of them a bot's. It now reads the environment, or a file
named by `ADVENTUREKIT_ENV_FILE`, or a `.env` beside the package, and the
consumer that knows where this install keeps its key sets that variable.

## Where a new thing goes

A new reader of Foundry: `bridge/foundry/`. A new rule or die type:
`bridge/systems/`. New GM doctrine: `bot/skills/`. A new adventure backend:
`adventurekit/render/`. A one-shot operator command: `scripts/`, with its own
usage line. A scaffold: `templates/`. Something the owner generates by playing:
`campaigns/` or `prep/`, never tracked. Something rebuilt from source: its own
ignored directory plus the script that builds it.

## Retired stays retired

`pipeline/` and `bot/skills/packages/` are gone. The first was five shims that
printed the command that replaced them; the second was a stale second copy of
three skills that the live profile links straight into the repo. Both are in git
if you want to read them, and the story is in `docs/adventure-pipeline.md`.

A shim that prints the new command is a second home for a dead idea, and a
second copy of a skill is a copy that drifts. Neither earns its place; when
something is retired here, the remains go.

## Known drift surfaces

`docs/foundry-operations/` and `bot/skills/foundry-vtt-gm-operations/references/`
carried the same five pages as separate files, and three of them had already
drifted apart. The skill copies are canonical now and the docs pages are
symlinks to them, so the published site and the doctrine the GM reads are one
text. mkdocs follows a symlinked page; the two are checked by `mkdocs build
--strict`. If you edit one of those five pages, you are editing both.

Three documents describe the present: `docs/status.md`, `CHANGELOG.md` and
`notes/`. When they disagree about what is live, `docs/status.md` wins, because
it is the one the next session reads first.

`campaigns/.skill-sync/<timestamp>/` keeps a full copy of the skill tree per
sync and is never pruned, so it grows with every sync. It is backup data inside
the live-state container, and deleting old stamps is safe.

`bridge/cozyvtt/.venv` is a Python environment inside the repo, 3,440 files and
most of `bridge/`'s 152M. It is ignored and recreatable with the CozyVTT
installer; nothing else in the repo depends on it existing.
