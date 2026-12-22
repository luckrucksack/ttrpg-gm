"""The boundary: `adventurekit` is a library and knows nothing about this machine.

A library that names a campaign, a bot profile or a home directory works on the
machine it was written on and nowhere else. `playkit`, `bot/`, `scripts/`,
`bridge/` and `evals/` are consumers and may know all of it; `adventurekit` may
not. The names checked here are read off the tree, so a campaign added tomorrow is
covered the day its directory appears, with no list to keep up to date.

Fixtures are exempt: a recorded answer for a named adventure has to name it.
"""
from __future__ import annotations

import ast
import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
LIBRARY = REPO / "adventurekit"
FIXTURES = LIBRARY / "fixtures"

#: Modules a library must not reach for. The first three are the consumers named
#: in the boundary; the rest are the repository's other packages, which a library
#: importing would be a layering inversion rather than a missing seam.
CONSUMERS = ("playkit", "bot", "scripts", "bridge", "evals", "worldengine")

#: A path into a Hermes profile, or an absolute home directory, is a fact about
#: this machine rather than about the library. A bare `~` is not checked: the
#: library may point at a third-party application's documented location (Foundry's
#: data directory, overridable by `--data-dir`) or tell a reader where to build a
#: helper. What it may not do is decide which bot it is running for.
PATH_TELLS = (".hermes", "/Users/", "profiles/")

#: Directories under `campaigns/` that are plumbing rather than campaigns.
NOT_A_CAMPAIGN = {"active", "_inbox"}

PROFILES_DIR = Path.home() / ".hermes" / "profiles"


def library_sources() -> list[Path]:
    """Every source file in the library that is not a fixture."""
    return sorted(
        path for path in LIBRARY.rglob("*")
        if path.is_file()
        and path.suffix in {".py", ".mjs"}
        and FIXTURES not in path.parents
    )


def campaign_names() -> set[str]:
    """Every campaign on disk, by directory name."""
    campaigns = REPO / "campaigns"
    if not campaigns.is_dir():
        return set()
    return {
        entry.name for entry in campaigns.iterdir()
        if entry.is_dir() and not entry.name.startswith(".")
        and entry.name not in NOT_A_CAMPAIGN
    }


def profile_names() -> set[str]:
    """Every Hermes profile on this machine, by directory name."""
    if not PROFILES_DIR.is_dir():
        return set()
    return {entry.name for entry in PROFILES_DIR.iterdir() if entry.is_dir()}


def as_literal(name: str, text: str) -> bool:
    """Whether a name appears as a quoted string rather than inside a word."""
    return f'"{name}"' in text or f"'{name}'" in text


def quoted_literals(text: str) -> list[str]:
    """The string literals a module holds, for a message that shows the hit."""
    return [match.group(1) or match.group(2)
            for match in re.finditer(r'"([^"\n]*)"|\'([^\'\n]*)\'', text)]


def imported_roots(source: str) -> set[str]:
    """The top-level modules a file imports, however it imports them."""
    roots: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            roots.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            roots.add(node.module.split(".")[0])
    return roots


class BoundaryTests(unittest.TestCase):
    def test_no_campaign_or_profile_name_in_the_library(self):
        names = campaign_names() | profile_names()
        if not names:
            self.skipTest("no campaigns or profiles on this machine to check against")
        for path in library_sources():
            text = path.read_text(encoding="utf-8")
            for name in sorted(names):
                if as_literal(name, text):
                    hits = [lit for lit in quoted_literals(text) if lit == name]
                    self.fail(
                        f"{path.relative_to(REPO)} names {name!r} as a literal "
                        f"({len(hits)} time(s)); the library is not told which "
                        "campaign or bot it is running for. Take it as an argument "
                        "or an environment variable."
                    )

    def test_no_home_or_profile_path_in_the_library(self):
        for path in library_sources():
            text = path.read_text(encoding="utf-8")
            for tell in PATH_TELLS:
                if tell in text:
                    line = next(
                        (n for n, l in enumerate(text.splitlines(), 1) if tell in l), 0
                    )
                    self.fail(
                        f"{path.relative_to(REPO)}:{line} holds {tell!r}: a path into "
                        "somebody's home or profile. The caller names the path."
                    )

    def test_the_library_imports_no_consumer(self):
        for path in library_sources():
            if path.suffix != ".py":
                continue
            roots = imported_roots(path.read_text(encoding="utf-8"))
            caught = sorted(roots & set(CONSUMERS))
            if caught:
                self.fail(
                    f"{path.relative_to(REPO)} imports {', '.join(caught)}; "
                    "adventurekit is the library the others are built on, and the "
                    "dependency runs one way."
                )

    def test_the_check_itself_can_fail(self):
        """A boundary nobody can trip is not a boundary."""
        self.assertIn("playkit", imported_roots("import playkit\n"))
        self.assertTrue(as_literal("extremophilia2", 'x = "extremophilia2"'))
        self.assertFalse(as_literal("active", 'state = "inactive"'))
        self.assertIn("adventurekit", imported_roots("from adventurekit import ir\n"))


if __name__ == "__main__":
    unittest.main()
