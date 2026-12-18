# Drop folder

Put a published adventure in `inbox/` and it gets read, rendered, and written out
as something the table can import. Nobody has to remember a command.

- `inbox/` — where a file goes. PDF, markdown, text or HTML.
- `done/` — what has been converted, kept as the record.
- `inbox/failed/` — a file that could not be converted, with the reason in
  `inbox.log`. Never deleted, never skipped quietly. Two kinds of file land here:
  one that threw, and one that converted with a stage doing less than its whole
  job (a chunk that produced nothing, a voice card that was refused, a pack that
  could not be written). The second kind is deliberate, because a module with a
  hole in it is not a finished conversion; the log line says which stage was
  short, and dropping the file in again redoes that stage.
- `inbox.log` — one line per file: what it became, and what was missing.
- `.inbox.lock` — held for the length of a run so two runs never work the same
  file. It sits beside `inbox/` and never inside it, because a file appearing in
  the watched directory is what starts a run.

## What happens

`scripts/install-adventure-watch.sh` installs a launchd job that watches the
`inbox/` directory itself and fires when the directory changes. There is no
timer and nothing to poll. By hand, the same thing is:

    python3 -m adventurekit inbox

Moving a converted file into `done/` changes the watched directory too, so the
job fires again and finds nothing to do. That is expected, and the lock is what
keeps the second fire from working the same file as the first.

The job does not trust `PATH` for its interpreter. launchd hands it almost no
environment, and this machine has a `python3` that cannot read a PDF ahead of one
that can, so the script tries its candidates for `import pymupdf`, logs the one it
picked, and refuses to run rather than converting without a PDF reader.

## The settings

`inbox.json` holds the game system and which virtual tables to render, so the
watcher needs no arguments. `inbox.local.json` overrides it and is gitignored,
because which campaign this is belongs to this table and not to the public repo.

    {
      "system": "deltagreen",
      "backends": ["foundry"],
      "campaign": "extremophilia2"
    }

With `campaign` set, the voice cards go into `campaigns/<id>/npc-voices.md` and
the prep loop reads them without being told to.

## What comes out

`build/<name>/` holds the whole run, stage by stage, so a failure at enrichment
does not throw away the extraction:

    build/<name>/source/            the pages, with a hash of the file they came from
    build/<name>/extract/ir.json    the adventure, VTT-neutral
    build/<name>/enrich/enrich.json voice cards, cast index, scene graph
    build/<name>/render/foundry/    the installable module
    build/<name>/GAPS.md            everything the source could not supply

`GAPS.md` is the one to read. It names every missing map, every absent wall, and
every stat block the book did not print. Nothing in it was filled in with a
guess.
