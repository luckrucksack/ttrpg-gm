# The adventure pipeline

A published adventure goes in, an installable module comes out, and every named
person in the book gets a voice card without anyone remembering to ask for one.

One command:

```
python3 -m adventurekit convert "adventures/inbox/Some Book.pdf" --system deltagreen --backend foundry
```

Or drop the file in `adventures/inbox/` and walk away. `scripts/install-adventure-watch.sh`
installs a launchd job that watches that directory and runs the same command when
it changes. The job picks its own interpreter, waits its turn, and says which
interpreter it used.

This replaces `pipeline/ingest.py`, `pipeline/import_foundry.py`,
`pipeline/ingest_cozyvtt.py`, `pipeline/import_cozyvtt.py` and
`scripts/pdf-to-cozyvtt.sh`. Those were two parallel pipelines with separate
readers, prompts, model ids and truncation bugs. The retired modules were kept
for a while as shims that printed the new command; they are gone now, and git
holds the story.

## The shape

Four stages, one intermediate representation, backends behind one seam. It is the
same shape as `playkit/`: the IR is the contract, and adding a virtual table
means adding one module in `render/` plus one line in its registry.

```
source  ->  extract  ->  enrich  ->  render
 pages       IR          cards       module
                        cast index   pack
                        scene graph  import plan
```

Each stage writes its artifact under `build/<name>/` and records in `run.json`
which source hash it consumed. A failure at stage three does not throw away
stages one and two: `--from enrich` picks up where it stopped, and `--only
extract` runs one stage alone. Nothing is recomputed if its artifact is on disk
and its input hash is unchanged. For extraction that input hash is the text of
the chunk itself, not of the file it came from, so repairing some pages re-reads
those pages and leaves the rest of the book alone.

### source — `adventurekit/source.py`

Reads the file page by page. PDF through `pymupdf`, markdown, text and HTML
directly. The page number travels with the text from here on, because it is the
only provenance that matters when someone later asks where a fact came from.

**A page that is a picture is read from the picture.** A scanned book has pages
with no text layer at all, and they used to arrive as empty pages and then as gaps.
Where a page holds too little text for the layer to be trusted, the page is rendered
and read with the on-device OCR reader, and the reading is kept only when it found
more than the layer did: a map or an illustration comes back as the same noise either
way, and that noise is worse than an empty page. The count of pages read this way is
reported, and with no reader on the machine the run says so rather than staying
quiet. A source with no title of its own is named after its file, so a build never
calls a book Untitled.

### extract — `adventurekit/extract.py`, `adventurekit/llm.py`

Chunked extraction, one artifact per chunk (`extract/chunk-000.json`), each
stamped with the hash of the text it read. Chunking is why the old 60,000
character truncation is gone: a long book is read in pieces and merged, and the
merge collapses a person who appears in three chapters into one record.

The model is asked for JSON and gives JSON. `adventurekit/llm.py` is stdlib only
and talks to OpenRouter directly, so the pipeline has no dependency on an SDK
being installed in whatever python runs it. `Completer` is the seam: the tests
pass a stub and run the whole pipeline with no network.

**The budget holds the thinking and the answer together.** The model is a
reasoning model, and on this route the tokens it spends thinking are billed
against `max_tokens`; a cap on that thinking is accepted and then ignored.
Measured on a 23,000-character chunk of a setting book: at 8,000 the entire budget
went on reasoning and the answer arrived empty, at 16,000 it answered in full, and
an unused ceiling costs nothing. The old default of 8,000 therefore turned every
chunk into a gap, because the retries hit the same wall, and the run finished
reporting success with an empty extraction. `DEFAULT_MAX_TOKENS` is now well clear
of the measured need, and `read_completion` reports truncation as the budget it is
rather than as a model that said nothing.

What the model returns is not trusted. Numbers that come from a printed stat
block are kept verbatim and separately from the narrative fields, and a fact with
no page behind it is marked inferred.

### enrich — `adventurekit/enrich.py`

Three things derived from the printed text, not from a template:

- a **voice card** for every named person, scored on the five axes against
  `bot/skills/references/big-five-voice-cards.md`
- a **cast index**: who appears in which scene, and who is named but never placed
- a **scene graph**: the clues each scene holds and the scenes they point at

The card markdown is byte-for-byte the format `scripts/voice-cards.py` already
parses. That was a deliberate choice: a generator with its own format would
produce cards the existing validator rejects and the existing reader cannot
print. Existing cards are never overwritten — the generator appends only people
who have no card yet, so a hand-edited card survives a re-run.

