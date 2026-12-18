"""pipeline/import_cozyvtt.py — retired.

This was one of two parallel pipelines: this one and its Foundry twin each had
their own PDF reader, their own prompt, their own model id and their own
truncation bug. Both are now one pipeline, `adventurekit`, and this module is
kept only so an old command fails with the new one rather than with a traceback.

The replacement is `python3 -m adventurekit`. `adventurekit/ir.py` is the
contract, the stages are `source.py`, `extract.py` and `enrich.py`, and the
virtual tables are backends under `adventurekit/render/`.
"""

from __future__ import annotations

import sys

REPLACEMENT = """python3 -m adventurekit convert <adventure.pdf> --system deltagreen --backend cozyvtt --campaign <name>

That renders campaign-import.json and an import-plan.json naming the bridge
calls in order. Hand the plan to the CozyVTT bridge, or use
scripts/pdf-to-cozyvtt.sh, which is now a wrapper around this command."""


def main() -> int:
    print(REPLACEMENT.strip(), file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
