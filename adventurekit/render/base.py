"""adventurekit.render — the backend seam.

A backend turns an `Adventure` plus its `Enrichment` into files a table can
take. Nothing above this line knows which backend ran, and a backend knows
nothing about extraction, provenance or the model. That is the whole point of
the seam: adding a virtual table means adding one module here and one entry in
`REGISTRY`, with no change to any stage.

The seam is deliberately the same shape as `playkit/backend.py`, which is the
run-time engine's equivalent: one dataclass in, one result out, no shared
mutable state, and a `name` that appears in the artifact paths.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from .. import ir


@dataclass
class RenderResult:
    """What a backend produced, and what it could not."""

    backend: str
    path: Path
    files: list[str] = field(default_factory=list)
    gaps: list[ir.Gap] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    #: What a person does next with this artifact, in one line.
    next_step: str = ""
    #: False when the backend could not produce something it was supposed to and
    #: recorded why in `gaps` and `warnings`. A caller must not have to infer this
    #: from a missing file: an artifact that is quietly short of a piece is the
    #: failure this field exists to make sayable.
    complete: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "backend": self.backend,
            "path": str(self.path),
            "files": self.files,
            "gaps": [g.to_dict() for g in self.gaps],
            "warnings": self.warnings,
            "next_step": self.next_step,
            "complete": self.complete,
        }


class Renderer(Protocol):
    """One virtual table."""

    name: str

    def render(
        self,
        adventure: ir.Adventure,
        enrichment: Any,
        out_dir: Path,
        *,
        options: dict[str, Any] | None = None,
    ) -> RenderResult: ...


def get(name: str) -> Renderer:
    """Look a backend up by name. Unknown names fail loud and list the known ones."""
    key = (name or "").strip().lower()
    if key not in REGISTRY:
        known = ", ".join(sorted(REGISTRY))
        raise KeyError(f"unknown backend {name!r}; known backends: {known}")
    return REGISTRY[key]()


def listing() -> list[dict[str, str]]:
    return [
        {"name": key, "what": factory().describe()} for key, factory in sorted(REGISTRY.items())
    ]


def _foundry():
    from .foundry import FoundryBackend

    return FoundryBackend()


def _cozyvtt():
    from .cozyvtt import CozyVttBackend

    return CozyVttBackend()


REGISTRY: dict[str, Any] = {
    "foundry": _foundry,
    "cozyvtt": _cozyvtt,
}
