"""pipeline/import_foundry.py — retired.

This was one of two parallel pipelines: this one and its CozyVTT twin each had
their own PDF reader, their own prompt, their own model id and their own
truncation bug. Both are now one pipeline, `adventurekit`, and this module is
kept only so an old command fails with the new one rather than with a traceback.

The replacement is `python3 -m adventurekit`. `adventurekit/ir.py` is the
contract, the stages are `source.py`, `extract.py` and `enrich.py`, and the
virtual tables are backends under `adventurekit/render/`.
"""

from __future__ import annotations

import sys

REPLACEMENT = """python3 -m adventurekit convert <adventure.pdf> --system deltagreen --backend foundry

The new pipeline does not hand the GM bot a list of MCP calls to execute. It
writes an installable module with an Adventure compendium pack, which Foundry's
own importer consumes in one click, the way a sold module is imported:

    python3 -m adventurekit install <build>/render/foundry --data-dir <Foundry Data>

What it could not build from the PDF is listed in the module's MANIFEST.md and
in the build's GAPS.md."""


def main() -> int:
    print(REPLACEMENT.strip(), file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
