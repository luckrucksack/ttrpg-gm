# CODE PACKET — TTRPG system

Source and doctrine inline, so a reviewer does not need shell access. Judgement wanted on the code and the doctrine together.


# adventurekit/__init__.py

```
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

```


# adventurekit/ir.py

```
"""adventurekit.ir — the adventure intermediate representation.

One VTT-neutral description of a published adventure. Every stage of this
package reads it, writes it, or adds a field to it; no stage knows about
Foundry, CozyVTT, or any other table.

Two rules hold across every record here, and they are the reason the IR is
dataclasses with explicit `to_dict` rather than loose dictionaries:

1. **Absence is absent.** A field the source did not print is missing from the
   serialised record. It is never an empty string, a zero, or a default, because
   a reader cannot tell those from a real value of the same shape. A scene with
   no map has no `map` key; it does not have `"map": null` meaning "we looked
   and there was none" and it does not have `"map": {"image": ""}` meaning
   "we did not look".
2. **Every fact carries its provenance.** `Provenance` names the printed pages,
   the printed heading, and the quoted fragment the fact came from. A fact whose
   provenance is `inferred` is material the pipeline added, and a renderer is
   free to mark it as such.

`Gap` is the third leg of the same idea: what the source could not supply is
recorded as a named gap with a reason, so a GM reads a list of what is missing
instead of discovering it mid-session.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

PRINTED = "printed"
INFERRED = "inferred"

#: Collections an Adventure carries. The order is the order the renderers emit
#: folders and the order the gap report walks.
COLLECTIONS = ("chapters", "scenes", "journals", "npcs", "items", "tables", "handouts")


def _drop_absent(value: Any) -> Any:
    """Recursively drop None-valued keys and empty containers.

    Lists keep their order and their empty-ness is preserved when the caller
    asked for a list on purpose (`keep_empty`), which only the renderers use.
    """
    if isinstance(value, dict):
        out = {}
        for key, item in value.items():
            if item is None:
                continue
            cleaned = _drop_absent(item)
            if cleaned == {} or cleaned == []:
                continue
            out[key] = cleaned
        return out
    if isinstance(value, list):
        return [_drop_absent(v) for v in value]
    return value


def new_id(seed: str) -> str:
    """A stable 16-character id, the shape Foundry uses for document ids.

    Deterministic on purpose: re-running a stage over the same source produces
    the same ids, so an imported world is updated rather than duplicated.
    """
    return hashlib.sha256(seed.encode("utf-8")).hexdigest()[:16]


@dataclass(frozen=True)
class Provenance:
    """Where a fact came from. Required on every record in the IR."""

    pages: tuple[int, ...] = ()
    heading: str | None = None
    quote: str | None = None
    kind: str = PRINTED

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"kind": self.kind}
        if self.pages:
            out["pages"] = list(self.pages)
        if self.heading:
            out["heading"] = self.heading
        if self.quote:
            out["quote"] = self.quote
        return out

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> "Provenance":
        if not data:
            return cls(kind=INFERRED)
        return cls(
            pages=tuple(int(p) for p in data.get("pages") or ()),
            heading=data.get("heading"),
            quote=data.get("quote"),
            kind=data.get("kind", PRINTED),
        )

    def __str__(self) -> str:
        where = []
        if self.pages:
            where.append("p." + ",".join(str(p) for p in self.pages))
        if self.heading:
            where.append(f"“{self.heading}”")
        if not where:
            where.append("no printed location")
        if self.kind == INFERRED:
            where.append("inferred")
        return " — ".join(where)


@dataclass(frozen=True)
class Gap:
    """Something the source could not give us, named rather than invented."""

    what: str
    where: str
    reason: str
    severity: str = "missing"  # missing | partial | manual

    def to_dict(self) -> dict[str, Any]:
        return {
            "what": self.what,
            "where": self.where,
            "reason": self.reason,
            "severity": self.severity,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Gap":
        return cls(
            what=data["what"],
            where=data.get("where", ""),
            reason=data.get("reason", ""),
            severity=data.get("severity", "missing"),
        )


@dataclass(frozen=True)
class StatBlock:
    """A printed stat block, verbatim, plus the fields lifted out of it.

    `text` is the block exactly as printed and is the authority. `fields` holds
    only numbers that were printed, keyed by the system's own names; nothing is
    derived, normalised, or converted.
    """

    system: str
    text: str
    fields: dict[str, Any] = field(default_factory=dict)
    provenance: Provenance = field(default_factory=lambda: Provenance(kind=INFERRED))

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "system": self.system,
            "text": self.text,
            "provenance": self.provenance.to_dict(),
        }
        if self.fields:
            out["fields"] = self.fields
        return out

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "StatBlock":
        return cls(
            system=data.get("system", "generic"),
            text=data.get("text", ""),
            fields=dict(data.get("fields") or {}),
            provenance=Provenance.from_dict(data.get("provenance")),
        )


@dataclass(frozen=True)
class MapRef:
    """A map the source refers to. `image` is set only when we have the file."""

    name: str
    image: str | None = None
    width: int | None = None
    height: int | None = None
    grid: int | None = None
    note: str | None = None
    provenance: Provenance = field(default_factory=lambda: Provenance(kind=INFERRED))

    def to_dict(self) -> dict[str, Any]:
        return _drop_absent(
            {
                "name": self.name,
                "image": self.image,
                "width": self.width,
                "height": self.height,
                "grid": self.grid,
                "note": self.note,
                "provenance": self.provenance.to_dict(),
            }
        )

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "MapRef":
        return cls(
            name=data["name"],
            image=data.get("image"),
            width=data.get("width"),
            height=data.get("height"),
            grid=data.get("grid"),
            note=data.get("note"),
            provenance=Provenance.from_dict(data.get("provenance")),
        )


@dataclass(frozen=True)
class Chapter:
    """A printed division: a chapter, an act, an area group."""

    id: str
    name: str
    sort: int = 0
    kind: str = "chapter"  # chapter | act | area
    provenance: Provenance = field(default_factory=lambda: Provenance(kind=INFERRED))

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "sort": self.sort,
            "kind": self.kind,
            "provenance": self.provenance.to_dict(),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Chapter":
        return cls(
            id=data["id"],
            name=data["name"],
            sort=int(data.get("sort", 0)),
            kind=data.get("kind", "chapter"),
            provenance=Provenance.from_dict(data.get("provenance")),
        )


@dataclass(frozen=True)
class Scene:
    """A place the adventure can put the agents in."""

    id: str
    name: str
    summary: str
    chapter: str | None = None
    kind: str = "location"  # location | map | encounter | set-piece
    read_aloud: str | None = None
    npcs: tuple[str, ...] = ()
    clues: tuple[str, ...] = ()
    map: MapRef | None = None
    provenance: Provenance = field(default_factory=lambda: Provenance(kind=INFERRED))

    def to_dict(self) -> dict[str, Any]:
        return _drop_absent(
            {
                "id": self.id,
                "name": self.name,
                "summary": self.summary,
                "chapter": self.chapter,
                "kind": self.kind,
                "read_aloud": self.read_aloud,
                "npcs": list(self.npcs),
                "clues": list(self.clues),
                "map": self.map.to_dict() if self.map else None,
                "provenance": self.provenance.to_dict(),
            }
        )

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Scene":
        return cls(
            id=data["id"],
            name=data["name"],
            summary=data.get("summary", ""),
            chapter=data.get("chapter"),
            kind=data.get("kind", "location"),
            read_aloud=data.get("read_aloud"),
            npcs=tuple(data.get("npcs") or ()),
            clues=tuple(data.get("clues") or ()),
            map=MapRef.from_dict(data["map"]) if data.get("map") else None,
            provenance=Provenance.from_dict(data.get("provenance")),
        )


@dataclass(frozen=True)
class JournalPage:
    """One page of a journal entry: the shape Foundry's own journals use."""

    name: str
    content: str
    type: str = "text"  # text | image
    sort: int = 0
    provenance: Provenance = field(default_factory=lambda: Provenance(kind=INFERRED))

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "content": self.content,
            "type": self.type,
            "sort": self.sort,
            "provenance": self.provenance.to_dict(),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "JournalPage":
        return cls(
            name=data["name"],
            content=data.get("content", ""),
            type=data.get("type", "text"),
            sort=int(data.get("sort", 0)),
            provenance=Provenance.from_dict(data.get("provenance")),
        )


@dataclass(frozen=True)
class JournalEntry:
    id: str
    name: str
    pages: tuple[JournalPage, ...]
    chapter: str | None = None
    ownership: str = "gm"  # gm | all
    provenance: Provenance = field(default_factory=lambda: Provenance(kind=INFERRED))

    def to_dict(self) -> dict[str, Any]:
        return _drop_absent(
            {
                "id": self.id,
                "name": self.name,
                "chapter": self.chapter,
                "ownership": self.ownership,
                "pages": [p.to_dict() for p in self.pages],
                "provenance": self.provenance.to_dict(),
            }
        )

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "JournalEntry":
        return cls(
            id=data["id"],
            name=data["name"],
            pages=tuple(JournalPage.from_dict(p) for p in data.get("pages") or ()),
            chapter=data.get("chapter"),
            ownership=data.get("ownership", "gm"),
            provenance=Provenance.from_dict(data.get("provenance")),
        )


@dataclass(frozen=True)
class NPC:
    id: str
    name: str
    role: str | None = None
    description: str | None = None
    motivation: str | None = None
    statblock: StatBlock | None = None
    scenes: tuple[str, ...] = ()
    provenance: Provenance = field(default_factory=lambda: Provenance(kind=INFERRED))

    def to_dict(self) -> dict[str, Any]:
        return _drop_absent(
            {
                "id": self.id,
                "name": self.name,
                "role": self.role,
                "description": self.description,
                "motivation": self.motivation,
                "statblock": self.statblock.to_dict() if self.statblock else None,
                "scenes": list(self.scenes),
                "provenance": self.provenance.to_dict(),
            }
        )

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "NPC":
        return cls(
            id=data["id"],
            name=data["name"],
            role=data.get("role"),
            description=data.get("description"),
            motivation=data.get("motivation"),
            statblock=StatBlock.from_dict(data["statblock"]) if data.get("statblock") else None,
            scenes=tuple(data.get("scenes") or ()),
            provenance=Provenance.from_dict(data.get("provenance")),
        )


@dataclass(frozen=True)
class Item:
    id: str
    name: str
    type: str
    description: str | None = None
    statblock: StatBlock | None = None
    scene: str | None = None
    provenance: Provenance = field(default_factory=lambda: Provenance(kind=INFERRED))

    def to_dict(self) -> dict[str, Any]:
        return _drop_absent(
            {
                "id": self.id,
                "name": self.name,
                "type": self.type,
                "description": self.description,
                "statblock": self.statblock.to_dict() if self.statblock else None,
                "scene": self.scene,
                "provenance": self.provenance.to_dict(),
            }
        )

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Item":
        return cls(
            id=data["id"],
            name=data["name"],
            type=data.get("type", "gear"),
            description=data.get("description"),
            statblock=StatBlock.from_dict(data["statblock"]) if data.get("statblock") else None,
            scene=data.get("scene"),
            provenance=Provenance.from_dict(data.get("provenance")),
        )


@dataclass(frozen=True)
class TableEntry:
    text: str
    min: int | None = None
    max: int | None = None
    weight: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return _drop_absent({"text": self.text, "min": self.min, "max": self.max, "weight": self.weight})

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "TableEntry":
        return cls(text=data["text"], min=data.get("min"), max=data.get("max"), weight=data.get("weight"))


@dataclass(frozen=True)
class RollTable:
    id: str
    name: str
    entries: tuple[TableEntry, ...]
    formula: str | None = None
    description: str | None = None
    provenance: Provenance = field(default_factory=lambda: Provenance(kind=INFERRED))

    def to_dict(self) -> dict[str, Any]:
        return _drop_absent(
            {
                "id": self.id,
                "name": self.name,
                "formula": self.formula,
                "description": self.description,
                "entries": [e.to_dict() for e in self.entries],
                "provenance": self.provenance.to_dict(),
            }
        )

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "RollTable":
        return cls(
            id=data["id"],
            name=data["name"],
            entries=tuple(TableEntry.from_dict(e) for e in data.get("entries") or ()),
            formula=data.get("formula"),
            description=data.get("description"),
            provenance=Provenance.from_dict(data.get("provenance")),
        )


@dataclass(frozen=True)
class Handout:
    """Something meant to be put in front of a player."""

    id: str
    name: str
    kind: str = "text"  # text | image | document
    body: str | None = None
    image: str | None = None
    ownership: str = "all"
    provenance: Provenance = field(default_factory=lambda: Provenance(kind=INFERRED))

    def to_dict(self) -> dict[str, Any]:
        return _drop_absent(
            {
                "id": self.id,
                "name": self.name,
                "kind": self.kind,
                "body": self.body,
                "image": self.image,
                "ownership": self.ownership,
                "provenance": self.provenance.to_dict(),
            }
        )

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Handout":
        return cls(
            id=data["id"],
            name=data["name"],
            kind=data.get("kind", "text"),
            body=data.get("body"),
            image=data.get("image"),
            ownership=data.get("ownership", "all"),
            provenance=Provenance.from_dict(data.get("provenance")),
        )


@dataclass(frozen=True)
class SourceInfo:
    """What we read, and enough of its fingerprint to know if it changed."""

    path: str
    sha256: str
    pages: int
    kind: str = "pdf"  # pdf | markdown | text | html | epub

    def to_dict(self) -> dict[str, Any]:
        return {"path": self.path, "sha256": self.sha256, "pages": self.pages, "kind": self.kind}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "SourceInfo":
        return cls(
            path=data["path"],
            sha256=data["sha256"],
            pages=int(data.get("pages", 0)),
            kind=data.get("kind", "pdf"),
        )


@dataclass
class Adventure:
    """The whole IR."""

    title: str
    system: str = "generic"
    slug: str = ""
    summary: str | None = None
    description: str | None = None
    authors: tuple[str, ...] = ()
    publisher: str | None = None
    source: SourceInfo | None = None
    chapters: list[Chapter] = field(default_factory=list)
    scenes: list[Scene] = field(default_factory=list)
    journals: list[JournalEntry] = field(default_factory=list)
    npcs: list[NPC] = field(default_factory=list)
    items: list[Item] = field(default_factory=list)
    tables: list[RollTable] = field(default_factory=list)
    handouts: list[Handout] = field(default_factory=list)
    gaps: list[Gap] = field(default_factory=list)

    # --- serialisation ---------------------------------------------------

    def to_dict(self, with_provenance: bool = True) -> dict[str, Any]:
        out = _drop_absent(
            {
                "title": self.title,
                "slug": self.slug or slugify(self.title),
                "system": self.system,
                "summary": self.summary,
                "description": self.description,
                "authors": list(self.authors),
                "publisher": self.publisher,
                "source": self.source.to_dict() if self.source else None,
                "chapters": [c.to_dict() for c in self.chapters],
                "scenes": [s.to_dict() for s in self.scenes],
                "journals": [j.to_dict() for j in self.journals],
                "npcs": [n.to_dict() for n in self.npcs],
                "items": [i.to_dict() for i in self.items],
                "tables": [t.to_dict() for t in self.tables],
                "handouts": [h.to_dict() for h in self.handouts],
                "gaps": [g.to_dict() for g in self.gaps],
            }
        )
        if not with_provenance:
            out = _strip_provenance(out)
        return out

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Adventure":
        return cls(
            title=data["title"],
            system=data.get("system", "generic"),
            slug=data.get("slug", ""),
            summary=data.get("summary"),
            description=data.get("description"),
            authors=tuple(data.get("authors") or ()),
            publisher=data.get("publisher"),
            source=SourceInfo.from_dict(data["source"]) if data.get("source") else None,
            chapters=[Chapter.from_dict(c) for c in data.get("chapters") or ()],
            scenes=[Scene.from_dict(s) for s in data.get("scenes") or ()],
            journals=[JournalEntry.from_dict(j) for j in data.get("journals") or ()],
            npcs=[NPC.from_dict(n) for n in data.get("npcs") or ()],
            items=[Item.from_dict(i) for i in data.get("items") or ()],
            tables=[RollTable.from_dict(t) for t in data.get("tables") or ()],
            handouts=[Handout.from_dict(h) for h in data.get("handouts") or ()],
            gaps=[Gap.from_dict(g) for g in data.get("gaps") or ()],
        )

    # --- convenience -----------------------------------------------------

    @property
    def slug_or_title(self) -> str:
        return self.slug or slugify(self.title)

    def find_scene(self, scene_id: str) -> Scene | None:
        return next((s for s in self.scenes if s.id == scene_id), None)

    def find_npc(self, npc_id: str) -> NPC | None:
        return next((n for n in self.npcs if n.id == npc_id), None)

    def chapter_of(self, record: Any) -> Chapter | None:
        cid = getattr(record, "chapter", None)
        return next((c for c in self.chapters if c.id == cid), None) if cid else None

    def add_gap(self, what: str, where: str, reason: str, severity: str = "missing") -> None:
        self.gaps.append(Gap(what=what, where=where, reason=reason, severity=severity))

    def validate(self) -> list[str]:
        """Structural problems only. Content quality is the extraction's job."""
        problems: list[str] = []
        if not self.title.strip():
            problems.append("adventure has no title")

        chapter_ids = {c.id for c in self.chapters}
        for c in self.chapters:
            if not c.id:
                problems.append(f"chapter {c.name!r} has no id")

        scene_ids = {s.id for s in self.scenes}
        npc_ids = {n.id for n in self.npcs}
        for s in self.scenes:
            if not s.id:
                problems.append(f"scene {s.name!r} has no id")
            if s.chapter and s.chapter not in chapter_ids:
                problems.append(f"scene {s.name!r} names chapter {s.chapter!r}, which does not exist")
            for npc in s.npcs:
                if npc not in npc_ids:
                    problems.append(f"scene {s.name!r} names npc {npc!r}, which does not exist")
        for n in self.npcs:
            for scene in n.scenes:
                if scene not in scene_ids:
                    problems.append(f"npc {n.name!r} names scene {scene!r}, which does not exist")
            if n.statblock and not n.statblock.text.strip():
                problems.append(f"npc {n.name!r} has an empty stat block")
        for j in self.journals:
            if not j.pages:
                problems.append(f"journal {j.name!r} has no pages")
            if j.chapter and j.chapter not in chapter_ids:
                problems.append(f"journal {j.name!r} names chapter {j.chapter!r}, which does not exist")
        for t in self.tables:
            if not t.entries:
                problems.append(f"table {t.name!r} has no entries")
        ids = [c.id for c in self.chapters] + [s.id for s in self.scenes] + [n.id for n in self.npcs] \
            + [j.id for j in self.journals] + [i.id for i in self.items] + [t.id for t in self.tables] \
            + [h.id for h in self.handouts]
        dupes = {i for i in ids if ids.count(i) > 1}
        for dupe in sorted(dupes):
            problems.append(f"id {dupe!r} is used more than once")
        return problems

    def counts(self) -> dict[str, int]:
        return {name: len(getattr(self, name)) for name in COLLECTIONS}


def _strip_provenance(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: _strip_provenance(v) for k, v in value.items() if k != "provenance"}
    if isinstance(value, list):
        return [_strip_provenance(v) for v in value]
    return value


def slugify(text: str) -> str:
    out = []
    for ch in text.lower():
        if ch.isalnum():
            out.append(ch)
        elif out and out[-1] != "-":
            out.append("-")
    return "".join(out).strip("-")


def save(adventure: Adventure, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(adventure.to_dict(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def load(path: Path) -> Adventure:
    return Adventure.from_dict(json.loads(path.read_text(encoding="utf-8")))


def merge(base: Adventure, extra: Adventure) -> Adventure:
    """Fold a second extraction into the first, keyed by id.

    Used when a long source is extracted chunk by chunk: each chunk produces a
    partial Adventure and they are merged in reading order. Later records win on
    collision, which matches reading order — a stat block reprinted in an
    appendix replaces the reference in the chapter.
    """
    by_id: dict[str, Any] = {}
    for name in COLLECTIONS:
        for record in getattr(base, name):
            by_id[record.id] = (name, record)

    for name in COLLECTIONS:
        for record in getattr(extra, name):
            by_id[record.id] = (name, record)

    out = Adventure(
        title=base.title or extra.title,
        system=base.system if base.system != "generic" else extra.system,
        slug=base.slug or extra.slug,
        summary=base.summary or extra.summary,
        description=base.description or extra.description,
        authors=base.authors or extra.authors,
        publisher=base.publisher or extra.publisher,
        source=base.source or extra.source,
    )
    for name, record in by_id.values():
        getattr(out, name).append(record)

    out.chapters.sort(key=lambda c: c.sort)
    out.scenes.sort(key=lambda s: (s.chapter or "", s.name))
    out.journals.sort(key=lambda j: (j.chapter or "", j.name))
    out.npcs.sort(key=lambda n: n.name)
    seen_gaps = {g.to_dict().__repr__() for g in base.gaps}
    out.gaps = list(base.gaps)
    for gap in extra.gaps:
        if gap.to_dict().__repr__() not in seen_gaps:
            out.gaps.append(gap)
    return out


def iter_records(adventure: Adventure) -> Iterable[tuple[str, Any]]:
    for name in COLLECTIONS:
        for record in getattr(adventure, name):
            yield name, record

```


