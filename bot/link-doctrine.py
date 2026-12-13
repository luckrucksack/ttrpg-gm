#!/usr/bin/env python3
"""link-doctrine.py — keep every bot reading the repo's copy of doctrine, not a fork.

A cloned profile gets its own copy of every skill. From then on the copy wins and
the repo quietly stops reaching the bot. This points the copies at the repo.

Name collisions are the dangerous case: a bot writes its own skill called
`ttrpg-prep` while doctrine also has one, and replacing it blind destroys work. So
the decision is made on evidence, not on the name:

  - already a symlink into the repo       -> fine
  - the copy carries the doctrine marker   -> stale clone; back it up, then link
  - the copy is byte-identical to the repo -> a copy; link it
  - differs and carries no marker          -> somebody's own work; leave it, report a
                                              conflict, exit 1

Mark doctrine files once with `bot/mark-doctrine.py`.

    python3 bot/link-doctrine.py            # report, change nothing
    python3 bot/link-doctrine.py --fix      # repair, backing up every copy replaced
    python3 bot/link-doctrine.py --fix --quiet
    python3 bot/link-doctrine.py --profile extremophilia-actual-play

Exit codes: 0 clean or fixed, 1 conflicts or unfixed drift in report mode, 2 error.
"""
from __future__ import annotations

import argparse
import os
import shutil
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
DOCTRINE = REPO / "bot" / "skills"
PROFILES = Path.home() / ".hermes" / "profiles"
BACKUPS = Path.home() / ".hermes" / "doctrine-forks"
MARKER = "doctrine: repo"


class Report:
    def __init__(self, quiet: bool) -> None:
        self.quiet = quiet
        self.changes = 0
        self.conflicts: list[tuple[Path, Path]] = []

    def say(self, msg: str) -> None:
        if not self.quiet:
            print(msg)


def doctrine_kind(name: str) -> str | None:
    if (DOCTRINE / f"{name}.md").is_file():
        return "flat"
    if (DOCTRINE / name).is_dir():
        return "dir"
    return None


def had_marker(path: Path) -> bool:
    try:
        with path.open("r", errors="replace") as fh:
            return MARKER in fh.read(4096)
    except OSError:
        return False


def same_bytes(a: Path, b: Path) -> bool:
    try:
        return a.stat().st_size == b.stat().st_size and a.read_bytes() == b.read_bytes()
    except OSError:
        return False


def backup(profile: str, target: Path) -> None:
    stamp = time.strftime("%Y%m%d-%H%M%S")
    dest = BACKUPS / profile / f"{target.parent.name}-{target.name}-{stamp}"
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(target, dest)


def relink(target: Path, source: Path, profile: str, fix: bool, rep: Report) -> None:
    if target.is_symlink() and os.readlink(target) == str(source):
        return
    if not target.exists() and not target.is_symlink():
        rep.changes += 1
        if not fix:
            rep.say(f"  missing: {target} -> should link {source}")
            return
        target.parent.mkdir(parents=True, exist_ok=True)
        target.symlink_to(source)
        rep.say(f"  linked {target} -> {source}")
        return

    if not (target.is_symlink() or had_marker(target) or same_bytes(target, source)):
        rep.conflicts.append((target, source))
        rep.say(f"  CONFLICT: {target} differs from {source}, no doctrine marker; left alone")
        return

    rep.changes += 1
    if not fix:
        rep.say(f"  drift: {target} -> should link {source}")
        return
    backup(profile, target)
    target.unlink()
    target.symlink_to(source)
    rep.say(f"  linked {target} -> {source} (copy backed up)")


def check_profile(profile: Path, fix: bool, rep: Report) -> None:
    skills_root = profile / "skills"
    if not skills_root.is_dir():
        return
    for category in sorted(p for p in skills_root.iterdir() if p.is_dir()):
        for skill in sorted(p for p in category.iterdir() if p.is_dir()):
            kind = doctrine_kind(skill.name)
            if kind == "flat":
                relink(skill / "SKILL.md", DOCTRINE / f"{skill.name}.md", profile.name, fix, rep)
            elif kind == "dir":
                source_dir = DOCTRINE / skill.name
                for src in sorted(source_dir.rglob("*")):
                    if src.is_file():
                        relink(skill / src.relative_to(source_dir), src, profile.name, fix, rep)
                for extra in sorted(skill.rglob("*")):
                    if extra.is_file() and not extra.is_symlink():
                        rel = extra.relative_to(skill)
                        if not (source_dir / rel).is_file():
                            rep.say(f"  note: {extra} is private to this profile (untouched)")


def main() -> int:
    ap = argparse.ArgumentParser(description="Point profile skills at the repo's doctrine")
    ap.add_argument("--fix", action="store_true")
    ap.add_argument("--quiet", action="store_true")
    ap.add_argument("--profile", action="append", help="limit to one profile name")
    args = ap.parse_args()

    if not DOCTRINE.is_dir():
        print(f"no doctrine directory at {DOCTRINE}", file=sys.stderr)
        return 2

    rep = Report(args.quiet)
    names = args.profile or sorted(p.name for p in PROFILES.iterdir() if (p / "skills").is_dir())
    for name in names:
        profile = PROFILES / name
        if profile.is_dir():
            check_profile(profile, args.fix, rep)

    if rep.conflicts:
        print(f"{len(rep.conflicts)} name collision(s) left untouched:", file=sys.stderr)
        for target, source in rep.conflicts:
            print(f"  {target}  vs  {source}", file=sys.stderr)
        return 1
    if rep.changes == 0:
        rep.say("all profiles read doctrine from the repo")
        return 0
    if not args.fix:
        print(f"{rep.changes} file(s) shadow the repo. Run with --fix.")
        return 1
    print(f"{rep.changes} file(s) now link to the repo")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