### render — `adventurekit/render/`

`RenderResult` in, files out, no shared state, the same seam shape as
`playkit/backend.py`.

The **Foundry** backend writes a module directory with a `module.json` and a
compendium pack of type `Adventure` — the pack type Foundry's own importer
consumes. Importing it creates the scenes, journals, actors, items, tables and
folders in one click, the way a sold module is imported. The document shapes come
from two authorities rather than from memory: Foundry's own
`common/documents/adventure.mjs` and the shape of a real sold pack read out of a
LevelDB copy.

The **CozyVTT** backend renders a campaign scaffold, a JSON document set and a
printed import plan naming the bridge calls in order. It does not perform the
import, because CozyVTT is a live server and a renderer that also wrote to it
could not be re-run.

Adding a backend is one module and one registry line:

```python
# adventurekit/render/myvtt.py
def render(adventure, out_dir, options) -> RenderResult: ...
```

```python
# adventurekit/render/__init__.py
BACKENDS = {"foundry": ..., "cozyvtt": ..., "myvtt": ...}
```

Nothing in `source.py`, `extract.py` or `enrich.py` changes, and no backend sees
another backend's output.

## Adding a game system

One file: `adventurekit/systems.py`. A `SystemProfile` says the Foundry system
id, the actor type, the item types, whether stats are rolled on a d100 or a d20,
and the stat block shape the extractor should look for. Extraction, enrichment
and every renderer are system-blind.

## What a PDF cannot give you

A published PDF carries prose and printed numbers. It does not carry a map as
geometry, and it does not carry art at all.

So these are recorded as gaps and never invented:

- **map images**, when a map is printed as a picture in the book
- **walls, lights and token placement** — geometry is not in the text
- **token and handout art** — the publisher ships those as image files
- **stat blocks the book does not print**, for people who only get a mention

Every gap lands in `build/<name>/GAPS.md` and in the module's `MANIFEST.md`, with
what is missing, where in the book it belongs, and why it could not be produced.
`GAPS.md` is the file to read before running the thing. A module that imports
cleanly and has fourteen gaps is honest; a module with invented wall geometry
would be a lie the table discovers in play.

## A hole is not an empty result

Gaps are expected. A stage doing *less than its whole job* is not, and the two are
tracked separately, because the failure that matters is the one that looks like
success.

The case this exists for: a chunk whose answer came back unparseable was recorded
in the stage's notes, dropped, and the run still reported `done`. The module came
out empty, the drop folder moved the file into `done/`, and nothing anywhere said
the book had not been read. A missing chunk is a missing chapter, and it has to be
as loud as a missing map.

So each stage reports a status of `done`, `reused` or `partial`, and a run is
`ok` only when no stage is partial:

- a chunk that produces nothing, after three attempts, is named in `GAPS.md` and
  in the module's `MANIFEST.md`, and makes the extraction partial
- JSON that parses and describes nothing counts as producing nothing. It is the
  same hole with a better disguise
- a voice card the structural checks refuse is not written at all. It used to be
  written with a note, which put a card the pipeline knew was broken into the
  campaign file; a score that could not be read used to become a middle 3, which
  put a number on the card that nobody had read
- a card batch that never answers names every person in it as having no card
- a compendium pack that cannot be written (no Foundry library on this machine)
  leaves the documents in `pack-documents.json`, drops the `packs` entry from
  `module.json` so Foundry never shows a pack that is not there, and records why

`convert` exits non-zero when a run is not `ok`, and the drop folder moves the
file to `inbox/failed/` rather than `done/`. A stage that is partial is never
reused: the next run redoes it, so a second attempt at the same file heals the
hole instead of baking it in.

Malformed answers are retried three times before any of that, because a model
that returns unparseable JSON usually returns parseable JSON when asked again.

## One run at a time, in an interpreter that can read the book

The drop folder has two failure modes that only show up once it runs unattended,
and both were found by watching it do exactly that.

**Two runs over one file.** launchd fires the watcher when the watched directory
changes, and moving a converted file into `done/` is a change, so a second run
starting while the first is still working is the normal case. Observed live: the
watcher and a hand-run command both converted the same PDF and the second died in
`shutil.move` with `FileNotFoundError`, because the first had already moved it.
`inbox.run()` now takes an exclusive lock for the whole run, waiting up to
`LOCK_WAIT_SECONDS` and saying so loudly if it never gets in. The lock file lives
beside the inbox, never inside it, because a file appearing in the watched
directory is the thing that starts a run. The move itself reports a file that
went away instead of raising, so one file nobody wants cannot abort a run.

