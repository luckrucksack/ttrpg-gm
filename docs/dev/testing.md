# Testing

One test tree: `tests/`, named in `pytest.ini` as `testpaths`, so a bare `pytest`
and the pre-push gate run the same thing.

```bash
cd ~/ttrpg_gm
python3 -m pytest -q                  # the suite
python3 -m pytest -q tests/test_ir.py # one file
node tests/test_roll.mjs              # the JavaScript checks pytest cannot see
```

## What is in the tree

| File | What it holds |
|---|---|
| `test_ir.py` | the intermediate representation: merge, ids, serialisation |
| `test_pipeline.py` | the PDF pipeline end to end over `adventurekit/fixtures/lantern-keepers.md`, model stubbed |
| `test_render_systems.py` | the renderers against each system profile |
| `test_llm.py` | the key seam and the response faults |
| `test_playkit.py` | the play runtime: visit, ticks, state |
| `test_contract.py` | playkit's fidelity contract |
| `test_systems.py` | the system profiles |
| `test_worldengine.py`, `test_worldengine_cli.py` | the offscreen clock and its CLI |
| `test_bridge_paths.py`, `test_foundry_launcher.py` | the bridge's paths and the Foundry launcher |
| `test_roll.mjs`, `test_no_local_dice.mjs` | the roll composer, and that no vendored file rolls its own dice |
| `read-pack.mjs`, `module_harness.mjs`, `rng_proof.mjs` | helpers the pipeline test and the node checks use |

The suite stubs the model, so nothing in it proves extraction quality. That is
what `evals/` is for, and it runs on demand rather than in the gate:

```bash
python3 -m evals.score      # score the recorded run, no network
python3 -m evals.record     # make a new recording, costs a fraction of a cent
```

## What skips, and why

The pipeline's LevelDB pack test skips itself where the `classic-level` that
ships inside the Foundry app is missing. It runs wherever Foundry is installed,
and says so when it skips rather than passing quietly.

`tests/rng_proof.mjs` is deliberately not part of the gate: it spawns the
vendored Foundry server.

## The doctor is the integration test

```bash
./scripts/doctor.sh --campaign CAMPAIGN [--profile PROFILE]
./scripts/doctor-cozyvtt.sh CAMPAIGN [PROFILE]
```

It checks Hermes, the profile, the model key, the MCP bridge, the table, the
campaign scaffold and worldengine, and it is the only check that needs the live
machine. What each check proves is in `ops/doctor.md`.

## CI

`.github/workflows/tests.yml` runs the same two commands on a clean runner:

```yaml
- run: python -m pytest -q
- run: node tests/test_roll.mjs
```

The doctor does not run there: it needs the live table.

## Manual play testing

The part of a session that no suite covers.

```bash
# Before
./scripts/doctor.sh --campaign my-campaign --profile ttrpg
cat campaigns/my-campaign/offscreen-ledger.md
python3 -m worldengine status my-campaign --npc-memory --location "Benthic Morgue"

# After
python3 -m worldengine tick my-campaign --by 4h --label "Day 1, evening" --append-ledger
python3 -m worldengine experience list my-campaign "Sheriff Potter"
```

| What to watch | Good sign | Bad sign |
|---|---|---|
| Narration | prose, sensory, distinct voices | boxed text, "not X, it's Y" |
| Memory | references past events, location cards | forgets five minutes ago |
| Mechanics | rolls printed, HP and conditions tracked | silent rolls, stale HP |
| The world | NPCs react to flags, the ledger advances | static, nothing offscreen |
| Pacing | the scene moves and tightens | stalls, asks "what do you do?" |
