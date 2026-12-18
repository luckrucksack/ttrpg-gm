# Pipeline (PDF → Foundry) — retired

This page described the old two-pipeline setup: MarkItDown, then an LLM
extraction with a d20-flavoured prompt, then loose JSON, then a hand-executed
import. It had a CozyVTT twin with its own reader, its own prompt, its own model
id and its own truncation bug. Both are gone.

The pipeline is now `adventurekit/`, and the documentation for it is
[The adventure pipeline](../adventure-pipeline.md). Read that instead.

For the record, what the old one did and why it was replaced:

- **It truncated.** A long book was cut at a character limit with a note left in
  the text. The new pipeline reads page by page and extracts in chunks.
- **It was d20-flavoured.** `dnd5e` / `pf2e` / `dcc` in the prompt and no Delta
  Green shape at all, so a percentile stat block came back wrong or absent. The
  system shape is now one file, `adventurekit/systems.py`.
- **It produced loose JSON.** `actors.json`, `journals.json`, `items.json`,
  `roll_tables.json` and a list of MCP calls for someone to execute. The new
  Foundry backend writes an installable module with an Adventure compendium pack,
  which Foundry's own importer consumes in one click.
- **There were two of it.** The Foundry path and the CozyVTT path shared nothing,
  so the two tables could disagree about what the book said. They share one
  extraction now, and a virtual table is a backend behind one seam.

The old modules are still on disk as shims (`pipeline/ingest.py`,
`pipeline/import_foundry.py`, `pipeline/ingest_cozyvtt.py`,
`pipeline/import_cozyvtt.py`). Each prints the new command and exits 2, so an old
habit gets a signpost rather than a traceback. `scripts/pdf-to-cozyvtt.sh` is a
wrapper around the new command.