# adventurekit/runner.py

```
"""adventurekit.runner — the stages, in order, with their artifacts on disk.

Every stage writes its output under one build directory and records what it did
in `run.json`. That buys three things the old pipeline did not have:

* **Resumable.** A failure in enrichment costs the enrichment pass, not the
  extraction. `--from` starts at a named stage and reuses everything before it.
* **Idempotent.** Ids are derived from the printed names, so running the same
  source twice produces the same documents rather than a second copy of them.
* **Auditable.** `run.json` says which source hash each stage consumed, so a
  stale artifact is visible instead of silently reused.
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import enrich as enrich_stage
from . import extract as extract_stage
from . import ir, llm, source as source_stage, systems
from .render import base as render_base

STAGES = ("source", "extract", "enrich", "render")


@dataclass
class StageRecord:
    status: str
    at: str
    artifact: str | None = None
    detail: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        out = {"status": self.status, "at": self.at}
        if self.artifact:
            out["artifact"] = self.artifact
        if self.detail:
            out["detail"] = self.detail
        return out


class Runner:
    """One build of one source."""

    def __init__(self, build_dir: Path, *, slug: str | None = None, progress=None):
        self.dir = Path(build_dir)
        self.progress = progress or (lambda _msg: None)
        self.slug = slug or self.dir.name
        self.state: dict[str, Any] = {"slug": self.slug, "stages": {}}
        #: Things that went wrong without stopping the run. They go into run.json
        #: and out to whoever asked, because a notice nobody reads is a swallow.
        self.notices: list[str] = []
        self._load()

    # --- state -----------------------------------------------------------

    @property
    def state_path(self) -> Path:
        return self.dir / "run.json"

    def _load(self) -> None:
        if self.state_path.exists():
            try:
                self.state = json.loads(self.state_path.read_text(encoding="utf-8"))
            except json.JSONDecodeError as err:
                # A run record that cannot be read is not the same as no run record:
                # the difference is whether anyone is told. Keep the evidence, say
                # so, and carry on, because every artifact on disk is still reused
                # by its own source hash and nothing is lost by continuing.
                corrupt = self.state_path.with_name(
                    f"{self.state_path.name}.corrupt-{time.strftime('%Y%m%dT%H%M%S')}"
                )
                self.state_path.rename(corrupt)
                self.notices.append(
                    f"{self.state_path.name} was unreadable ({err}); kept as {corrupt.name}"
                )
                self.state = {"slug": self.slug, "stages": {}}
        self.state.setdefault("slug", self.slug)
        self.state.setdefault("stages", {})

    def _save(self) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        self.state_path.write_text(
            json.dumps(self.state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )

    def record(self, stage: str, status: str, artifact: Path | None = None, **detail) -> None:
        self.state["stages"][stage] = StageRecord(
            status=status,
            at=time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            artifact=str(artifact) if artifact else None,
            detail=detail,
        ).to_dict()
        self._save()

    def stage_state(self, stage: str) -> str:
        return (self.state["stages"].get(stage) or {}).get("status", "absent")

    # --- stage 1a --------------------------------------------------------

    def source(self, path: Path, *, force: bool = False) -> source_stage.Source:
        out = self.dir / "source"
        meta = out / "source.json"
        if meta.exists() and not force:
            existing = json.loads(meta.read_text(encoding="utf-8"))
            if existing.get("sha256") == source_stage.sha256_file(Path(path).expanduser()):
                self.progress(f"source: reusing {existing['pages']} page(s)")
                reused_ocr = source_stage.OcrRepair.from_dict(existing.get("ocr"))
                if reused_ocr is not None:
                    self.progress(f"  {reused_ocr.summary()}")
                self.record("source", "reused", out, pages=existing["pages"])
                return source_stage.Source(
                    path=Path(existing["path"]),
                    kind=existing["kind"],
                    sha256=existing["sha256"],
                    pages=tuple(source_stage.load_pages(out / "pages.json")),
                    markdown=(out / "source.md").read_text(encoding="utf-8"),
                    title=existing.get("title"),
                    ocr=source_stage.OcrRepair.from_dict(existing.get("ocr")),
                )
        self.progress(f"source: reading {path}")
        doc = source_stage.read(Path(path))
        if doc.ocr is not None:
            self.progress(f"  {doc.ocr.summary()}")
        source_stage.write(doc, out)
        self.record("source", "done", out, pages=len(doc.pages), chars=doc.char_count,
                    sha256=doc.sha256, kind=doc.kind)
        return doc

    # --- stage 1b --------------------------------------------------------

    def extract(
        self,
        doc: source_stage.Source,
        system: str,
        completer: llm.Completer | None = None,
        *,
        force: bool = False,
    ) -> ir.Adventure:
        out = self.dir / "extract"
        ir_path = out / "ir.json"
        if ir_path.exists() and not force:
            stored = json.loads((out / "chunks.json").read_text(encoding="utf-8"))
            holes = (self.state["stages"].get("extract") or {}).get("detail", {}).get("failed") or []
            # The title is an input like any other: it comes from the source, and a
            # cached IR carrying an older one would keep it forever. A run that read a
            # book as "Untitled adventure" would stay untitled however the book was
            # later named.
            title_changed = stored.get("title_hint") != doc.title
            if stored.get("source_sha256") == doc.sha256 and not title_changed and not holes:
                adventure = ir.load(ir_path)
                self.progress(f"extract: reusing {ir_path.name} ({len(stored['labels'])} chunks)")
                self.record("extract", "reused", ir_path, chunks=stored["count"],
                            counts=adventure.counts())
                return adventure
            if title_changed:
                self.progress(
                    f"extract: the source's title is now {doc.title!r}; merging again from "
                    "the chunks already extracted"
                )
            if holes:
                # An extraction with holes in it is not a finished extraction, and
                # reusing it would make the holes permanent.
                self.progress(
                    f"extract: {len(holes)} chunk(s) produced nothing last time; extracting again"
                )
        self.progress(f"extract: {doc.char_count} characters in chunks")
        report = extract_stage.run(
            doc.pages,
            out,
            system,
            completer or llm.openrouter,
            title_hint=doc.title,
            source_sha=doc.sha256,
            force=force,
            progress=self.progress,
        )
        adventure = report.adventure
        adventure.source = doc.info()
        adventure.slug = adventure.slug or ir.slugify(adventure.title)
        ir.save(adventure, ir_path)
        self.record(
            "extract",
            "partial" if report.failed else "done",
            ir_path,
            chunks=report.chunks,
            reused=report.reused,
            failed=report.failed,
            problems=report.problems,
            counts=adventure.counts(),
        )
        if report.failed:
            self.notices.append(
                f"extract: {len(report.failed)} of {report.chunks} chunk(s) produced nothing: "
                + ", ".join(report.failed)
            )
        return adventure

    # --- stage 2 ---------------------------------------------------------

    def enrich(
        self,
        adventure: ir.Adventure,
        completer: llm.Completer | None = None,
        *,
        cards_path: Path | None = None,
        force: bool = False,
    ) -> enrich_stage.Enrichment:
        out = self.dir / "enrich"
        artifact = out / "enrich.json"
        if artifact.exists() and not force:
            enrichment = enrich_stage.Enrichment.from_dict(
                json.loads(artifact.read_text(encoding="utf-8"))
            )
            if enrichment.failed_cards:
                # The same rule as the extraction: a stage that knows it is short
                # is not reusable as though it were whole.
                self.progress(
                    f"enrich: {len(enrichment.failed_cards)} card(s) failed last time; scoring again"
                )
            else:
                self.progress("enrich: reusing enrich.json")
                if cards_path is not None and enrichment.cards:
                    enrich_stage.merge_card_file(cards_path, enrichment.cards, adventure.title)
                self.record("enrich", "reused", artifact, cards=len(enrichment.cards),
                            problems=enrichment.problems)
                return enrichment
        self.progress(f"enrich: {len(adventure.npcs)} named NPC(s)")
        enrichment = enrich_stage.run(
            adventure, out, completer or llm.openrouter,
            cards_path=cards_path, progress=self.progress,
        )
        self.record(
            "enrich", "partial" if enrichment.failed_cards else "done", artifact,
            cards=len(enrichment.cards), problems=enrichment.problems,
            failed_cards=enrichment.failed_cards,
            cards_written=(json.loads((out / "cards-merge.json").read_text(encoding="utf-8"))["written"]
                           if (out / "cards-merge.json").exists() else []),
        )
        if enrichment.failed_cards:
            self.notices.append(
                f"enrich: {len(enrichment.failed_cards)} card(s) refused or never returned: "
                + ", ".join(enrichment.failed_cards)
            )
        return enrichment

    # --- stage 3 ---------------------------------------------------------

    def render(
        self,
        adventure: ir.Adventure,
        enrichment: enrich_stage.Enrichment | None,
        backend: str,
        *,
        options: dict[str, Any] | None = None,
    ) -> render_base.RenderResult:
        out = self.dir / "render" / backend
        renderer = render_base.get(backend)
        self.progress(f"render: {backend}")
        result = renderer.render(adventure, enrichment, out, options=options)
        self.record(
            "render", "partial" if not result.complete else "done", out, backend=backend,
            files=result.files, gaps=len(result.gaps), warnings=result.warnings,
            complete=result.complete,
        )
        if not result.complete:
            self.notices.append(
                f"render/{backend}: incomplete — " + "; ".join(result.warnings)
            )
        self.write_gap_manifest(adventure, enrichment, [result])
        return result

    def write_gap_manifest(
        self,
        adventure: ir.Adventure,
        enrichment: enrich_stage.Enrichment | None,
        results: list[render_base.RenderResult],
    ) -> Path:
        """One readable list of everything the source could not supply."""
        lines = [
            f"# {adventure.title} — what the source could not give us",
            "",
            f"Source: {adventure.source.path if adventure.source else 'unknown'}"
            + (f" ({adventure.source.pages} pages)" if adventure.source else ""),
            "",
            "Every entry below is a job for a person. Nothing here was filled in with a guess.",
            "",
        ]
        gaps = list(adventure.gaps)
        for result in results:
            gaps.extend(result.gaps)
        seen = set()
        for gap in gaps:
            key = (gap.what, gap.reason)
            if key in seen:
                continue
            seen.add(key)
            lines.append(f"- {gap.what} ({gap.severity}): {gap.reason}")
        if not gaps:
            lines.append("- nothing recorded as missing")
        problems: list[str] = []
        if enrichment:
            problems = list(enrichment.problems)
        if problems:
            lines += ["", "## Pipeline notes", ""]
            for problem in problems:
                lines.append(f"- {problem}")
        warnings: list[str] = []
        for result in results:
            warnings.extend(result.warnings)
        if warnings:
            lines += ["", "## Worth a look", ""]
            for warning in warnings:
                lines.append(f"- {warning}")
        path = self.dir / "GAPS.md"
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        (self.dir / "gaps.json").write_text(
            json.dumps([g.to_dict() for g in gaps], indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        return path

    # --- the whole thing -------------------------------------------------

    def convert(
        self,
        path: Path,
        *,
        system: str = "generic",
        backends: tuple[str, ...] = ("foundry",),
        cards_path: Path | None = None,
        options: dict[str, Any] | None = None,
        completer: llm.Completer | None = None,
        force: bool = False,
        only: str | None = None,
    ) -> dict[str, Any]:
        """Source to render, stage by stage, honouring `only` as a start point."""
        started = STAGES.index(only) if only in STAGES else 0
        doc = None
        adventure = None
        enrichment = None
        results = []

        if started <= 0:
            doc = self.source(path, force=force)
        if started <= 1:
            if doc is None:
                doc = self.source(path)
            adventure = self.extract(doc, system, completer, force=force)
        if started <= 2:
            if adventure is None:
                adventure = ir.load(self.dir / "extract" / "ir.json")
            enrichment = self.enrich(adventure, completer, cards_path=cards_path, force=force)
        if started <= 3:
            if adventure is None:
                adventure = ir.load(self.dir / "extract" / "ir.json")
            if enrichment is None and (self.dir / "enrich" / "enrich.json").exists():
                enrichment = enrich_stage.Enrichment.from_dict(
                    json.loads((self.dir / "enrich" / "enrich.json").read_text(encoding="utf-8"))
                )
            for backend in backends:
                results.append(self.render(adventure, enrichment, backend, options=options))

        incomplete = sorted(
            stage for stage in STAGES if self.stage_state(stage) == "partial"
        )
        self.state["finished"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
        self.state["notices"] = self.notices
        self._save()
        return {
            "adventure": adventure,
            "enrichment": enrichment,
            "results": results,
            "build": self.dir,
            #: False when a stage did less than the whole job. Every caller that
            #: can fail has to look at this: an adventure with a hole in it is not
            #: a finished conversion, and saying so is the entire point of the
            #: field.
            "ok": not incomplete,
            "incomplete": incomplete,
            "notices": self.notices,
        }

    def status(self) -> dict[str, Any]:
        rows = []
        for stage in STAGES:
            record = self.state["stages"].get(stage)
            rows.append({
                "stage": stage,
                "status": (record or {}).get("status", "absent"),
                "at": (record or {}).get("at"),
                "artifact": (record or {}).get("artifact"),
            })
        return {"slug": self.state.get("slug"), "dir": str(self.dir), "stages": rows,
                "finished": self.state.get("finished"),
                "notices": self.state.get("notices") or [],
                "ok": not any(row["status"] == "partial" for row in rows)}

```


