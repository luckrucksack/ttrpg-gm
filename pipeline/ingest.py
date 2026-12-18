"""pipeline/ingest.py — retired.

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

REPLACEMENT = """python3 -m adventurekit convert <adventure.pdf> --system deltagreen --backend foundry --campaign <campaign>

The new pipeline reads the PDF page by page and extracts in chunks, so it does
not truncate; the system shape comes from adventurekit/systems.py rather than
from a d20-flavoured prompt; and it renders an installable Foundry module
instead of a folder of loose JSON. Stage by stage, when you need it:

    python3 -m adventurekit convert <file> --only source
    python3 -m adventurekit convert <file> --only extract
    python3 -m adventurekit status <name>"""


def main() -> int:
    print(REPLACEMENT.strip(), file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
