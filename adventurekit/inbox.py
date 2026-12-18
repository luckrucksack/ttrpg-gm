"""adventurekit.inbox — the drop folder, and what happens when something lands.

The owner's ask was that the system uses this automatically when an adventure
goes in, so there is a folder to drop a file into and one command that empties
it. Nothing needs to be remembered and no arguments need to be typed:

    adventures/inbox/Some Book.pdf   ->   a rendered module, and a line in the log

The watcher (`scripts/install-adventure-watch.sh`) runs that command from a
launchd `WatchPaths` job, which fires on the directory change itself rather than
polling on a timer. `adventures/inbox.json` holds the system and the campaign so
the watcher does not need arguments; `adventures/inbox.local.json` overrides it
and is gitignored, because the campaign id is this table's business and not the
public repo's.

A file that fails moves to `inbox/failed/` with its reason in the log. It is
never deleted and never silently skipped: a dropped adventure that produced
nothing is exactly the case where someone has to be told.
"""
from __future__ import annotations

import json
import shutil
import sys
import time
from pathlib import Path

from . import ir, runner

SUPPORTED = {".pdf", ".md", ".markdown", ".txt", ".html", ".htm"}


def load_config(inbox: Path, overrides: dict | None = None) -> dict:
    """Repo config, then local config, then the command line."""
    config: dict = {"system": "generic", "backends": ["foundry"], "campaign": None}
    for name in ("inbox.json", "inbox.local.json"):
        path = inbox.parent / name
        if path.exists():
            try:
                config.update(json.loads(path.read_text(encoding="utf-8")))
            except json.JSONDecodeError as err:
                print(f"warning: {path} is not valid JSON ({err}); ignoring it", file=sys.stderr)
    for key, value in (overrides or {}).items():
        if value not in (None, []):
            config[key] = value
    if isinstance(config.get("backends"), str):
        config["backends"] = [config["backends"]]
    return config


def _log(inbox: Path, message: str) -> None:
    stamp = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    line = f"{stamp} {message}\n"
    print(message, flush=True)
    with open(inbox.parent / "inbox.log", "a", encoding="utf-8") as handle:
        handle.write(line)


def candidates(inbox: Path) -> list[Path]:
    if not inbox.exists():
        return []
    found = [
        path for path in sorted(inbox.iterdir())
        if path.is_file()
        and not path.name.startswith(".")
        and path.suffix.lower() in SUPPORTED
    ]
    return found


def run(
    inbox: Path,
    done: Path,
    *,
    build_base: Path,
    system: str | None = None,
    backends: tuple[str, ...] | None = None,
    campaign: str | None = None,
    force: bool = False,
    progress=None,
) -> int:
    inbox = Path(inbox)
    done = Path(done)
    config = load_config(inbox, {"system": system, "backends": list(backends or []) or None,
                                 "campaign": campaign})
    system = config["system"]
    backends = tuple(config["backends"])
    campaign = config.get("campaign")

    if not inbox.exists():
        _log(inbox, f"inbox {inbox} does not exist; nothing to do")
        return 0

    files = candidates(inbox)
    if not files:
        _log(inbox, f"inbox {inbox}: nothing to convert")
        return 0

    done.mkdir(parents=True, exist_ok=True)
    failures = 0
    for path in files:
        slug = ir.slugify(path.stem) or "adventure"
        _log(inbox, f"converting {path.name} -> {slug} (system {system}, backends {','.join(backends)})")
        run_ = runner.Runner(build_base / slug, progress=progress)
        try:
            result = run_.convert(
                path,
                system=system,
                backends=backends,
                cards_path=(Path(campaign) if campaign and Path(campaign).is_absolute()
                            else (inbox.parent.parent / "campaigns" / campaign / "npc-voices.md")
                            if campaign else None),
                options={"campaign": campaign},
                force=force,
            )
        except Exception as err:  # a drop folder must not stop on one bad file
            failures += 1
            failed_dir = inbox / "failed"
            failed_dir.mkdir(parents=True, exist_ok=True)
            target = failed_dir / path.name
            shutil.move(str(path), str(target))
            _log(inbox, f"FAILED {path.name}: {err}; left at {target}")
            continue

        adventure = result["adventure"]
        cards = len(result["enrichment"].cards) if result["enrichment"] else 0
        for res in result["results"]:
            _log(inbox, f"  {res.backend}: {res.path}")
            if res.gaps:
                _log(inbox, f"  {res.backend}: {len(res.gaps)} gap(s) in {(run_.dir / 'GAPS.md')}")
        if not result["ok"]:
            # A stage did less than the whole job: a chunk that produced nothing, a
            # card that was refused or never came back, a pack that could not be
            # written. That is not a finished conversion, so the file goes to
            # `failed/` where it will be picked up again, and the reason is in the
            # log rather than in a JSON nobody opens.
            failures += 1
            failed_dir = inbox / "failed"
            failed_dir.mkdir(parents=True, exist_ok=True)
            target = failed_dir / path.name
            shutil.move(str(path), str(target))
            _log(
                inbox,
                f"INCOMPLETE {path.name}: {adventure.title}, {adventure.counts()}, "
                f"{cards} voice card(s); {', '.join(result['incomplete'])} did less than the "
                f"whole job; left at {target}",
            )
            for notice in result["notices"]:
                _log(inbox, f"  {notice}")
            continue
        _log(
            inbox,
            f"done {path.name}: {adventure.title}, {adventure.counts()}, {cards} voice card(s)",
        )
        shutil.move(str(path), str(done / path.name))

    return 1 if failures else 0
