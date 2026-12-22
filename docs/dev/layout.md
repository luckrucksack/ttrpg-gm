# Repository layout

The map: every top-level entry, what it is for, how it is entered, and what
depends on what. Checked against the tree on 2026-12-21, and
`tests/test_repo_map.py` fails when a directory here stops existing or a new one
appears unnamed, so this page cannot drift the way its predecessor did. What the
*kinds* mean, and which kinds deserve a tool surface, is
`docs/architecture/containers.md`.

## The shape

Three libraries sit in the middle, one per job: `adventurekit` reads a published
adventure, `playkit` runs it at the table, `worldengine` keeps the world moving
between sessions. Everything around them is a consumer (it names the campaign,
the profile and the table) or data (what playing produces). A consumer may import
a library; a library imports no consumer and names no campaign.
`tests/test_architecture.py` enforces that.

## Top level

| Entry | Kind | What it is | Entered by | What uses it | In git |
|---|---|---|---|---|---|
| `adventurekit/` | source | library: a source file becomes an intermediate representation, then a module a table can import | `python3 -m adventurekit <cmd>` | `scripts/`, `evals/`, the doctrine | yes |
| `playkit/` | source | library: the play runtime. Scenario, play state, the visit loop, the table seam | `python3 -m playkit <cmd>` | `scripts/new-campaign.sh`, the doctrine | yes |
| `worldengine/` | source | library: the offscreen clock. Events, actors, convergence, experiences | `python3 -m worldengine <cmd>` | `scripts/`, the doctrine | yes |
| `bot/` | source | the game master's doctrine: skills, references, the two scripts that index them | `scripts/sync-skills.sh` | the Hermes profiles, which link to this copy | yes |
| `bridge/` | source | the table connections: Foundry, CozyVTT, the system packs, the vendored patch | `bash bridge/check.sh` | the profile's MCP config, `scripts/doctor.sh` | yes, except the venv and the vendored tree |
| `scripts/` | source | operator commands: installers, doctors, scaffolds, the inbox watcher | each script is its own entrance | a person at a shell, launchd, the doctrine | yes |
| `templates/` | source | starting points: a campaign folder, a CozyVTT campaign | copied by the `new-campaign` scripts | `scripts/new-campaign*.sh` | yes |
| `tests/` | source | the suite: one tree, named by `pytest.ini` | `pytest`, `node tests/*.mjs` | the pre-push gate, CI | yes |
| `evals/` | source | the on-demand real-model measurement, deliberately outside the gate | `python3 -m evals.score` | a person, when extraction quality is the question | yes |
| `docs/` | docs | this documentation, served by mkdocs | `mkdocs serve` | `site/`, a reader | yes |
| `site/` | generated | the built documentation | `mkdocs build` | a browser, the published site | no |
| `campaigns/` | live state | each campaign's scenario, state, cards and notes | the GM's own tools | the doctrine, `playkit`, `worldengine` | README and named files only |
| `prep/` | live state | printed module text, licensed | `scripts/module-pack.py` | the GM, at a scene break | no |
| `adventures/` | live state | the drop folder an adventure lands in, and its logs | `scripts/adventure-watch.sh` | `adventurekit inbox`, launchd | README and `.gitkeep` only |
| `build/` | generated | what a pipeline run wrote | rerun `adventurekit` | a person reading `GAPS.md` before a run | no |
| `backups/` | archive | migration archives and pre-repair copies | read only | a person recovering something | no |
| `notes/` | docs | working notes: backlog, future, research | read directly | a person, and the next session | yes |
| `deploy/` | source | the tracked copy of the launchd jobs | `scripts/install-foundry-host.sh` | `launchctl` | yes |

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
