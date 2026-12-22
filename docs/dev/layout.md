# Repository layout

The map: every top-level entry, what it is for, and what depends on what. Checked
against the tree on 2026-12-21, and `tests/test_repo_map.py` fails when a
directory here stops existing or a new one appears unnamed, so this page cannot
drift the way its predecessor did. What each entry *kind* means, and which kinds
deserve a tool surface, is `docs/architecture/containers.md`.

## The shape

Three libraries sit in the middle, one per job: `adventurekit` reads a published
adventure, `playkit` runs it at the table, `worldengine` keeps the world moving
between sessions. Everything around them is a consumer (it names the campaign,
the profile and the table) or data (what playing produces). A consumer may import
a library; a library imports no consumer and names no campaign.
`tests/test_architecture.py` enforces that.

## Top level

| Entry | What it is | What it uses | What uses it |
|---|---|---|---|
| `adventurekit/` | library: a source file becomes an intermediate representation, then a module a table can import | the standard library, and node for the LevelDB pack writer | `scripts/`, `evals/`, the doctrine that runs it |
| `playkit/` | library: the play runtime. Scenario, play state, the visit loop, the table seam | nothing outside itself | `scripts/new-campaign.sh`, the doctrine, the campaign directory |
| `worldengine/` | library: the offscreen clock. Events, actors, convergence, experiences | its own store | `scripts/`, the doctrine, the campaign directory |
| `bot/` | the game master's doctrine: skills, references, and the two scripts that index them | nothing at run time | the Hermes profiles, through `scripts/sync-skills.sh` |
| `bridge/` | the table connections: Foundry, CozyVTT, the system packs, the vendored patch | a live table, node | the Hermes profile's MCP config, `scripts/doctor.sh`, `bridge/check.sh` |
| `scripts/` | operator commands: installers, doctors, scaffolds, the inbox watcher | the three libraries, `templates/` | a person at a shell, launchd, the doctrine |
| `templates/` | starting points: a campaign folder, a CozyVTT campaign | nothing | `scripts/new-campaign.sh`, `scripts/new-campaign-cozyvtt.sh` |
| `tests/` | the suite: one tree, named by `pytest.ini` | every library | `pytest`, the pre-push gate, CI |
| `evals/` | the on-demand real-model measurement, deliberately outside the gate | `adventurekit` | a person, when extraction quality is the question |
| `docs/` | this documentation, served by mkdocs | the tree it describes | `site/`, a reader |
| `site/` | generated: the built documentation | `docs/`, `mkdocs.yml` | a browser, the published site |
| `campaigns/` | live state: each campaign's scenario, state, cards and notes | the GM's tools | the doctrine, `playkit`, `worldengine`, `adventurekit --campaign` |
| `prep/` | live state: printed module text, licensed, never tracked | `scripts/module-pack.py` | the GM, at a scene break |
| `adventures/` | live state: the drop folder an adventure lands in, and its logs | `adventurekit inbox` | `scripts/adventure-watch.sh`, launchd |
| `build/` | generated: what a pipeline run wrote | `adventurekit` | a person reading `GAPS.md` before a run |
| `backups/` | archive: migration archives and pre-repair copies | nothing | a person recovering something |
| `notes/` | working notes: backlog, future, research | nothing | a person, and the next session |
| `deploy/` | launchd plists for the Foundry host and the event watcher | a Mac | `scripts/install-foundry-host.sh` |

Root files: `README.md` is the one way in, `docs/status.md` says what is live
right now, `CHANGELOG.md` says what changed, `AGENTS.md` binds an agent working
here, and `mkdocs.yml` and `pytest.ini` configure the two tools.

## One pattern per kind

- **A library** is `python3 -m <package>`: argparse with subcommands, `main() ->
  int`, `raise SystemExit(main())`. `adventurekit`, `playkit` and `worldengine`
  are all this shape.
- **An operator command** is `scripts/<verb>-<thing>.sh`: a bash script that is
  its own entrance and prints its own usage. `install-*.sh` installs,
  `doctor*.sh` checks, `new-campaign*.sh` scaffolds, and the rest do one thing
  each.
- **A python helper in `scripts/`** has the same CLI shape as a library:
  argparse with subcommands, `main() -> int`, `raise SystemExit(main())`.
- **A test** lives in `tests/`, is named `test_<subject>.py`, and is found by
  `pytest.ini`. A package does not keep its own test directory.

## Adding a skill

1. Write `bot/skills/<name>.md`, or `bot/skills/<name>/SKILL.md` when it needs
   reference files beside it.
2. Run `scripts/sync-skills.sh`. It globs the directory, so there is no list to
   edit; `--check` reports drift without changing anything.
3. The profile links to the repo copy, so the repo is the only place the text
   lives.