# adventurekit/systems.py

```
"""adventurekit.systems — what makes one game system different from another.

Everything that varies between game systems lives in this one file. The IR, the
stages and the backends are system-agnostic; a system profile supplies the
vocabulary the extraction prompt needs and the document types a backend has to
emit.

Adding a system means adding an entry to `PROFILES`. It does not mean touching
extraction, enrichment, or a renderer.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class SystemProfile:
    """One game system's shape."""

    id: str
    name: str
    #: Foundry's system id, when the system has one. Absent when it does not.
    foundry_system: str | None = None
    #: The character-sheet document type a stat block becomes.
    actor_type: str | None = None
    #: Types an extracted item may take, in the system's own vocabulary.
    item_types: tuple[str, ...] = ()
    #: The percentile or die-scale the printed numbers are on, for the prompt.
    scale: str = ""
    #: Stat-block guidance handed to the extraction prompt.
    statblock: str = ""
    #: Named stats a stat block is expected to print, when the system prints them.
    key_stats: tuple[str, ...] = ()
    aliases: tuple[str, ...] = field(default=())

    def prompt_block(self) -> str:
        lines = [f"Game system: {self.name} (id `{self.id}`)."]
        if self.scale:
            lines.append(f"Printed number scale: {self.scale}")
        if self.statblock:
            lines.append(self.statblock.strip())
        if self.key_stats:
            lines.append(
                "Stats a block usually prints, to look for and copy exactly: "
                + ", ".join(self.key_stats)
            )
        if self.item_types:
            lines.append("Item types this system uses: " + ", ".join(self.item_types))
        return "\n".join(lines)


DELTA_GREEN = SystemProfile(
    id="deltagreen",
    name="Delta Green",
    foundry_system="deltagreen",
    actor_type="npc",
    item_types=("weapon", "armor", "gear", "tome", "ritual", "bond", "motivation", "profession"),
    scale=(
        "attributes and skills are percentiles 1-100; attributes are sometimes printed on a "
        "3-18 scale in older material, so copy what is printed and do not convert"
    ),
    statblock=(
        "A Delta Green stat block prints attributes (STR, CON, DEX, INT, POW, CHA), derived "
        "values (HP, WP, SAN), and a skill list of name-and-percentile pairs. An NPC also often "
        "prints attacks with a percentile and a damage expression, armour as a number or a "
        "named material, and a short list of special abilities. Some published scenarios print "
        "NPCs as prose with only the skills that matter; in that case the block is prose and the "
        "fields are only the numbers the prose actually gives."
    ),
    key_stats=("STR", "CON", "DEX", "INT", "POW", "CHA", "HP", "WP", "SAN", "Bond"),
    aliases=("delta green", "dg", "deltagreen"),
)

DND5E = SystemProfile(
    id="dnd5e",
    name="Dungeons & Dragons 5th Edition",
    foundry_system="dnd5e",
    actor_type="npc",
    item_types=("weapon", "equipment", "consumable", "spell", "feat", "loot", "tool"),
    scale="attributes are 1-20 with a signed modifier; hit points are a die expression plus a flat value",
    statblock=(
        "A 5e stat block prints an Armour Class, Hit Points with its dice expression, a speed, "
        "six ability scores with modifiers and saving throws, a list of skills, senses, "
        "languages, a challenge rating, and a set of named actions. Copy every number and every "
        "dice expression exactly as printed."
    ),
    key_stats=("AC", "HP", "STR", "DEX", "CON", "INT", "WIS", "CHA", "CR"),
    aliases=("dnd5e", "5e", "d&d 5e"),
)

GENERIC = SystemProfile(
    id="generic",
    name="Generic",
    scale="unknown; copy printed numbers exactly and do not convert them",
    statblock=(
        "No system shape is known for this adventure. Record each stat block as the printed text, "
        "verbatim, with no fields lifted out of it. Do not guess at a schema."
    ),
    aliases=("generic", "system-agnostic", "agnostic"),
)

PROFILES: tuple[SystemProfile, ...] = (DELTA_GREEN, DND5E, GENERIC)


def resolve(name: str | None) -> SystemProfile:
    """Find a profile by id, alias, or Foundry system id. Unknown names fail loud."""
    if not name:
        return GENERIC
    wanted = name.strip().lower()
    for profile in PROFILES:
        if wanted == profile.id or wanted in profile.aliases:
            return profile
        if profile.foundry_system and wanted == profile.foundry_system:
            return profile
    known = ", ".join(p.id for p in PROFILES)
    raise KeyError(f"unknown game system {name!r}; known systems: {known}")


def listing() -> list[dict[str, str | None]]:
    return [
        {"id": p.id, "name": p.name, "foundry_system": p.foundry_system}
        for p in PROFILES
    ]

```
