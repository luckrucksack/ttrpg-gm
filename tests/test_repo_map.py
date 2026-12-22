"""The map in `docs/dev/layout.md` describes the tree it lives in.

A layout page that names a directory nobody has any more is worse than no page:
it is the first thing a stranger reads and the last thing anybody updates. This
checks both directions, so the page is either true or red.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
MAP = REPO / "docs" / "dev" / "layout.md"


def mapped_entries() -> list[str]:
    """The first column of the map's table: one entry per row."""
    return re.findall(r"^\| `([^`]+)`", MAP.read_text(encoding="utf-8"), re.M)


def ignored_by_git(path: str) -> bool:
    """Whether git ignores this path, so a fresh clone will not have it.

    `build/`, `prep/`, `site/` and `backups/` exist on a working machine and in no
    checkout. That is the point of them, and the map may name them; anything else
    named and missing is a page that has gone stale.
    """
    # The trailing slash matters: `.gitignore` holds `build/`, and git only
    # matches that against a path it is told is a directory. Without it, an
    # absent directory reads as "not ignored" and a fresh clone looks stale.
    result = subprocess.run(
        ["git", "check-ignore", "--quiet", path], cwd=REPO, capture_output=True
    )
    return result.returncode == 0


def top_level_directories() -> set[str]:
    """Every tracked-looking directory at the root. Hidden ones are plumbing."""
    return {
        entry.name for entry in REPO.iterdir()
        if entry.is_dir() and not entry.name.startswith(".") and entry.name != "__pycache__"
    }


class RepoMapTests(unittest.TestCase):
    def test_every_top_level_directory_is_named(self):
        mapped = {entry.rstrip("/") for entry in mapped_entries()}
        missing = sorted(top_level_directories() - mapped)
        self.assertEqual(
            missing, [],
            f"{MAP.relative_to(REPO)} does not name {missing}; a directory that "
            "exists and is not on the map is a directory a reader will not find",
        )

    def test_every_named_entry_exists(self):
        if shutil.which("git") is None:
            self.skipTest("no git here, so a path that only a working machine has cannot be told apart")
        gone = []
        for entry in mapped_entries():
            path = entry.rstrip("/")
            if (REPO / path).exists() or ignored_by_git(entry):
                continue
            gone.append(entry)
        self.assertEqual(
            sorted(gone), [],
            f"{MAP.relative_to(REPO)} names paths that are neither here nor ignored: {sorted(gone)}",
        )

    def test_the_map_says_what_depends_on_what(self):
        text = MAP.read_text(encoding="utf-8")
        for column in ("Kind", "What it is", "Entered by", "What uses it", "In git"):
            self.assertIn(column, text, f"the map lost its {column!r} column")


if __name__ == "__main__":
    unittest.main()
