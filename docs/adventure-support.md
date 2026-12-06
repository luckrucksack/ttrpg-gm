# Adventure support: what "optimized for Foundry" means here

The GM reads the adventure from Foundry, not from a PDF. This page defines the
shape a module has to have, how the GM reads it, and what to do when a module
does not qualify.

## The rule

The written adventure is canonical. The GM reads the module's own text before
each scene, in full, and runs what is printed. Improvisation attaches to printed
material rather than replacing it. That is only possible when the text exists
inside the Foundry world.

## The supported shape

A module works out of the box when it ships:

- **A journal with the adventure text.** One journal, many pages, the printed
  chapter text on those pages.
- **Handouts.** Player-facing props as journal pages or images.
- **Stat blocks as actors or in the text.** Either is fine; actors are better
  because the GM can roll from them.
- **Scenes and maps.** Optional. Useful when position matters, unnecessary for
  theater of the mind.
- **A compendium pack.** The backstop. If the bridge cannot read a journal, the
  GM can read the pack directly from disk.

Modules from the major publishers that carry journal text and a compendium pack
qualify. Image-only modules, or modules that only bundle art and a PDF, do not.

## How the GM reads a module

1. **Bridge first.** `search_journals` and `get_journal` read the text through
   the Foundry MCP connection. For ground truth while the bridge cache lies,
   `node bridge/read-world.cjs journal <id|name>` reads the same pages from the
   world's LevelDB. The vendored bridge returns each page in full;
   there is no default cap. A cap exists only if `FOUNDRY_JOURNAL_TEXT_LIMIT`
   is set by the operator.
2. **The pack second.** When the bridge cannot reach a document, the GM reads
   the compendium LevelDB directly with Foundry's bundled `classic-level`. This
   is the path the doctrine describes for module text and embedded items.
3. **The printed page before the scene.** Not the outline, not the summary, not
   memory. The page for the scene about to be run.

## What the GM needs from you

- The module installed and enabled in the world.
- One readable journal, or a compendium pack, with the text.
- The scene name, if scenes exist, so the GM can read the right page.
- The campaign folder seeded and the clock started before the first scene.

## When the module does not qualify

Three fallbacks, in order:

1. **Buy the Foundry module** if one exists. It is the cheapest route to
   readable text and the only one that keeps the maps and handouts intact.
2. **Ingest the PDF.** Requires MarkItDown (`pip install markitdown`), which the
   installer does not add. `python -m pipeline.ingest path/to/adventure.pdf` turns a
   text-layer PDF into structured JSON, and
   `python -m pipeline.import_foundry plan pipeline/output/<name>/` produces an
   import plan the GM executes. Quality depends on the PDF having a text layer.
3. **Type the prep.** For a short adventure, reading the PDF once and writing
   the scenario file by hand is faster and more accurate than any pipeline.

## Legal line

The repository never contains module text. Campaign folders are gitignored.
Keep purchased material private; the public repo carries code, doctrine, and
templates only.
