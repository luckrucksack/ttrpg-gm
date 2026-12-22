"""The map in `docs/dev/layout.md` describes the tree it lives in.

A layout page that names a directory nobody has any more is worse than no page:
it is the first thing a stranger reads and the last thing anybody updates. This
checks both directions, so the page is either true or red.
"""
from __future__ import annotations

import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
MAP = REPO / "docs" / "dev" / "layout.md"


def mapped_entries() -> list[str]:
    """The first column of the map's table: one entry per row."""
    return re.findall(r"^\| `([^`]+)`", MAP.read_text(encoding="utf-8"), re.M)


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
        gone = sorted(
            entry for entry in mapped_entries() if not (REPO / entry.rstrip("/")).exists()
        )
        self.assertEqual(gone, [], f"{MAP.relative_to(REPO)} names paths that are not there: {gone}")

    def test_the_map_says_what_depends_on_what(self):
        text = MAP.read_text(encoding="utf-8")
        for column in ("What it is", "What it uses", "What uses it"):
            self.assertIn(column, text, f"the map lost its {column!r} column")


if __name__ == "__main__":
    unittest.main()
