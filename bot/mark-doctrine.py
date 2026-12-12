#!/usr/bin/env python3
"""Mark doctrine files so a profile copy can be told apart from a private skill.

Writes a single inert HTML comment after the YAML frontmatter. The comment is
invisible in rendered markdown and ignored by the skill loader; link-doctrine.py
uses it to decide whether a same-named profile file is a stale clone (safe to
replace with a symlink) or somebody's own work (leave it alone).
"""
from __future__ import annotations

import sys
from pathlib import Path

MARKER = ("<!-- doctrine: repo (canonical copy lives in ttrpg_gm/bot/skills; "
          "profile copies are symlinks) -->")


def mark(path: Path) -> bool:
    text = path.read_text()
    if "doctrine: repo" in text:
        return False
    lines = text.split("\n")
    if lines and lines[0].strip() == "---":
        for i in range(1, len(lines)):
            if lines[i].strip() == "---":
                lines.insert(i + 1, MARKER)
                break
        else:
            lines.insert(0, MARKER)
    else:
        lines.insert(0, MARKER)
    path.write_text("\n".join(lines))
    return True


def main(argv: list[str]) -> int:
    root = Path(argv[1]) if len(argv) > 1 else Path(__file__).resolve().parent / "skills"
    marked = 0
    for path in sorted(root.glob("*.md")) + sorted(root.glob("*/SKILL.md")):
        if path.is_file() and mark(path):
            marked += 1
    total = len(list(root.glob("*.md"))) + len(list(root.glob("*/SKILL.md")))
    print(f"marked {marked} of {total} doctrine files")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