**The wrong python.** launchd gives a job almost no environment, and this machine
has more than one `python3` with different packages: Homebrew's 3.15 is first on
a stock `PATH` and cannot `import pymupdf`, while `/usr/local/bin/python3` (3.14)
can. The watcher used to inherit whichever one `PATH` found, so a PDF dropped in
the folder failed there while the identical command worked by hand, and a
markdown file hid it because markdown needs no PDF reader. `scripts/pick-python.sh`
holds one resolver, sourced by the watcher and by `scripts/doctor.sh`: it tests the
candidates for both capabilities the pipeline needs, the chosen one goes in the log,
and a machine with none of them refuses to run rather than converting with a reader
that cannot do the job. `pick_python_gaps` names which capability a candidate is
missing, so a refusal says the gap instead of the symptom.
`adventurekit doctor` prints
`sys.executable` beside the version for the same reason: "3.14.0" alone cannot
tell you whether the run you are looking at is the run you tested.

**The python that trusts nothing.** The second capability was found the same way,
by watching a run. A python.org framework interpreter ships no CA bundle of its
own: its default path points at a certifi bundle that exists only once
`pip install certifi` has put one there. Until then every model call fails with
`CERTIFICATE_VERIFY_FAILED`, and because that failure is caught per chunk and
recorded as a gap, the run finishes reporting success with an empty extraction and
no error line anywhere. The resolver now tests for a populated trust store as well,
and it tests it offline, so an offline machine still converts.

`adventurekit.llm` resolves trust for itself as well, in the order the resolver
prefers: whatever the interpreter already trusts, then certifi, then
`SSL_CERT_FILE`, then the bundle the platform ships. A candidate that exists but
will not load is skipped rather than fatal. That covers a caller that never goes
through the resolver, and `adventurekit doctor` prints the store it resolved under
`ca_source`.

## The IR

`adventurekit/ir.py` is the contract, and it is VTT-neutral: metadata, chapters
and areas, scenes, journal entries with page structure, NPCs with printed
statblocks, items, roll tables, handouts.

Two rules hold everywhere in it.

**Absence is absent.** There is no empty-string placeholder and no `null` default
that reads as "no difference here". A field that is not there was not in the
source. A record that gains a dimension states its value, so a missing key never
silently means "nothing to say".

**Every fact carries provenance.** Printed page, printed heading, and where it
matters the quoted fragment. An `inferred` flag marks material the pipeline added
rather than read.

Ids are derived from printed names (`sha256` prefix), so re-importing an
adventure updates the documents it made instead of duplicating them.

## Tests

```
python3 -m unittest discover -s adventurekit/tests -t .
```

The fixture is `adventurekit/fixtures/lantern-keepers.md`, this repo's own prose,
and the suite runs the whole pipeline over it: real source reader, real IR, real
Foundry renderer, real LevelDB pack writer, and the real `scripts/voice-cards.py`
parser reading back the card file the pipeline wrote. Only the model is stubbed,
because only the model needs a network.

The pack test reads the pack back out of LevelDB with `adventurekit/tests/read-pack.mjs`.
A pack that was written is not a pack that can be read, and only the second one
matters.

### What a stubbed model cannot tell you

A stub was written to pass, so it cannot say whether extraction is any good. That
is a separate, on-demand check, outside the three test trees the pre-push gate
runs:

```
python3 -m evals.record     # once: one real run, recorded; needs a key, costs a fraction of a cent
python3 -m evals.score      # any time: replays the recording, no network, no key
```

`evals.record` writes the prompts, the answers and the token usage to
`adventurekit/fixtures/recorded/<fixture>/`; `evals.score` sends those answers back
through the real stages and prints checks passed, pass rate and the cost of the
recorded calls, per stage. Re-record when a prompt changes: the recording is a
fact about one model on one day, and `meta.json` says which.

## Checking the install

```
python3 -m adventurekit doctor
scripts/doctor.sh
```

`adventurekit doctor` checks the PDF reader, node, the pack writer, the Foundry
library the pack writer needs, the extraction key, both backends, and an IR round
trip. `scripts/doctor.sh` runs it as part of the repo's health check, so a broken
install is visible before it is discovered at the table.

The extraction key comes from `OPENROUTER_API_KEY`, or from a file named by
`ADVENTUREKIT_ENV_FILE` (one path, or several separated by `:`), or from a `.env`
beside the package. The library names no profile or bot; the caller that knows
where this install keeps its key sets the variable, which is what
`scripts/adventure-watch.sh` and `scripts/doctor.sh` do.
