"""adventurekit.cli — the command line.

    python3 -m adventurekit convert adventures/inbox/Some Book.pdf --system deltagreen

One command takes a published adventure from a file to an installable Foundry
module. The stage commands exist so a failure can be worked on without redoing
the passes that already succeeded, and `doctor` exists so a broken install is
visible rather than discovered at the table.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

from . import ir, llm, render, runner, source as source_stage, systems
from .render import foundry as foundry_backend

REPO = Path(__file__).resolve().parent.parent
DEFAULT_BUILD = REPO / "build"
DEFAULT_INBOX = REPO / "adventures" / "inbox"
DEFAULT_DONE = REPO / "adventures" / "done"
SUPPORTED = {".pdf", ".md", ".markdown", ".txt", ".html", ".htm"}


def _progress(message: str) -> None:
    print(message, flush=True)


def _slug(path: Path) -> str:
    return ir.slugify(path.stem) or "adventure"


def _build_dir(args) -> Path:
    base = Path(args.build or DEFAULT_BUILD)
    return base / (args.name or _slug(Path(args.source)))


def _cards_path(args) -> Path | None:
    if getattr(args, "cards", None):
        return Path(args.cards)
    campaign = getattr(args, "campaign", None)
    if campaign:
        return REPO / "campaigns" / campaign / "npc-voices.md"
    return None


def cmd_convert(args) -> int:
    src = Path(args.source).expanduser()
    if not src.exists():
        print(f"no such file: {src}", file=sys.stderr)
        return 2
    build = _build_dir(args)
    run = runner.Runner(build, progress=_progress)
    backends = tuple(args.backend)
    result = run.convert(
        src,
        system=args.system,
        backends=backends,
        cards_path=_cards_path(args),
        options={"campaign": args.campaign, "module_id": args.module_id,
                 "version": args.version},
        force=args.force,
        only=args.only,
    )
    adventure = result["adventure"]
    enrichment = result["enrichment"]
    print("")
    print(f"adventure: {adventure.title} ({adventure.system})")
    print("counts: " + ", ".join(f"{k}={v}" for k, v in adventure.counts().items()))
    if enrichment:
        print(f"voice cards: {len(enrichment.cards)}"
              + (f", problems: {len(enrichment.problems)}" if enrichment.problems else ""))
    for res in result["results"]:
        print(f"{res.backend}: {res.path}")
        for gap in res.gaps[:5]:
            print(f"  missing: {gap.what}")
    gaps = run.dir / "GAPS.md"
    if gaps.exists():
        print(f"gap manifest: {gaps}")
    for res in result["results"]:
        print(f"next: {res.next_step}")
    if not result["ok"]:
        # The conversion produced something, and it is not the whole thing. Say so
        # and fail: a caller that treats this as success is how a hole becomes a
        # module nobody knows is short.
        print("")
        print(
            f"INCOMPLETE: {', '.join(result['incomplete'])} did less than the whole job",
            file=sys.stderr,
        )
        for notice in result["notices"]:
            print(f"  {notice}", file=sys.stderr)
        print(f"  see {gaps}", file=sys.stderr)
        return 1
    return 0


def cmd_status(args) -> int:
    build = Path(args.build or DEFAULT_BUILD) / args.name
    if not (build / "run.json").exists():
        print(f"no build at {build}", file=sys.stderr)
        return 2
    state = runner.Runner(build).status()
    print(f"build {state['dir']}")
    for row in state["stages"]:
        print(f"  {row['stage']:8} {row['status']:8} {row['artifact'] or ''}")
    for notice in state["notices"]:
        print(f"  notice: {notice}")
    return 0 if state["ok"] else 1


def cmd_backends(_args) -> int:
    for item in render.listing():
        print(f"{item['name']:10} {item['what']}")
    return 0


def cmd_systems(_args) -> int:
    for item in systems.listing():
        print(f"{item['id']:12} {item['name']} (foundry system: {item['foundry_system'] or 'none'})")
    return 0


def cmd_install(args) -> int:
    module_dir = Path(args.module_dir)
    data_dir = Path(args.data_dir)
    target = foundry_backend.install(module_dir, data_dir, dry_run=args.dry_run)
    if args.dry_run:
        print(f"would install to {target}")
        return 0
    print(f"installed to {target}")
    print("restart the world, then import the adventure pack from Foundry's compendium sidebar")
    return 0


def cmd_doctor(_args) -> int:
    checks: list[tuple[str, bool, str]] = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        checks.append((name, ok, detail))

    # The path, not just the version: this machine has more than one python3 and
    # they do not carry the same packages, so "3.14.0" alone cannot tell you
    # whether the run you are looking at is the run you tested.
    check(
        "python",
        sys.version_info >= (3, 11),
        f"{sys.executable} ({sys.version.split()[0]})",
    )
    try:
        import pymupdf  # noqa: F401

        check("pymupdf (PDF reading)", True, "importable")
    except ImportError as err:
        check("pymupdf (PDF reading)", False, f"{err}; python3 -m pip install --user pymupdf")

    node = shutil.which("node")
    check("node", bool(node), node or "not on PATH")
    packer = Path(__file__).parent / "render" / "pack-leveldb.mjs"
    check("pack writer", packer.exists(), str(packer))
    classic = Path("/Applications/FoundryVTT.app/Contents/Resources/app/node_modules/classic-level/index.js")
    check("Foundry classic-level", classic.exists(), str(classic))

    markitdown = shutil.which("markitdown") or str(Path.home() / ".local/bin/markitdown")
    check("markitdown (optional)", Path(markitdown).exists(), markitdown)

    try:
        described = llm.describe()
    except llm.LlmError as err:
        check("extraction key", False, str(err))
    else:
        key_detail = f"{described['model']} via {described['base_url']}"
        if described["key"] != "found":
            looked = ", ".join(described["key_files"])
            key_detail += (f"; looked in {looked}. Set OPENROUTER_API_KEY, or point "
                           f"{llm.ENV_FILE_VAR} at the file that holds it")
        check("extraction key", described["key"] == "found", key_detail)

    try:
        render.get("foundry")
        render.get("cozyvtt")
        check("backends", True, ", ".join(i["name"] for i in render.listing()))
    except KeyError as err:
        check("backends", False, str(err))

    probe = ir.Adventure(title="doctor probe", system="deltagreen")
    probe.scenes.append(ir.Scene(id=ir.new_id("scene:probe"), name="Probe", summary="probe"))
    problems = probe.validate()
    check("IR round trip", not problems, "; ".join(problems) or "validate() clean")

    width = max(len(name) for name, _, _ in checks)
    failed = 0
    for name, ok, detail in checks:
        mark = "ok  " if ok else "FAIL"
        if not ok:
            failed += 1
        print(f"{mark} {name.ljust(width)}  {detail}")
    print("")
    print(f"{len(checks) - failed}/{len(checks)} checks passed")
    return 1 if failed else 0


def cmd_inbox(args) -> int:
    from . import inbox as inbox_stage

    return inbox_stage.run(
        Path(args.inbox or DEFAULT_INBOX),
        Path(args.done or DEFAULT_DONE),
        build_base=Path(args.build or DEFAULT_BUILD),
        system=args.system,
        backends=tuple(args.backend),
        campaign=args.campaign,
        force=args.force,
        progress=_progress,
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="adventurekit",
        description="Turn a published adventure into a module a virtual table can import.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    def add_common(target, source_required=True):
        if source_required:
            target.add_argument("source", help="the adventure file: PDF, markdown, text or HTML")
        target.add_argument("--name", help="build name; defaults to the source file's name")
        target.add_argument("--build", help=f"build root; default {DEFAULT_BUILD}")
        target.add_argument("--campaign", help="campaign id; cards go to campaigns/<id>/npc-voices.md")
        target.add_argument("--cards", help="explicit path for the voice-card file")
        target.add_argument("--module-id", help="Foundry module id; defaults to <slug>-adventure")
        target.add_argument("--version", default="1.0.0", help="module version")
        target.add_argument("--force", action="store_true", help="redo stages whose artifacts exist")

    convert = sub.add_parser("convert", help="run every stage")
    add_common(convert)
    convert.add_argument("--system", default="generic", help="deltagreen, dnd5e or generic")
    convert.add_argument("--backend", action="append", default=None,
                         help="foundry or cozyvtt; repeatable; default foundry")
    convert.add_argument("--only", choices=runner.STAGES,
                         help="start at this stage, reusing the ones before it")
    convert.set_defaults(func=cmd_convert)

    status = sub.add_parser("status", help="what each stage did for a build")
    status.add_argument("name")
    status.add_argument("--build", help=f"build root; default {DEFAULT_BUILD}")
    status.set_defaults(func=cmd_status)

    install = sub.add_parser("install", help="copy a rendered module into Foundry's Data/modules")
    install.add_argument("module_dir")
    install.add_argument("--data-dir",
                         default="~/Library/Application Support/FoundryVTT/Data",
                         help="Foundry's Data directory")
    install.add_argument("--dry-run", action="store_true")
    install.set_defaults(func=cmd_install)

    inbox = sub.add_parser("inbox", help="convert everything dropped in the inbox")
    inbox.add_argument("--inbox", help=f"default {DEFAULT_INBOX}")
    inbox.add_argument("--done", help=f"default {DEFAULT_DONE}")
    inbox.add_argument("--build", help=f"build root; default {DEFAULT_BUILD}")
    # No default here on purpose: `load_config` reads adventures/inbox.json then
    # inbox.local.json, and a value from the command line beats both. An argparse
    # default of "generic" therefore counted as the operator saying so, and every
    # unattended run extracted as generic no matter what the config files said.
    inbox.add_argument("--system", default=None, help="deltagreen, dnd5e or generic; default from inbox.json")
    inbox.add_argument("--backend", action="append", default=None)
    inbox.add_argument("--campaign")
    inbox.add_argument("--force", action="store_true")
    inbox.set_defaults(func=cmd_inbox)

    sub.add_parser("backends", help="list the virtual tables this can render").set_defaults(func=cmd_backends)
    sub.add_parser("systems", help="list the game systems it knows").set_defaults(func=cmd_systems)
    sub.add_parser("doctor", help="check this install").set_defaults(func=cmd_doctor)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if getattr(args, "backend", None) is None:
        args.backend = ["foundry"]
    try:
        return args.func(args)
    except (KeyError, source_stage.SourceError, llm.LlmError, RuntimeError) as err:
        print(f"error: {err}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
