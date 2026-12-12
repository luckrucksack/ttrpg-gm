#!/usr/bin/env python3
"""link-doctrine.py — keep every bot reading the repo's copy of doctrine, not a fork.

A cloned profile gets its own copy of every skill. From then on the copy wins and
the repo quietly stops reaching the bot: two profiles drift apart, and edits made
in the repo look like they landed when they did not. This makes the profile copies
symlinks into the repo, so there is one file and every bot reads it.

    python3 bot/link-doctrine.py            # report drift, change nothing
    python3 bot/link-doctrine.py --fix      # replace copies with symlinks
    python3 bot/link-doctrine.py --fix --quiet

What counts as doctrine: any skill in a profile whose name matches a file
`bot/skills/<name>.md` or a directory `bot/skills/<name>/` in this repo. Anything
else in a profile is the bot's own and is left alone.

Exit codes: 0 clean or fixed, 1 drift found in report mode, 2 error.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
DOCTRINE = REPO / "bot" / "skills"
PROFILES = Path.home() / ".hermes" / "profiles"


def doctrine_kind(name: str) -> str | None:
    if (DOCTRINE / f"{name}.md").is_file():
        return "flat"
    if (DOCTRINE / name).is_dir():
        return "dir"
    return None


def relink(target: Path, source: Path, fix: bool, quiet: bool) -> bool:
    """Point `target` at `source`. Returns True when it needed changing."""
    if target.is_symlink() and os.readlink(target) == str(source):
        return False
    if not fix:
        if not quiet:
            kind = "copy" if target.exists() else "missing"
            print(f"  drift: {target} ({kind}) -> should link {source}")
        return True
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists() or target.is_symlink():
        target.unlink()
    target.symlink_to(source)
    if not quiet:
        print(f"  linked {target} -> {source}")
    return True


def check_profile(profile: Path, fix: bool, quiet: bool) -> int:
    changes = 0
    skills_root = profile / "skills"
    if not skills_root.is_dir():
        return 0
    for category in sorted(p for p in skills_root.iterdir() if p.is_dir()):
        for skill in sorted(p for p in category.iterdir() if p.is_dir()):
            kind = doctrine_kind(skill.name)
            if kind == "flat":
                changes += relink(skill / "SKILL.md", DOCTRINE / f"{skill.name}.md", fix, quiet)
            elif kind == "dir":
                source_dir = DOCTRINE / skill.name
                for src in source_dir.rglob("*"):
                    if not src.is_file():
                        continue
                    rel = src.relative_to(source_dir)
                    changes += relink(skill / rel, src, fix, quiet)
                for extra in skill.rglob("*"):
                    if extra.is_file() and not extra.is_symlink():
                        try:
                            rel = extra.relative_to(skill)
                        except ValueError:
                            continue
                        if not (source_dir / rel).is_file() and not quiet:
                            print(f"  note: {extra} exists only in this profile")
    return changes


def main() -> int:
    ap = argparse.ArgumentParser(description="Point profile skills at the repo's doctrine")
    ap.add_argument("--fix", action="store_true")
    ap.add_argument("--quiet", action="store_true")
    ap.add_argument("--profile", action="append", help="limit to one profile name")
    args = ap.parse_args()

    if not DOCTRINE.is_dir():
        print(f"no doctrine directory at {DOCTRINE}", file=sys.stderr)
        return 2

    names = args.profile or sorted(p.name for p in PROFILES.iterdir() if (p / "skills").is_dir())
    total = 0
    for name in names:
        profile = PROFILES / name
        if not profile.is_dir():
            continue
        n = check_profile(profile, args.fix, args.quiet)
        if n and args.quiet:
            print(f"{name}: {n} file(s) {'linked' if args.fix else 'drifting'}")
        total += n

    if total == 0:
        if not args.quiet:
            print("all profiles read doctrine from the repo")
        return 0
    if not args.fix:
        print(f"{total} file(s) shadow the repo. Run with --fix.")
        return 1
    print(f"{total} file(s) now link to the repo")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
