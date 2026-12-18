"""adventurekit — one modular pipeline from a published adventure to a virtual table.

The shape is deliberately the same as `playkit/`, which is this repo's run-time
engine: one intermediate representation, stages that only touch the IR, and
backends behind a single seam.

    source  ->  extract  ->  enrich  ->  render
    (pages)     (the IR)     (cards)     (a VTT)

`ir.py` is the contract. `source.py`, `extract.py` and `enrich.py` are the
stages. `render/` holds the backends, one module each, and `render/base.py` is
the seam: adding a virtual table means adding a module there and one line in its
registry, with no change to any stage.

The command line is `python3 -m adventurekit`. `runner.py` sequences the stages
and keeps their artifacts on disk so a failure half way through costs one stage
rather than the run.
"""

from . import ir, llm, render, runner, source, systems  # noqa: F401

__all__ = ["ir", "llm", "render", "runner", "source", "systems"]
__version__ = "1.0.0"
