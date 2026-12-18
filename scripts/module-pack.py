#!/usr/bin/env python3
"""Assemble a module's printed text into one file the GM reads in a single call.

Why this exists: a scene should cost one read, not one read per beat. The printed
pages for an act go into a pack once, the GM carries them in context, and every
beat after that makes no tool calls at all. A lookup in the middle of a beat is
what turns a forty-second scene into an eight-minute one.

Usage:
    scripts/module-pack.py extremophilia2                      # the whole module
    scripts/module-pack.py extremophilia2 --match 'Jacob|Authorit'
    scripts/module-pack.py extremophilia2 --files The-Jacob-Family.txt,Local-Authorities.txt
    scripts/module-pack.py extremophilia2 --list
    scripts/module-pack.py extremophilia2 --out prep/act3-pack.md

Default output is <campaign>/prep/module-pack.md. The pack is a plain
concatenation of the printed files with a header per file, plus an index at the
top, so a section that is missing is visible rather than silent.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
CAMPAIGNS = REPO / "campaigns"
MODULE_SUBDIR = "research/module"


def module_dir(campaign: str) -> Path:
    d = CAMPAIGNS / campaign / MODULE_SUBDIR
    if not d.is_dir():
        sys.exit(f"no module text at {d}")
    return d


def printed_files(d: Path) -> list[Path]:
    return sorted(p for p in d.glob("*.txt") if p.is_file())


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("campaign")
    ap.add_argument("--match", help="regex; keep the printed files whose name matches")
    ap.add_argument("--files", help="comma-separated file names, in the order given")
    ap.add_argument("--out", help="pack path (default <campaign>/prep/module-pack.md)")
    ap.add_argument("--list", action="store_true", help="list the printed files and stop")
    args = ap.parse_args(argv)

    d = module_dir(args.campaign)
    everything = printed_files(d)
    if not everything:
        sys.exit(f"no printed .txt files in {d}")

    if args.list:
        for p in everything:
            print(f"{p.stat().st_size:>8}  {p.name}")
        return 0

    if args.files:
        wanted = [n.strip() for n in args.files.split(",") if n.strip()]
        by_name = {p.name: p for p in everything}
        missing = [n for n in wanted if n not in by_name]
        if missing:
            sys.exit(f"not in {d}: {', '.join(missing)}")
        chosen = [by_name[n] for n in wanted]
    elif args.match:
        rx = re.compile(args.match)
        chosen = [p for p in everything if rx.search(p.name)]
        if not chosen:
            sys.exit(f"nothing matches {args.match!r} in {d}")
    else:
        chosen = everything

    out = Path(args.out) if args.out else CAMPAIGNS / args.campaign / "prep" / "module-pack.md"
    if not out.is_absolute():
        out = REPO / out
    out.parent.mkdir(parents=True, exist_ok=True)

    body = "".join(
        f"\n\n===== {p.name} =====\n\n{p.read_text(encoding='utf-8', errors='replace')}"
        for p in chosen
    )
    index = "\n".join(f"- {p.name} ({p.stat().st_size} bytes)" for p in chosen)
    text = (
        f"# Module pack: {args.campaign}\n\n"
        f"{len(chosen)} of {len(everything)} printed files. Read this once at the scene "
        f"break, then play from it. No lookups mid-beat.\n\n{index}\n"
    ) + body
    out.write_text(text, encoding="utf-8")

    chars = len(text)
    print(out)
    print(
        f"{len(chosen)}/{len(everything)} files, {chars} chars, "
        f"~{chars // 4} tokens, {len(text.split())} words"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
