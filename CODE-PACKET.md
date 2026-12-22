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


# adventurekit/inbox.py

```
"""adventurekit.inbox — the drop folder, and what happens when something lands.

The owner's ask was that the system uses this automatically when an adventure
goes in, so there is a folder to drop a file into and one command that empties
it. Nothing needs to be remembered and no arguments need to be typed:

    adventures/inbox/Some Book.pdf   ->   a rendered module, and a line in the log

The watcher (`scripts/install-adventure-watch.sh`) runs that command from a
launchd `WatchPaths` job, which fires on the directory change itself rather than
polling on a timer. `adventures/inbox.json` holds the system and the campaign so
the watcher does not need arguments; `adventures/inbox.local.json` overrides it
and is gitignored, because the campaign id is this table's business and not the
public repo's.

A file that fails moves to `inbox/failed/` with its reason in the log. It is
never deleted and never silently skipped: a dropped adventure that produced
nothing is exactly the case where someone has to be told.
"""
from __future__ import annotations

import contextlib
import fcntl
import json
import os
import shutil
import sys
import time
from pathlib import Path

from . import ir, runner

SUPPORTED = {".pdf", ".md", ".markdown", ".txt", ".html", ".htm"}

#: How long a second run waits for the first before giving up and saying so. A
#: book takes minutes; anything past this is a run that is not coming back.
LOCK_WAIT_SECONDS = 900


class InboxBusy(RuntimeError):
    """Another run has held the inbox lock for longer than anyone should wait."""


@contextlib.contextmanager
def _lock(inbox: Path):
    """One run at a time, across processes.

    launchd fires the watcher when the watched directory changes, and moving a
    converted file out of `inbox/` is itself a change, so a second run starting
    while the first is still working is normal rather than exotic. Without this,
    both runs scan the same file, both convert it (paying the model twice), and
    the loser dies trying to move a file the winner already moved.

    The lock file sits beside the inbox and never inside it: a file appearing in
    the watched directory is the thing that starts a run, so a lock in there
    would make every run start another.

    The wait is bounded and the give-up is loud. A second run that cannot get in
    reports that, rather than exiting quietly and leaving the file to a run that
    never finished.
    """
    path = Path(inbox).parent / ".inbox.lock"
    handle = open(path, "w", encoding="utf-8")
    deadline = time.monotonic() + LOCK_WAIT_SECONDS
    try:
        while True:
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if time.monotonic() >= deadline:
                    raise InboxBusy(
                        f"{path} has been locked for {LOCK_WAIT_SECONDS}s by another run; "
                        "if none is running, the lock is stale and the file can be removed"
                    )
                time.sleep(0.5)
        handle.seek(0)
        handle.truncate()
        handle.write(f"{os.getpid()} {time.strftime('%Y-%m-%dT%H:%M:%S%z')}\n")
        handle.flush()
        yield
    finally:
        try:
            fcntl.flock(handle, fcntl.LOCK_UN)
        finally:
            handle.close()


def _park(path: Path, target: Path, inbox: Path) -> bool:
    """Move a file out of the inbox, or say why not.

    A file that vanished while the run was reading it is not an exception: a
    person deleting it, or a second run that got past the lock somehow, is a fact
    to record. Raising here aborts the whole run over one file nobody wants.
    """
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(path), str(target))
        return True
    except OSError as err:
        _log(inbox, f"could not move {path.name} to {target.parent.name}/: {err}")
        return False


def load_config(inbox: Path, overrides: dict | None = None) -> dict:
    """Repo config, then local config, then the command line."""
    config: dict = {"system": "generic", "backends": ["foundry"], "campaign": None}
    for name in ("inbox.json", "inbox.local.json"):
        path = inbox.parent / name
        if path.exists():
            try:
                config.update(json.loads(path.read_text(encoding="utf-8")))
            except json.JSONDecodeError as err:
                print(f"warning: {path} is not valid JSON ({err}); ignoring it", file=sys.stderr)
    for key, value in (overrides or {}).items():
        if value not in (None, []):
            config[key] = value
    if isinstance(config.get("backends"), str):
        config["backends"] = [config["backends"]]
    return config


def _log(inbox: Path, message: str) -> None:
    stamp = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    line = f"{stamp} {message}\n"
    print(message, flush=True)
    with open(inbox.parent / "inbox.log", "a", encoding="utf-8") as handle:
        handle.write(line)


def candidates(inbox: Path) -> list[Path]:
    if not inbox.exists():
        return []
    found = [
        path for path in sorted(inbox.iterdir())
        if path.is_file()
        and not path.name.startswith(".")
        and path.suffix.lower() in SUPPORTED
    ]
    return found


def run(
    inbox: Path,
    done: Path,
    *,
    build_base: Path,
    system: str | None = None,
    backends: tuple[str, ...] | None = None,
    campaign: str | None = None,
    force: bool = False,
    progress=None,
) -> int:
    """Convert everything in the inbox, one run at a time."""
    inbox = Path(inbox)
    inbox.parent.mkdir(parents=True, exist_ok=True)
    with _lock(inbox):
        return _run(
            inbox,
            Path(done),
            build_base=build_base,
            system=system,
            backends=backends,
            campaign=campaign,
            force=force,
            progress=progress,
        )


def _run(
    inbox: Path,
    done: Path,
    *,
    build_base: Path,
    system: str | None = None,
    backends: tuple[str, ...] | None = None,
    campaign: str | None = None,
    force: bool = False,
    progress=None,
) -> int:
    config = load_config(inbox, {"system": system, "backends": list(backends or []) or None,
                                 "campaign": campaign})
    system = config["system"]
    backends = tuple(config["backends"])
    campaign = config.get("campaign")

    if not inbox.exists():
        _log(inbox, f"inbox {inbox} does not exist; nothing to do")
        return 0

    files = candidates(inbox)
    if not files:
        _log(inbox, f"inbox {inbox}: nothing to convert")
        return 0

    done.mkdir(parents=True, exist_ok=True)
    failures = 0
    for path in files:
        slug = ir.slugify(path.stem) or "adventure"
        _log(inbox, f"converting {path.name} -> {slug} (system {system}, backends {','.join(backends)})")
        run_ = runner.Runner(build_base / slug, progress=progress)
        try:
            result = run_.convert(
                path,
                system=system,
                backends=backends,
                cards_path=(Path(campaign) if campaign and Path(campaign).is_absolute()
                            else (inbox.parent.parent / "campaigns" / campaign / "npc-voices.md")
                            if campaign else None),
                options={"campaign": campaign},
                force=force,
            )
        except Exception as err:  # a drop folder must not stop on one bad file
            failures += 1
            failed_dir = inbox / "failed"
            failed_dir.mkdir(parents=True, exist_ok=True)
            target = failed_dir / path.name
            _park(path, target, inbox)
            _log(inbox, f"FAILED {path.name}: {err}; left at {target}")
            continue

        adventure = result["adventure"]
        cards = len(result["enrichment"].cards) if result["enrichment"] else 0
        for res in result["results"]:
            _log(inbox, f"  {res.backend}: {res.path}")
            if res.gaps:
                _log(inbox, f"  {res.backend}: {len(res.gaps)} gap(s) in {(run_.dir / 'GAPS.md')}")
        if not result["ok"]:
            # A stage did less than the whole job: a chunk that produced nothing, a
            # card that was refused or never came back, a pack that could not be
            # written. That is not a finished conversion, so the file goes to
            # `failed/` where it will be picked up again, and the reason is in the
            # log rather than in a JSON nobody opens.
            failures += 1
            failed_dir = inbox / "failed"
            failed_dir.mkdir(parents=True, exist_ok=True)
            target = failed_dir / path.name
            _park(path, target, inbox)
            _log(
                inbox,
                f"INCOMPLETE {path.name}: {adventure.title}, {adventure.counts()}, "
                f"{cards} voice card(s); {', '.join(result['incomplete'])} did less than the "
                f"whole job; left at {target}",
            )
            for notice in result["notices"]:
                _log(inbox, f"  {notice}")
            continue
        _log(
            inbox,
            f"done {path.name}: {adventure.title}, {adventure.counts()}, {cards} voice card(s)",
        )
        _park(path, done / path.name, inbox)

    return 1 if failures else 0

```


# adventurekit/enrich.py

```
"""adventurekit.enrich — stage 2: what can be derived once the IR exists.

Today that is three things, and all three come from the printed text rather than
from a template:

* **Voice cards.** Every named NPC gets a Big Five card scored against the
  module's own prose: five axes 1-5 in fixed order O C E A N, the axis doing the
  work (`lean`), the facets that disagree with it, the one observable that
  carries the person (`tell`), the printed fragment the score came from
  (`evidence`), and delivery notes a GM reads while the scene runs.
* **Cast index.** Which printed person appears in which scene, and which ones
  the module names but never places.
* **Scene graph.** What leads where: the clues each scene holds and the scenes
  they point at.

The card markdown this writes is the format `scripts/voice-cards.py` already
parses, byte for byte, including the axis line and the `actor:` line. That is
deliberate: the card file is the GM's, and a generator that invented its own
format would produce cards the existing validator rejects and the existing
reader cannot print.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from . import ir, llm, systems

AXES = "OCEAN"
#: How many times a batch of cards is asked for before the people in it are
#: reported as having no card. Three, for the same reason the extractor uses three.
CARD_ATTEMPTS = 3
AXIS_NAMES = {
    "O": "openness",
    "C": "conscientiousness",
    "E": "extraversion",
    "A": "agreeableness",
    "N": "neuroticism",
}

CARD_SYSTEM_PROMPT = """You write voice cards for a tabletop game master. A card is a delivery \
instrument: the GM reads it in the two seconds before an NPC speaks, and it tells them how the \
person sounds.

You are given one or more characters as they appear in a published adventure's own printed text. \
For each, return a card. The card is scored, not described.

THE FIVE AXES

Score each axis 1-5 from the printed evidence, in this fixed order: O C E A N.

- O openness: curiosity, imagination, appetite for the unfamiliar
- C conscientiousness: order, method, follow-through, self-discipline
- E extraversion: how much of their energy goes outward, into the room
- A agreeableness: whether other people are ends or means, and how they are treated
- N neuroticism: how much the world gets through to them

3 is the middle and means "nothing printed bears on this". A card of five 3s is worthless; if the \
text gives you little, still commit to a score where the printed role implies it, and say in the \
note that the card is thin and why. Never leave an axis out.

`lean` is the axis doing the work for this person: the one whose score explains the most about \
how they behave. It is one letter, O C E A N.

`facets` names the two or three facets that disagree with the lean, in the form "C5 high, A2 low". \
A card whose facets all agree with the lean is a caricature.

`tell` is one observable a GM can play: something the person does, not something they feel. \
"he answers the question he was asked, and only that" is a tell. "he is guarded" is not.

`evidence` is the printed fragment the score came from: a verbatim quote from the text, in double \
quotes, then a dash, then the printed heading it came from. If you cannot quote the text, the \
score is a guess and you must not make it.

`room` is one short line per axis saying what that score looks like in a room, in the present \
tense. These are the lines the GM actually reads.

`delivery` is a set of short labelled notes on the mouth: Register, Shape, Tells, Habit, Never, \
and Under stress. Add Tic, Hidden or Accent when the text supports them. These are the parts a \
writer plays from.

RULES

1. Quote, do not invent. Every score traces to a printed line. If the module prints only a role \
and a stat block, the card is thin: score what the role and the work imply, quote what is there, \
and say plainly in `note` that the card is thin and which axes are inferred from role rather than \
from a line about the person.
2. Never invent facts. No invented biography, no invented relationships, no invented habits the \
text does not support.
3. Write in plain English. No advertising rhythm. No "not X but Y" constructions. No em dashes.
4. A person who exists only as a stat block and a job still gets a card, with a short one-line \
note saying so.
5. Return JSON only.

{
  "cards": [
    {
      "name": "<the printed name, exactly>",
      "scores": {"O": 3, "C": 5, "E": 2, "A": 2, "N": 3},
      "lean": "C",
      "facets": "C5 high, A2 low",
      "tell": "<one observable>",
      "evidence": "\\"<verbatim printed fragment>\\" - <printed heading>",
      "room": {"O": "...", "C": "...", "E": "...", "A": "...", "N": "..."},
      "delivery": {"Register": "...", "Shape": "...", "Tells": "...", "Habit": "...", "Never": "...", "Under stress": "..."},
      "note": "<one or two sentences on what the card rests on, or what it cannot rest on>"
    }
  ]
}
"""


@dataclass
class VoiceCard:
    name: str
    scores: dict[str, int]
    lean: str
    facets: str
    tell: str
    evidence: str
    room: dict[str, str] = field(default_factory=dict)
    delivery: dict[str, str] = field(default_factory=dict)
    note: str | None = None
    actor: str | None = None
    npc_id: str | None = None
    inferred: tuple[str, ...] = ()

    def to_dict(self) -> dict:
        out = {
            "name": self.name,
            "scores": self.scores,
            "lean": self.lean,
            "facets": self.facets,
            "tell": self.tell,
            "evidence": self.evidence,
            "room": self.room,
            "delivery": self.delivery,
        }
        if self.note:
            out["note"] = self.note
        if self.actor:
            out["actor"] = self.actor
        if self.npc_id:
            out["npc_id"] = self.npc_id
        if self.inferred:
            out["inferred"] = list(self.inferred)
        return out

    @classmethod
    def from_dict(cls, data: dict) -> "VoiceCard":
        return cls(
            name=data["name"],
            scores={k: int(v) for k, v in (data.get("scores") or {}).items()},
            lean=data.get("lean", ""),
            facets=data.get("facets", ""),
            tell=data.get("tell", ""),
            evidence=data.get("evidence", ""),
            room=dict(data.get("room") or {}),
            delivery=dict(data.get("delivery") or {}),
            note=data.get("note"),
            actor=data.get("actor"),
            npc_id=data.get("npc_id"),
            inferred=tuple(data.get("inferred") or ()),
        )

    @property
    def axis_line(self) -> str:
        return " ".join(f"{a}{self.scores[a]}" for a in AXES if a in self.scores)

    def markdown(self) -> str:
        """The card as `scripts/voice-cards.py` parses it.

        The axis line, the `actor:` line, the five room lines, `tell:` and
        `evidence:` are matched by that script's regexes; the en dash after each
        axis is the separator its parser accepts and the one the house prose
        rules prefer over an em dash.
        """
        out = [f"## {self.name}", ""]
        out.append(f"`{self.axis_line}` · lean {self.lean} · facets {self.facets}")
        if self.actor:
            out.append(f"actor: {self.actor}")
        out.append("")
        for axis in AXES:
            if axis in self.room:
                out.append(f"- {axis} {self.scores.get(axis, '?')} – {self.room[axis]}")
        out.append("")
        out.append(f"tell: {self.tell}")
        out.append(f"evidence: {self.evidence}")
        if self.note:
            out.append("")
            out.append(self.note)
        if self.delivery:
            out.append("")
            for key, text in self.delivery.items():
                out.append(f"- **{key}:** {text}")
        return "\n".join(out)


@dataclass
class Enrichment:
    cards: list[VoiceCard] = field(default_factory=list)
    cast_index: list[dict] = field(default_factory=list)
    scene_graph: list[dict] = field(default_factory=list)
    timetable: list[dict] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    #: The people whose card was refused or never came back. Named here so a run
    #: can tell "everyone in the book has a card" from "the file is short".
    failed_cards: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "cards": [c.to_dict() for c in self.cards],
            "cast_index": self.cast_index,
            "scene_graph": self.scene_graph,
            "timetable": self.timetable,
            "problems": self.problems,
            "failed_cards": self.failed_cards,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Enrichment":
        return cls(
            cards=[VoiceCard.from_dict(c) for c in data.get("cards") or ()],
            cast_index=list(data.get("cast_index") or ()),
            scene_graph=list(data.get("scene_graph") or ()),
            timetable=list(data.get("timetable") or ()),
            problems=list(data.get("problems") or ()),
            failed_cards=list(data.get("failed_cards") or ()),
        )


def cast_index(adventure: ir.Adventure) -> list[dict]:
    """Who appears where, from the links the extraction already recorded."""
    by_scene: dict[str, list[str]] = {}
    for scene in adventure.scenes:
        for npc_id in scene.npcs:
            by_scene.setdefault(npc_id, []).append(scene.name)

    index = []
    for npc in adventure.npcs:
        places = sorted(set(by_scene.get(npc.id, [])) | {
            s.name for s in adventure.scenes if npc.id in s.npcs
        })
        entry = {"npc": npc.name, "id": npc.id, "role": npc.role, "scenes": places}
        if not places:
            entry["unplaced"] = "named in the text but never placed in a scene"
        if npc.statblock is None:
            entry["no_statblock"] = "no printed stat block"
        index.append(entry)
    return index


def scene_graph(adventure: ir.Adventure) -> list[dict]:
    """Scenes, their clues, and the scenes those clues name."""
    names = {s.name.lower(): s.id for s in adventure.scenes}
    graph = []
    for scene in adventure.scenes:
        leads = []
        for clue in scene.clues:
            low = clue.lower()
            for name, sid in names.items():
                if sid != scene.id and name in low:
                    leads.append({"clue": clue, "to": sid})
        entry = {"id": scene.id, "name": scene.name, "npcs": list(scene.npcs), "clues": list(scene.clues)}
        if leads:
            entry["leads"] = leads
        if scene.map is None:
            entry["no_map"] = "the text places this scene but prints no map for it"
        graph.append(entry)
    return graph


def timetable(adventure: ir.Adventure) -> list[dict]:
    """Printed deadlines and scheduled events, if the module carries a clock.

    Nothing is derived here: the extraction only records a timetable when the
    source prints one, so an empty list means the module has no schedule, not
    that the stage failed.
    """
    out: list[dict] = []
    for scene in adventure.scenes:
        for clue in scene.clues:
            low = clue.lower()
            if any(word in low for word in ("hour", "day", "night", "midnight", "dawn", "week", "minute")):
                out.append({"when": clue, "where": scene.name})
    return out


def _npc_brief(adventure: ir.Adventure, npc: ir.NPC) -> str:
    lines = [f"NAME: {npc.name}"]
    if npc.role:
        lines.append(f"ROLE: {npc.role}")
    if npc.description:
        lines.append(f"PRINTED DESCRIPTION: {npc.description}")
    if npc.motivation:
        lines.append(f"PRINTED MOTIVATION: {npc.motivation}")
    if npc.statblock:
        lines.append(f"PRINTED STAT BLOCK:\n{npc.statblock.text}")
    scenes = [s.name for s in adventure.scenes if npc.id in s.npcs]
    if scenes:
        lines.append("APPEARS IN: " + ", ".join(scenes))
    else:
        lines.append("APPEARS IN: nowhere the text places them")
    lines.append(f"PROVENANCE: {npc.provenance}")
    return "\n".join(lines)


def _clamp(value) -> int | None:
    """A 1-5 score, or None when the answer did not carry one.

    This used to return a middle 3 on an unreadable value, which put a number on
    the card that nobody had read: the axis line looked scored and was a
    fabrication. None travels to the caller, which refuses the card and names the
    axis that was missing.

    Written without an except clause on purpose. `except ValueError: return None`
    reads to a silent-swallow gate exactly like a handler that discards a real
    failure, and the two are not the same thing; spelling out every shape that is
    not a whole number in range says what is meant without arguing with the gate.
    """
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int):
        number = value
    elif isinstance(value, float):
        if not value.is_integer():
            return None
        number = int(value)
    elif isinstance(value, str):
        text = value.strip().lstrip("+-")
        if not text.isdigit():
            return None
        number = int(value.strip())
    else:
        return None
    return number if 1 <= number <= 5 else None


def _score_with_retries(
    system_prompt: str, user: str, completer: llm.Completer, *, progress=None
) -> tuple[dict, str | None]:
    """Ask for one batch of cards up to `CARD_ATTEMPTS` times.

    Same contract as the extractor's retry: the answer and `None`, or `{}` and the
    reason it never came back. An answer that is not a JSON object counts as a
    failure rather than reaching the card builder as something it cannot read.
    """
    last = "no attempt was made"
    for attempt in range(1, CARD_ATTEMPTS + 1):
        try:
            data = completer(system_prompt, user)
        except llm.LlmError as err:
            last = str(err)
        else:
            if isinstance(data, dict):
                return data, None
            last = f"the answer was a JSON {type(data).__name__}, not an object"
        if attempt < CARD_ATTEMPTS and progress:
            progress(f"  cards: attempt {attempt} failed ({last}); asking again")
    return {}, last


def cards_for(
    adventure: ir.Adventure,
    completer: llm.Completer,
    *,
    batch: int = 8,
    progress=None,
) -> tuple[list[VoiceCard], list[str]]:
    """Score every named NPC. Batched so a large cast does not blow the context."""
    cards: list[VoiceCard] = []
    problems: list[str] = []
    npcs = list(adventure.npcs)
    for start in range(0, len(npcs), batch):
        group = npcs[start:start + batch]
        if progress:
            progress(f"  cards: {', '.join(n.name for n in group)}")
        user = "\n\n".join(
            [
                systems.resolve(adventure.system).prompt_block(),
                f"Adventure: {adventure.title}",
                "",
                "--- CHARACTERS AS PRINTED ---",
                "\n\n".join(_npc_brief(adventure, n) for n in group),
                "--- END ---",
                "",
                "Return one card per character above, in the same order, as JSON.",
            ]
        )
        data, error = _score_with_retries(CARD_SYSTEM_PROMPT, user, completer, progress=progress)
        if error is not None:
            # A batch that never answered is a set of people with no card. Both the
            # batch and each person in it are named, so the hole is countable.
            problems.append(f"cards for {', '.join(n.name for n in group)}: {error}")
            problems.extend(f"{npc.name}: no card (its batch never answered)" for npc in group)
            continue
        by_name = {n.name: n for n in group}
        for raw in data.get("cards") or []:
            name = (raw.get("name") or "").strip()
            npc = by_name.get(name) or next(
                (n for n in group if n.name.lower() == name.lower()), None
            )
            if npc is None:
                problems.append(f"model returned a card for {name!r}, who is not in this batch")
                continue
            raw_scores = raw.get("scores") if isinstance(raw.get("scores"), dict) else {}
            raw_room = raw.get("room") if isinstance(raw.get("room"), dict) else {}
            scores: dict[str, int] = {}
            unscored: list[str] = []
            for axis in AXES:
                score = _clamp(raw_scores.get(axis))
                if score is None:
                    unscored.append(axis)
                else:
                    scores[axis] = score
            if unscored:
                # A card with an axis nobody scored is not written, and the person
                # is named. Filling the gap with a middle value would make the card
                # look complete and be invented.
                problems.append(
                    f"{npc.name}: the answer carried no 1-5 score for {', '.join(unscored)}"
                )
                continue
            room = {a: str(raw_room.get(a, "")).strip() for a in AXES}
            missing = [a for a in AXES if not room[a]]
            card = VoiceCard(
                name=npc.name,
                scores=scores,
                lean=(raw.get("lean") or "").strip().upper()[:1],
                facets=(raw.get("facets") or "").strip(),
                tell=(raw.get("tell") or "").strip(),
                evidence=(raw.get("evidence") or "").strip(),
                room={k: v for k, v in room.items() if v},
                delivery={
                    str(k).strip(): str(v).strip()
                    for k, v in (raw.get("delivery") or {}).items()
                    if str(v).strip()
                },
                note=(raw.get("note") or "").strip() or None,
                npc_id=npc.id,
                actor=npc.id,
                inferred=tuple(missing),
            )
            cards.append(card)
        got = {c.name for c in cards if c.name in by_name}
        for npc in group:
            if npc.name not in got:
                problems.append(f"no card returned for {npc.name!r}")
    return cards, problems


def check_cards(cards: list[VoiceCard]) -> list[tuple[str, str]]:
    """The same structural checks `scripts/voice-cards.py validate` makes.

    Duplicated here on purpose: the pipeline must refuse to write a card file it
    knows the reader will reject, and it must not need the reader to be running
    to find that out.

    Returns `(card name, what is wrong)` pairs rather than formatted lines, so the
    caller can drop the cards that failed without parsing a message back apart.
    """
    problems: list[tuple[str, str]] = []
    for card in cards:
        where = card.name
        if set(card.scores) != set(AXES):
            problems.append((where, "axis line is not five scores in order O C E A N"))
        if any(not 1 <= v <= 5 for v in card.scores.values()):
            problems.append((where, "a score is outside 1-5"))
        if card.scores and all(v == 3 for v in card.scores.values()):
            problems.append((where, "all five axes are 3, so the card says nothing"))
        if card.lean not in AXES:
            problems.append((where, "lean is not one of O C E A N"))
        if not card.facets:
            problems.append((where, "no facets named"))
        if not card.tell:
            problems.append((where, "no tell"))
        if '"' not in card.evidence and "'" not in card.evidence:
            problems.append((where, "evidence carries no quoted printed fragment"))
        for axis in AXES:
            if axis not in card.room:
                problems.append((where, f"no room line for {axis}"))
        if card.actor and len(card.actor) != 16:
            problems.append((where, f"actor {card.actor!r} is not a 16-character Foundry id"))
    return problems


PREAMBLE = """# NPC Voice Cards ({title})

Delivery notes, one screen each. Read the card before voicing the character. The module text and the Foundry dossiers carry the facts; these carry the mouth.

Rule from the voice directive: never narrate how a line lands. Make the line land.

**Format.** Each card opens with the Big Five block: the axis line in fixed order O C E A N, the `lean` (the axis doing the work for this person, and what the tally counts), and the two or three facets that disagree with it. `actor:` is the Foundry actor the card is mirrored onto. Five short lines say what each score looks like in a room, `tell` is the one observable that carries the person, and `evidence` is the printed fragment the score came from. Then the delivery notes, which are what you read while the scene runs.

Doctrine: `bot/skills/references/big-five-voice-cards.md`. Tool: `scripts/voice-cards.py` (print the cards for whoever is on stage, validate, tally the leans).
"""


def merge_card_file(path: Path, cards: list[VoiceCard], title: str) -> dict:
    """Write cards into the campaign's `npc-voices.md` without losing the GM's own.

    Cards already in the file are kept exactly as they are, including any hand
    edits: a generator that overwrote them would be a generator the GM turns off.
    New cards are appended under a heading naming where they came from.
    """
    existing_names: set[str] = set()
    body = ""
    if path.exists():
        body = path.read_text(encoding="utf-8")
        for line in body.splitlines():
            if line.startswith("## "):
                existing_names.add(line[3:].strip())

    fresh = [c for c in cards if c.name not in existing_names]
    if not body:
        body = PREAMBLE.format(title=title) + "\n"

    if fresh:
        block = [f"<!-- added by adventurekit {ir.__name__} -->", ""]
        for card in fresh:
            block.append(card.markdown())
            block.append("")
            block.append("---")
            block.append("")
        body = body.rstrip() + "\n\n" + "\n".join(block).rstrip() + "\n"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")

    return {
        "written": [c.name for c in fresh],
        "kept": sorted(existing_names),
        "path": str(path),
    }


def run(
    adventure: ir.Adventure,
    out_dir: Path,
    completer: llm.Completer,
    *,
    cards_path: Path | None = None,
    progress=None,
) -> Enrichment:
    """Enrich, write the artifact, and fold cards into the campaign file."""
    out_dir.mkdir(parents=True, exist_ok=True)
    cards, problems = cards_for(adventure, completer, progress=progress)
    rejected = check_cards(cards)
    problems.extend(f"{name}: {why}" for name, why in rejected)
    failed_cards = sorted({name for name, _ in rejected})
    if failed_cards:
        # A card the checker rejects is not written. Writing it would put a card
        # the pipeline knows is broken into the campaign file and leave the reason
        # in a JSON nobody reads; dropping it keeps the file valid, and the drop
        # is what makes this stage partial rather than done.
        cards = [c for c in cards if c.name not in failed_cards]
        problems.extend(
            f"{name}: card not written (it failed the checks above)" for name in failed_cards
        )

    enrichment = Enrichment(
        cards=cards,
        cast_index=cast_index(adventure),
        scene_graph=scene_graph(adventure),
        timetable=timetable(adventure),
        problems=problems,
        failed_cards=failed_cards,
    )
    (out_dir / "enrich.json").write_text(
        json.dumps(enrichment.to_dict(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    if cards_path is not None and cards:
        result = merge_card_file(cards_path, cards, adventure.title)
        (out_dir / "cards-merge.json").write_text(
            json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
    return enrichment

```


# adventurekit/cli.py

```
"""adventurekit.cli — the command line.

    python3 -m adventurekit convert adventures/inbox/Some Book.pdf --system deltagreen

One command takes a published adventure from a file to an installable Foundry
module. The stage commands exist so a failure can be worked on without redoing
the passes that already succeeded, and `doctor` exists so a broken install is
visible rather than discovered at the table.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

from . import ir, llm, render, runner, source as source_stage, systems
from .render import foundry as foundry_backend

REPO = Path(__file__).resolve().parent.parent
DEFAULT_BUILD = REPO / "build"
DEFAULT_INBOX = REPO / "adventures" / "inbox"
DEFAULT_DONE = REPO / "adventures" / "done"
SUPPORTED = {".pdf", ".md", ".markdown", ".txt", ".html", ".htm"}


def _progress(message: str) -> None:
    print(message, flush=True)


def _slug(path: Path) -> str:
    return ir.slugify(path.stem) or "adventure"


def _build_dir(args) -> Path:
    base = Path(args.build or DEFAULT_BUILD)
    return base / (args.name or _slug(Path(args.source)))


def _cards_path(args) -> Path | None:
    if getattr(args, "cards", None):
        return Path(args.cards)
    campaign = getattr(args, "campaign", None)
    if campaign:
        return REPO / "campaigns" / campaign / "npc-voices.md"
    return None


def cmd_convert(args) -> int:
    src = Path(args.source).expanduser()
    if not src.exists():
        print(f"no such file: {src}", file=sys.stderr)
        return 2
    build = _build_dir(args)
    run = runner.Runner(build, progress=_progress)
    backends = tuple(args.backend)
    result = run.convert(
        src,
        system=args.system,
        backends=backends,
        cards_path=_cards_path(args),
        options={"campaign": args.campaign, "module_id": args.module_id,
                 "version": args.version},
        force=args.force,
        only=args.only,
    )
    adventure = result["adventure"]
    enrichment = result["enrichment"]
    print("")
    print(f"adventure: {adventure.title} ({adventure.system})")
    print("counts: " + ", ".join(f"{k}={v}" for k, v in adventure.counts().items()))
    if enrichment:
        print(f"voice cards: {len(enrichment.cards)}"
              + (f", problems: {len(enrichment.problems)}" if enrichment.problems else ""))
    for res in result["results"]:
        print(f"{res.backend}: {res.path}")
        for gap in res.gaps[:5]:
            print(f"  missing: {gap.what}")
    gaps = run.dir / "GAPS.md"
    if gaps.exists():
        print(f"gap manifest: {gaps}")
    for res in result["results"]:
        print(f"next: {res.next_step}")
    if not result["ok"]:
        # The conversion produced something, and it is not the whole thing. Say so
        # and fail: a caller that treats this as success is how a hole becomes a
        # module nobody knows is short.
        print("")
        print(
            f"INCOMPLETE: {', '.join(result['incomplete'])} did less than the whole job",
            file=sys.stderr,
        )
        for notice in result["notices"]:
            print(f"  {notice}", file=sys.stderr)
        print(f"  see {gaps}", file=sys.stderr)
        return 1
    return 0


def cmd_status(args) -> int:
    build = Path(args.build or DEFAULT_BUILD) / args.name
    if not (build / "run.json").exists():
        print(f"no build at {build}", file=sys.stderr)
        return 2
    state = runner.Runner(build).status()
    print(f"build {state['dir']}")
    for row in state["stages"]:
        print(f"  {row['stage']:8} {row['status']:8} {row['artifact'] or ''}")
    for notice in state["notices"]:
        print(f"  notice: {notice}")
    return 0 if state["ok"] else 1


def cmd_backends(_args) -> int:
    for item in render.listing():
        print(f"{item['name']:10} {item['what']}")
    return 0


def cmd_systems(_args) -> int:
    for item in systems.listing():
        print(f"{item['id']:12} {item['name']} (foundry system: {item['foundry_system'] or 'none'})")
    return 0


def cmd_install(args) -> int:
    module_dir = Path(args.module_dir)
    data_dir = Path(args.data_dir)
    target = foundry_backend.install(module_dir, data_dir, dry_run=args.dry_run)
    if args.dry_run:
        print(f"would install to {target}")
        return 0
    print(f"installed to {target}")
    print("restart the world, then import the adventure pack from Foundry's compendium sidebar")
    return 0


def cmd_doctor(_args) -> int:
    checks: list[tuple[str, bool, str]] = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        checks.append((name, ok, detail))

    # The path, not just the version: this machine has more than one python3 and
    # they do not carry the same packages, so "3.14.0" alone cannot tell you
    # whether the run you are looking at is the run you tested.
    check(
        "python",
        sys.version_info >= (3, 11),
        f"{sys.executable} ({sys.version.split()[0]})",
    )
    try:
        import pymupdf  # noqa: F401

        check("pymupdf (PDF reading)", True, "importable")
    except ImportError as err:
        check("pymupdf (PDF reading)", False, f"{err}; python3 -m pip install --user pymupdf")

    node = shutil.which("node")
    check("node", bool(node), node or "not on PATH")
    packer = Path(__file__).parent / "render" / "pack-leveldb.mjs"
    check("pack writer", packer.exists(), str(packer))
    classic = Path("/Applications/FoundryVTT.app/Contents/Resources/app/node_modules/classic-level/index.js")
    check("Foundry classic-level", classic.exists(), str(classic))

    markitdown = shutil.which("markitdown") or str(Path.home() / ".local/bin/markitdown")
    check("markitdown (optional)", Path(markitdown).exists(), markitdown)

    described = llm.describe()
    check("extraction key", described["key"] == "found", f"{described['model']} via {described['base_url']}")

    try:
        render.get("foundry")
        render.get("cozyvtt")
        check("backends", True, ", ".join(i["name"] for i in render.listing()))
    except KeyError as err:
        check("backends", False, str(err))

    probe = ir.Adventure(title="doctor probe", system="deltagreen")
    probe.scenes.append(ir.Scene(id=ir.new_id("scene:probe"), name="Probe", summary="probe"))
    problems = probe.validate()
    check("IR round trip", not problems, "; ".join(problems) or "validate() clean")

    width = max(len(name) for name, _, _ in checks)
    failed = 0
    for name, ok, detail in checks:
        mark = "ok  " if ok else "FAIL"
        if not ok:
            failed += 1
        print(f"{mark} {name.ljust(width)}  {detail}")
    print("")
    print(f"{len(checks) - failed}/{len(checks)} checks passed")
    return 1 if failed else 0


def cmd_inbox(args) -> int:
    from . import inbox as inbox_stage

    return inbox_stage.run(
        Path(args.inbox or DEFAULT_INBOX),
        Path(args.done or DEFAULT_DONE),
        build_base=Path(args.build or DEFAULT_BUILD),
        system=args.system,
        backends=tuple(args.backend),
        campaign=args.campaign,
        force=args.force,
        progress=_progress,
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="adventurekit",
        description="Turn a published adventure into a module a virtual table can import.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    def add_common(target, source_required=True):
        if source_required:
            target.add_argument("source", help="the adventure file: PDF, markdown, text or HTML")
        target.add_argument("--name", help="build name; defaults to the source file's name")
        target.add_argument("--build", help=f"build root; default {DEFAULT_BUILD}")
        target.add_argument("--campaign", help="campaign id; cards go to campaigns/<id>/npc-voices.md")
        target.add_argument("--cards", help="explicit path for the voice-card file")
        target.add_argument("--module-id", help="Foundry module id; defaults to <slug>-adventure")
        target.add_argument("--version", default="1.0.0", help="module version")
        target.add_argument("--force", action="store_true", help="redo stages whose artifacts exist")

    convert = sub.add_parser("convert", help="run every stage")
    add_common(convert)
    convert.add_argument("--system", default="generic", help="deltagreen, dnd5e or generic")
    convert.add_argument("--backend", action="append", default=None,
                         help="foundry or cozyvtt; repeatable; default foundry")
    convert.add_argument("--only", choices=runner.STAGES,
                         help="start at this stage, reusing the ones before it")
    convert.set_defaults(func=cmd_convert)

    status = sub.add_parser("status", help="what each stage did for a build")
    status.add_argument("name")
    status.add_argument("--build", help=f"build root; default {DEFAULT_BUILD}")
    status.set_defaults(func=cmd_status)

    install = sub.add_parser("install", help="copy a rendered module into Foundry's Data/modules")
    install.add_argument("module_dir")
    install.add_argument("--data-dir",
                         default="~/Library/Application Support/FoundryVTT/Data",
                         help="Foundry's Data directory")
    install.add_argument("--dry-run", action="store_true")
    install.set_defaults(func=cmd_install)

    inbox = sub.add_parser("inbox", help="convert everything dropped in the inbox")
    inbox.add_argument("--inbox", help=f"default {DEFAULT_INBOX}")
    inbox.add_argument("--done", help=f"default {DEFAULT_DONE}")
    inbox.add_argument("--build", help=f"build root; default {DEFAULT_BUILD}")
    # No default here on purpose: `load_config` reads adventures/inbox.json then
    # inbox.local.json, and a value from the command line beats both. An argparse
    # default of "generic" therefore counted as the operator saying so, and every
    # unattended run extracted as generic no matter what the config files said.
    inbox.add_argument("--system", default=None, help="deltagreen, dnd5e or generic; default from inbox.json")
    inbox.add_argument("--backend", action="append", default=None)
    inbox.add_argument("--campaign")
    inbox.add_argument("--force", action="store_true")
    inbox.set_defaults(func=cmd_inbox)

    sub.add_parser("backends", help="list the virtual tables this can render").set_defaults(func=cmd_backends)
    sub.add_parser("systems", help="list the game systems it knows").set_defaults(func=cmd_systems)
    sub.add_parser("doctor", help="check this install").set_defaults(func=cmd_doctor)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if getattr(args, "backend", None) is None:
        args.backend = ["foundry"]
    try:
        return args.func(args)
    except (KeyError, source_stage.SourceError, llm.LlmError, RuntimeError) as err:
        print(f"error: {err}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

```


# adventurekit/render/base.py

```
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

```


# adventurekit/render/foundry.py

```
"""adventurekit.render.foundry — the Foundry VTT backend.

Produces what a commercially sold Foundry adventure ships as: a module directory
with a `module.json` manifest and a compendium pack of type `Adventure`, which
is the pack type Foundry's own importer consumes. Importing the pack creates the
scenes, journals, actors, items, tables and folders in the world in one click,
the same way the sold Delta Green modules do it.

The document shapes here are copied from two authorities, not from memory:

* `common/documents/adventure.mjs` in the installed Foundry application, which
  names the collections an Adventure carries (`actors, combats, items, journal,
  scenes, tables, macros, cards, playlists, folders`) and the schema version;
* a real sold pack — `delta-green-extremophilia` — read out of a copy of its
  LevelDB directory, which is where the Scene level shape, the grid values, the
  journal page shape and the Delta Green actor `system` shape come from.

What a PDF cannot give this backend is recorded, never invented: map images,
walls, lights, token art and player handouts the publisher ships as pictures.
Each one becomes a `Gap` and a line in the module's `MANIFEST.md`.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .. import ir, systems
from ..enrich import AXES, Enrichment, VoiceCard
from .base import RenderResult

OWNERSHIP_NONE = 0
OWNERSHIP_OBSERVER = 2

#: The Delta Green system's own skill keys, read from the system's actors.
DELTAGREEN_SKILL_KEYS = (
    "accounting alertness anthropology archeology artillery athletics bureaucracy "
    "computer_science criminology demolitions disguise dodge drive firearms first_aid "
    "forensics heavy_machiner heavy_weapons history humint law medicine melee_weapons "
    "navigate occult persuade pharmacy psychotherapy ride search sigint stealth surgery "
    "survival swim unarmed_combat unnatural"
).split()

#: Printed labels the system's own key does not spell out.
DELTAGREEN_SKILL_ALIASES = {
    "heavy machinery": "heavy_machiner",
    "heavy machines": "heavy_machiner",
    "melee weapon": "melee_weapons",
    "unarmed": "unarmed_combat",
    "first aid": "first_aid",
    "computer science": "computer_science",
    "sig int": "sigint",
    "human intelligence": "humint",
    "psychoanalysis": "psychotherapy",
}

#: Printed stat name -> the system path it belongs at. Only these are placed;
#: anything else the block prints is reported as printed-but-unplaced.
DELTAGREEN_STAT_PATHS = {
    "STR": "statistics.str.value",
    "CON": "statistics.con.value",
    "DEX": "statistics.dex.value",
    "INT": "statistics.int.value",
    "POW": "statistics.pow.value",
    "CHA": "statistics.cha.value",
    "HP": "health.max",
    "WP": "wp.max",
    "SAN": "sanity.value",
    "BREAKING POINT": "sanity.currentBreakingPoint",
}

GRID_DELTAGREEN = {"type": 0, "size": 100, "style": "solidLines", "thickness": 1,
                   "color": "#000000", "alpha": 0.2, "distance": 1, "units": "m"}


@dataclass
class PackDocuments:
    key: str
    document: dict[str, Any]
    gaps: list[ir.Gap]
    warnings: list[str]


def _level(name: str, background: str | None, width: int, height: int) -> dict[str, Any]:
    return {
        "_id": ir.new_id(f"level:{name}:{width}x{height}"),
        "name": name,
        "elevation": {"bottom": 0, "top": 20},
        "background": {"color": "#999999", "src": background, "tint": "#ffffff",
                       "alphaThreshold": 0.75},
        "foreground": {"src": None, "tint": "#ffffff", "alphaThreshold": 0.75},
        "fog": {"src": None},
        "textures": {"anchorX": 0.5, "anchorY": 0.5, "offsetX": 0, "offsetY": 0,
                     "fit": "fill", "scaleX": 1, "scaleY": 1, "rotation": 0},
        "visibility": {"levels": []},
        "sort": 0,
        "flags": {},
    }


def _scene_doc(scene: ir.Scene, folder: str | None, sort: int, gaps: list[ir.Gap]) -> dict[str, Any]:
    width = scene.map.width if scene.map and scene.map.width else 4000
    height = scene.map.height if scene.map and scene.map.height else 3000
    background = scene.map.image if scene.map else None
    level = _level(scene.name, background, width, height)
    if not background:
        gaps.append(
            ir.Gap(
                what=f"map image for scene “{scene.name}”",
                where=str(scene.provenance),
                reason=(
                    "the PDF holds the map as a picture; this pipeline does not extract "
                    "images, so the scene is created without a background"
                ),
                severity="manual",
            )
        )
        gaps.append(
            ir.Gap(
                what=f"walls, lights and token placement for “{scene.name}”",
                where=str(scene.provenance),
                reason=(
                    "line-of-sight geometry is drawn by hand on top of the map image and "
                    "cannot be recovered from printed page coordinates"
                ),
                severity="manual",
            )
        )
    return {
        "_id": scene.id,
        "name": scene.name,
        "navigation": True,
        "navOrder": sort,
        "width": width,
        "height": height,
        "padding": 0,
        "levels": [level],
        "initialLevel": level["_id"],
        "grid": dict(GRID_DELTAGREEN),
        "tokenVision": True,
        "folder": folder,
        "sort": sort * 100000,
        "ownership": {"default": OWNERSHIP_NONE},
        "flags": {"adventurekit": {"summary": scene.summary, "kind": scene.kind,
                                   "clues": list(scene.clues)}},
        "tokens": [],
        "walls": [],
        "lights": [],
        "notes": [],
        "sounds": [],
        "drawings": [],
        "tiles": [],
        "regions": [],
    }


def _journal_doc(entry: ir.JournalEntry, folder: str | None, sort: int) -> dict[str, Any]:
    pages = []
    for index, page in enumerate(entry.pages):
        pages.append(
            {
                "_id": ir.new_id(f"page:{entry.id}:{index}:{page.name}"),
                "name": page.name,
                "type": page.type,
                "system": {},
                "title": {"show": True, "level": 1},
                "image": {},
                "text": {"format": 1, "content": _to_html(page.content)},
                "sort": index * 100000,
                "ownership": {"default": OWNERSHIP_OBSERVER if entry.ownership == "all"
                              else OWNERSHIP_NONE},
                "flags": {"adventurekit": {"provenance": page.provenance.to_dict()}},
            }
        )
    return {
        "_id": entry.id,
        "name": entry.name,
        "pages": pages,
        "folder": folder,
        "sort": sort * 100000,
        "ownership": {"default": OWNERSHIP_OBSERVER if entry.ownership == "all"
                      else OWNERSHIP_NONE},
        "flags": {"adventurekit": {"chapter": entry.chapter,
                                   "provenance": entry.provenance.to_dict()}},
    }


def _statblock_system(
    block: ir.StatBlock, profile: systems.SystemProfile, gaps: list[ir.Gap], where: str
) -> dict[str, Any]:
    """Place the printed numbers the system has a home for. Nothing else."""
    system: dict[str, Any] = {}
    unplaced: list[str] = []

    def put(path: str, value: Any) -> None:
        cursor = system
        parts = path.split(".")
        for part in parts[:-1]:
            cursor = cursor.setdefault(part, {})
        cursor[parts[-1]] = value

    if profile.id == "deltagreen":
        for name, raw in (block.fields or {}).items():
            key = re.sub(r"[^A-Z ]", "", str(name).upper()).strip()
            value = _as_number(raw)
            if key in DELTAGREEN_STAT_PATHS and value is not None:
                put(DELTAGREEN_STAT_PATHS[key], value)
                if key in ("HP", "WP"):
                    put(DELTAGREEN_STAT_PATHS[key].replace(".max", ".value"), value)
            elif key in ("SKILLS", "ATTACKS", "ARMOR", "ARMOUR", "BONDS", "MOTIVATIONS", "SPECIAL"):
                continue
            else:
                unplaced.append(f"{name}={raw}")
        for label, value in _skills_from_block(block).items():
            put(f"skills.{label}.proficiency", value)
    else:
        unplaced = [f"{k}={v}" for k, v in (block.fields or {}).items()]

    if unplaced:
        gaps.append(
            ir.Gap(
                what=f"printed stats not placed on {where}",
                where=where,
                reason=(
                    "the printed block gives "
                    + ", ".join(unplaced[:12])
                    + ("…" if len(unplaced) > 12 else "")
                    + "; the stat block text is on the actor and in the journal, so nothing is lost"
                ),
                severity="partial",
            )
        )
    return system


def _as_number(raw: Any) -> int | None:
    if isinstance(raw, bool):
        return None
    if isinstance(raw, int):
        return raw
    text = str(raw).strip()
    match = re.fullmatch(r"(\d+)\s*%?", text)
    if match:
        return int(match.group(1))
    return None


def _skills_from_block(block: ir.StatBlock) -> dict[str, int]:
    """Pull `Name 45%` pairs out of the verbatim block.

    Only the system's own skill keys are filled, and only when the printed value
    is a plain number, so a printed "Dodge 40%" lands and a printed "Firearms
    (pistol) 55%" is left in the text rather than guessed at.
    """
    found: dict[str, int] = {}
    text = block.text or ""
    for match in re.finditer(r"([A-Za-z][A-Za-z /'&-]{2,30}?)\s+(\d{1,3})\s*%", text):
        label = match.group(1).strip().lower()
        key = _skill_key(label)
        if key:
            found[key] = int(match.group(2))
    return found


def _skill_key(label: str) -> str | None:
    cleaned = re.sub(r"\s+", " ", label.strip().lower())
    if cleaned in DELTAGREEN_SKILL_ALIASES:
        return DELTAGREEN_SKILL_ALIASES[cleaned]
    underscored = cleaned.replace(" ", "_").replace("-", "_")
    if underscored in DELTAGREEN_SKILL_KEYS:
        return underscored
    for key in DELTAGREEN_SKILL_KEYS:
        if key.replace("_", " ") == cleaned:
            return key
    return None


def _actor_doc(
    npc: ir.NPC,
    profile: systems.SystemProfile,
    folder: str | None,
    sort: int,
    gaps: list[ir.Gap],
) -> dict[str, Any]:
    actor_type = profile.actor_type or "npc"
    system: dict[str, Any] = {}
    if npc.statblock:
        system = _statblock_system(npc.statblock, profile, gaps, f"the actor “{npc.name}”")
    biography = "\n\n".join(
        part for part in (
            npc.description,
            f"Motivation: {npc.motivation}" if npc.motivation else None,
            f"Printed at {npc.provenance}." if npc.provenance else None,
        ) if part
    )
    if npc.statblock:
        biography += "\n\nPrinted stat block (verbatim):\n\n```\n" + npc.statblock.text.strip() + "\n```"
    if profile.id == "deltagreen":
        system.setdefault("shortDescription", npc.role or "")
        system.setdefault("notes", biography)
    doc: dict[str, Any] = {
        "_id": npc.id,
        "name": npc.name,
        "type": actor_type,
        "img": None,
        "system": system,
        "items": [],
        "effects": [],
        "folder": folder,
        "sort": sort * 100000,
        "ownership": {"default": OWNERSHIP_NONE},
        "prototypeToken": {"name": npc.name, "displayName": 20, "actorLink": False,
                           "disposition": -1, "width": 1, "height": 1},
        "flags": {"adventurekit": {"role": npc.role, "provenance": npc.provenance.to_dict()}},
    }
    if not npc.statblock:
        gaps.append(
            ir.Gap(
                what=f"stat block for “{npc.name}”",
                where=str(npc.provenance),
                reason="the printed text names them without printing a block",
                severity="partial",
            )
        )
    return doc


def _item_doc(item: ir.Item, profile: systems.SystemProfile, folder: str | None, sort: int) -> dict[str, Any]:
    item_type = item.type if item.type in profile.item_types else (
        profile.item_types[0] if profile.item_types else "gear"
    )
    system: dict[str, Any] = {}
    if item.description:
        system["description"] = item.description
    return {
        "_id": item.id,
        "name": item.name,
        "type": item_type,
        "img": None,
        "system": system,
        "effects": [],
        "folder": folder,
        "sort": sort * 100000,
        "ownership": {"default": OWNERSHIP_OBSERVER},
        "flags": {"adventurekit": {"provenance": item.provenance.to_dict()}},
    }


def _table_doc(table: ir.RollTable, folder: str | None, sort: int) -> dict[str, Any]:
    results = []
    for index, entry in enumerate(table.entries):
        low = entry.min if entry.min is not None else index + 1
        high = entry.max if entry.max is not None else low
        results.append(
            {
                "_id": ir.new_id(f"result:{table.id}:{index}"),
                "type": "text",
                "name": entry.text[:60],
                "description": entry.text,
                "range": [low, high],
                "weight": entry.weight or 1,
                "drawn": False,
            }
        )
    highest = 1
    for result in results:
        highest = max(highest, result["range"][1])
    return {
        "_id": table.id,
        "name": table.name,
        "description": table.description or "",
        "formula": table.formula or f"1d{highest}",
        "results": results,
        "replacement": True,
        "displayRoll": True,
        "folder": folder,
        "sort": sort * 100000,
        "ownership": {"default": OWNERSHIP_NONE},
        "flags": {"adventurekit": {"provenance": table.provenance.to_dict()}},
    }


def _folder(
    folder_id: str,
    name: str,
    kind: str,
    sort: int,
    color: str | None = None,
    parent: str | None = None,
) -> dict[str, Any]:
    doc = {
        "_id": folder_id,
        "name": name,
        "type": kind,
        "sorting": "a",
        "folder": parent,
        "description": "",
        "sort": sort * 100000,
        "flags": {},
    }
    if color:
        doc["color"] = color
    return doc


def _to_html(text: str) -> str:
    """Printed prose to journal HTML, paragraph by paragraph.

    Deliberately minimal: bold, italics and headings are preserved and the rest
    is escaped, because the adventure's words are the payload and a renderer
    that rewrites them is a renderer that changes the module.
    """
    import html as html_mod

    blocks = re.split(r"\n\s*\n", text.strip())
    out = []
    for block in blocks:
        block = block.strip()
        if not block:
            continue
        heading = re.match(r"^(#{1,6})\s+(.*)$", block)
        if heading:
            level = min(6, len(heading.group(1)) + 1)
            out.append(f"<h{level}>{_inline(heading.group(2))}</h{level}>")
            continue
        if block.startswith(("- ", "* ")):
            items = "".join(f"<li><p>{_inline(line[2:].strip())}</p></li>"
                            for line in block.splitlines() if line.strip())
            out.append(f"<ul>{items}</ul>")
            continue
        out.append(f"<p>{_inline(block)}</p>")
    return "".join(out) if out else f"<p>{html_mod.escape(text.strip())}</p>"


def _inline(text: str) -> str:
    import html as html_mod

    escaped = html_mod.escape(text)
    escaped = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", escaped)
    escaped = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<em>\1</em>", escaped)
    return escaped


VOICE_JOURNAL_NAME = "Voice Cards - Big Five (GM)"
VOICE_FLAG_SCOPE = "gm-voice-cards"


def voice_journal(cards: list[VoiceCard], folder: str | None) -> dict[str, Any]:
    """The GM-only journal the cards are mirrored into.

    Same name, same flag scope and same payload shape as `scripts/voice-cards.py
    push` writes, so the tool that already prints and tallies the cards reads
    what this produced without a second code path.
    """
    pages = []
    for index, card in enumerate(cards):
        payload = {
            "axes": card.scores,
            "lean": card.lean,
            "facets": card.facets,
            "actor": card.actor,
            "room": card.room,
            "tell": card.tell,
            "evidence": card.evidence,
            "delivery": card.delivery,
        }
        body = [f"<p><strong>{card.axis_line}</strong> · lean {card.lean} · facets {card.facets}</p>"]
        if card.actor:
            body.append(f"<p>actor: {card.actor}</p>")
        body.append("<ul>" + "".join(
            f"<li>{axis} {card.scores.get(axis, '?')} – {card.room[axis]}</li>"
            for axis in AXES if axis in card.room
        ) + "</ul>")
        if card.tell:
            body.append(f"<p>tell: {card.tell}</p>")
        if card.evidence:
            body.append(f"<p>evidence: {card.evidence}</p>")
        if card.note:
            body.append(f"<p>{card.note}</p>")
        if card.delivery:
            body.append("<ul>" + "".join(
                f"<li><strong>{key}:</strong> {text}</li>" for key, text in card.delivery.items()
            ) + "</ul>")
        pages.append(
            {
                "_id": ir.new_id(f"voicecard:{card.name}"),
                "name": card.name,
                "type": "text",
                "system": {},
                "title": {"show": True, "level": 1},
                "image": {},
                "text": {"format": 1, "content": "".join(body)},
                "sort": index * 100000,
                "ownership": {"default": OWNERSHIP_NONE},
                "flags": {VOICE_FLAG_SCOPE: payload},
            }
        )
    return {
        "_id": ir.new_id("journal:voice-cards"),
        "name": VOICE_JOURNAL_NAME,
        "pages": pages,
        "folder": folder,
        "sort": 900000,
        "ownership": {"default": OWNERSHIP_NONE},
        "flags": {"adventurekit": {"generated": True}},
    }


def build_documents(
    adventure: ir.Adventure,
    enrichment: Enrichment | None,
    *,
    module_id: str,
    version: str = "1.0.0",
    description: str | None = None,
) -> PackDocuments:
    """Assemble the Adventure document Foundry's importer consumes."""
    profile = systems.resolve(adventure.system)
    gaps: list[ir.Gap] = []
    warnings: list[str] = []

    folders: list[dict[str, Any]] = []
    root_folders = {
        "scene": ir.new_id(f"folder:scene:{module_id}"),
        "journal": ir.new_id(f"folder:journal:{module_id}"),
        "actor": ir.new_id(f"folder:actor:{module_id}"),
        "item": ir.new_id(f"folder:item:{module_id}"),
        "table": ir.new_id(f"folder:table:{module_id}"),
    }
    labels = {"scene": "Scenes", "journal": "Journals", "actor": "Cast",
              "item": "Items", "table": "Tables"}
    for index, (kind, folder_id) in enumerate(root_folders.items()):
        folders.append(_folder(folder_id, labels[kind], _folder_type(kind), index))

    chapter_folder: dict[str, str] = {}
    for index, chapter in enumerate(adventure.chapters):
        folder_id = ir.new_id(f"folder:scene:{chapter.id}")
        chapter_folder[chapter.id] = folder_id
        folders.append(
            _folder(folder_id, chapter.name, "Scene", index + 1, parent=root_folders["scene"])
        )

    scenes = []
    for index, scene in enumerate(adventure.scenes):
        folder = chapter_folder.get(scene.chapter or "", None) or root_folders["scene"]
        scenes.append(_scene_doc(scene, folder, index, gaps))
        if scene.kind == "encounter":
            warnings.append(f"scene “{scene.name}” is an encounter; place its combatants by hand")

    journals = []
    for index, entry in enumerate(adventure.journals):
        journals.append(_journal_doc(entry, root_folders["journal"], index))
    if enrichment and enrichment.cards:
        journals.append(voice_journal(enrichment.cards, root_folders["journal"]))

    actors = []
    for index, npc in enumerate(adventure.npcs):
        actors.append(_actor_doc(npc, profile, root_folders["actor"], index, gaps))

    items = []
    for index, item in enumerate(adventure.items):
        items.append(_item_doc(item, profile, root_folders["item"], index))

    tables = []
    for index, table in enumerate(adventure.tables):
        tables.append(_table_doc(table, root_folders["table"], index))

    placed = {npc.id for npc in adventure.npcs if npc.scenes}
    for npc in adventure.npcs:
        if npc.id not in placed:
            warnings.append(f"“{npc.name}” is in the cast but the text never places them in a scene")

    for handout in adventure.handouts:
        if handout.kind == "image" and not handout.image:
            gaps.append(
                ir.Gap(
                    what=f"player handout “{handout.name}”",
                    where=str(handout.provenance),
                    reason="the publisher ships this handout as an image, which is not extracted",
                    severity="manual",
                )
            )
        elif handout.body:
            journals.append(
                _journal_doc(
                    ir.JournalEntry(
                        id=handout.id,
                        name=f"Handout: {handout.name}",
                        pages=(ir.JournalPage(name=handout.name, content=handout.body,
                                              provenance=handout.provenance),),
                        ownership="all",
                        provenance=handout.provenance,
                    ),
                    root_folders["journal"],
                    len(journals),
                )
            )

    document = {
        "_id": ir.new_id(f"adventure:{module_id}"),
        "name": adventure.title,
        "img": None,
        "caption": adventure.summary or description or "",
        "description": _to_html(adventure.description or adventure.summary or ""),
        "actors": actors,
        "combats": [],
        "items": items,
        "journal": journals,
        "scenes": scenes,
        "tables": tables,
        "macros": [],
        "cards": [],
        "playlists": [],
        "folders": folders,
        "folder": None,
        "sort": 0,
        "flags": {
            "adventurekit": {
                "system": adventure.system,
                "source": adventure.source.to_dict() if adventure.source else None,
                "generated": True,
                "counts": adventure.counts(),
            }
        },
        "_stats": {
            "systemId": profile.foundry_system or adventure.system,
            "systemVersion": "",
            "coreVersion": "14.365",
            "createdTime": None,
            "modifiedTime": None,
            "lastModifiedBy": None,
        },
    }
    return PackDocuments(
        key=f"!adventures!{document['_id']}",
        document=document,
        gaps=gaps,
        warnings=warnings,
    )


def _folder_type(kind: str) -> str:
    return {
        "scene": "Scene",
        "journal": "JournalEntry",
        "actor": "Actor",
        "item": "Item",
        "table": "RollTable",
    }[kind]


class FoundryBackend:
    """Renders an adventure as an installable Foundry module."""

    name = "foundry"

    def describe(self) -> str:
        return "installable module with an Adventure compendium pack, imported from Foundry's own dialog"

    def render(
        self,
        adventure: ir.Adventure,
        enrichment: Enrichment | None,
        out_dir: Path,
        *,
        options: dict[str, Any] | None = None,
    ) -> RenderResult:
        options = options or {}
        profile = systems.resolve(adventure.system)
        module_id = options.get("module_id") or f"{adventure.slug_or_title}-adventure"
        version = options.get("version", "1.0.0")
        out_dir = Path(out_dir)
        pack_dir = out_dir / "packs" / module_id
        assets_dir = out_dir / "assets"
        pack_dir.parent.mkdir(parents=True, exist_ok=True)
        assets_dir.mkdir(parents=True, exist_ok=True)
        (assets_dir / ".gitkeep").write_text("", encoding="utf-8")

        built = build_documents(adventure, enrichment, module_id=module_id, version=version)

        documents_path = out_dir / "pack-documents.json"
        documents_path.write_text(
            json.dumps({built.key: built.document}, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

        manifest = self._manifest(adventure, profile, module_id, version, built)
        (out_dir / "module.json").write_text(
            json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )

        packer = Path(__file__).with_name("pack-leveldb.mjs")
        warnings = list(built.warnings)
        gaps = list(adventure.gaps) + built.gaps
        verified = "not written"
        complete = True
        reason = ""
        proc = None
        try:
            proc = subprocess.run(
                ["node", str(packer), str(pack_dir), str(documents_path), "--force"],
                capture_output=True,
                text=True,
                timeout=300,
            )
        except OSError as err:
            reason = f"node could not be run ({err.strerror or err})"

        if proc is not None and proc.returncode == 0:
            verified = proc.stdout.strip()
        else:
            if proc is not None:
                reason = (
                    proc.stderr.strip() or proc.stdout.strip() or f"node exited {proc.returncode}"
                )
            # A missing Foundry library is not a broken adventure, and it is not
            # nothing either. The documents are rendered and kept in
            # pack-documents.jso

[... truncated at 26000 chars, 33555 total ...]

```


# playkit/__init__.py

```
"""playkit: a system-agnostic runtime for running published adventures.

Two premises:

1. The written scenario is canonical. Its nodes, clues, clocks and cast are
   facts, and play follows them wherever play can.
2. Players leave the text. When they do, the GM invents. Invented material
   enters the record as a first-class object that must name what it attaches
   to, so improvisation stays tethered to the published adventure instead of
   drifting away from it.

Nothing here knows what a d20 is. See docs/playkit-architecture.md.
"""

from .model import Scenario, Node, Clue, Tick, Actor, Improv, Conclusion, load
from .lint import lint, Issue
from .state import State
from .contract import report, flexibility_used, drift, INVARIANTS, Report
from .backend import Intent, Backend, Recorder, Table
from . import runtime, bridge

__all__ = ["Scenario", "Node", "Clue", "Tick", "Actor", "Improv", "Conclusion",
           "load", "lint", "Issue", "State", "report", "flexibility_used", "drift",
           "INVARIANTS", "Report", "Intent", "Backend", "Recorder", "Table",
           "runtime", "bridge"]

```


# playkit/backend.py

```
"""The seam between this engine and any virtual tabletop.

The engine never imports a VTT. It emits intents, and a backend carries them
out. Foundry, Roll20, a paper notebook and a Discord channel are all backends;
so is a recorder used in tests.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Protocol, Any


@dataclass(frozen=True)
class Intent:
    """A request to the table, in table-neutral terms."""
    kind: str                      # activate_scene | place_token | move_token |
                                   # push_handout | roll | write_stat | log
    payload: dict[str, Any] = field(default_factory=dict)


class Backend(Protocol):
    def apply(self, intent: Intent) -> Any: ...


class Recorder:
    """A backend that only remembers. Used by tests and by offline prep."""

    def __init__(self) -> None:
        self.intents: list[Intent] = []

    def apply(self, intent: Intent) -> None:
        self.intents.append(intent)

    def __len__(self) -> int:
        return len(self.intents)


class Table:
    """Thin facade: the only object the runtime touches."""

    def __init__(self, backend: Backend) -> None:
        self.backend = backend

    # --- scene and tokens ------------------------------------------------
    def activate_scene(self, scene: str) -> None:
        self.backend.apply(Intent("activate_scene", {"scene": scene}))

    def place_token(self, actor: str, at: str | None = None) -> None:
        self.backend.apply(Intent("place_token", {"actor": actor, "at": at}))

    def move_token(self, actor: str, at: Any) -> None:
        self.backend.apply(Intent("move_token", {"actor": actor, "at": at}))

    # --- information ------------------------------------------------------
    def push_handout(self, handout: str) -> None:
        self.backend.apply(Intent("push_handout", {"handout": handout}))

    # --- mechanics --------------------------------------------------------
    def roll(self, formula: str, reason: str = "") -> None:
        self.backend.apply(Intent("roll", {"formula": formula, "reason": reason}))

    def write_stat(self, actor: str, path: str, value: Any) -> None:
        self.backend.apply(Intent("write_stat", {"actor": actor, "path": path, "value": value}))

```


# playkit/tests/test_playkit.py

```
"""Tests. Stdlib unittest so it runs anywhere, no plugins."""
import os, sys, tempfile, unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from playkit.model import Scenario, Node, Clue, Conclusion, Tick, Actor, Improv
from playkit.lint import lint, ERROR
from playkit.state import State
from playkit import runtime


def fixture(**over: object) -> Scenario:
    base: dict[str, object] = dict(
        id="t", title="T",
        nodes=(Node(id="a", title="A", entry=True, yields=("f",)),
               Node(id="b", title="B", yields=("g",))),
        clues=(Clue(id="c1", text="", leads_to="b", found_at="a"),
               Clue(id="c2", text="", leads_to="b", found_at="a"),
               Clue(id="c3", text="", leads_to="b", found_at="a")),
        conclusions=(Conclusion(id="k", statement="s",
                                clues=("c1", "c2", "c3")),),
        ticks=(Tick(id="t1", day=2, actor="x", event="e"),),
        actors=(Actor(id="x", name="X"),),
        improv=(),
    )
    base.update(over)
    return Scenario(**base)  # type: ignore[arg-type]


class TestLint(unittest.TestCase):
    def test_clean_fixture_has_no_errors(self):
        errs = [i for i in lint(fixture()) if i.severity == ERROR]
        self.assertEqual([str(e) for e in errs], [])
    def test_dangling_clue(self):
        scn = fixture(clues=(Clue(id="c1", text="", leads_to="nowhere", found_at="a"),))
        self.assertIn("DANGLING_CLUE", {i.code for i in lint(scn)})
    def test_three_clue_rule(self):
        scn = fixture(conclusions=(Conclusion(id="k", statement="s", clues=("c1",)),))
        self.assertIn("THREE_CLUE", {i.code for i in lint(scn)})
    def test_orphan_node(self):
        scn = fixture(nodes=(Node(id="a", title="A", entry=True),
                             Node(id="z", title="Z")))
        self.assertIn("ORPHAN_NODE", {i.code for i in lint(scn)})
    def test_unreachable_node(self):
        # c and d point at each other, so neither is an orphan but neither is
        # reachable from the entry point either.
        scn = fixture(nodes=(Node(id="a", title="A", entry=True),
                             Node(id="b", title="B", yields=("g",)),
                             Node(id="c", title="C", yields=("h",)),
                             Node(id="d", title="D", yields=("i",))),
                      clues=(Clue(id="c1", text="", leads_to="b", found_at="a"),
                             Clue(id="c2", text="", leads_to="d", found_at="c"),
                             Clue(id="c3", text="", leads_to="c", found_at="d")))
        codes = {i.code for i in lint(scn)}
        self.assertIn("UNREACHABLE", codes)
        self.assertNotIn("ORPHAN_NODE", codes)
    def test_unanchored_improv(self):
        scn = fixture(improv=(Improv(id="i1", anchor="nope", why="w", text="t"),))
        self.assertIn("IMPROV_UNANCHORED", {i.code for i in lint(scn)})
    def test_unanchored_improvised_clue(self):
        scn = fixture(clues=(Clue(id="c1", text="", leads_to="b", source="improvised"),))
        self.assertIn("UNANCHORED", {i.code for i in lint(scn)})


class TestRuntime(unittest.TestCase):
    def test_available_respects_requires(self):
        scn = fixture(nodes=(Node(id="a", title="A", entry=True, yields=("f",)),
                             Node(id="b", title="B", requires=("f",))))
        st = State()
        self.assertEqual([n.id for n in runtime.available(scn, st)], ["a"])
        st.learn("f")
        self.assertEqual([n.id for n in runtime.available(scn, st)], ["a", "b"])
    def test_thin_conclusions_names_anchors(self):
        scn = fixture()
        st = State(); st.visit("a")
        thin = runtime.thin_conclusions(scn, st)
        self.assertEqual(thin[0]["conclusion"], "k")
        self.assertIn("a", thin[0]["anchors"])
    def test_due_ticks(self):
        scn = fixture()
        st = State(day=1)
        self.assertEqual(runtime.due_ticks(scn, st), [])
        st.day = 2
        self.assertEqual([t.id for t in runtime.due_ticks(scn, st)], ["t1"])
    def test_state_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "s.json")
            st = State(day=3, facts={"a"}, visited={"b"}); st.save(p)
            again = State.load(p)
            self.assertEqual((again.day, again.facts, again.visited), (3, {"a"}, {"b"}))


if __name__ == "__main__":
    unittest.main(verbosity=1)

```


# adventurekit/tests/test_ir.py

```
"""The IR is a contract, so it gets tested like one.

What is checked here is the part other people depend on: that absence stays
absent through a round trip, that ids are stable, that `validate` catches the
link errors that would otherwise surface as a broken module, and that merging
two chunk extractions collapses the same person into one record.
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from adventurekit import ir  # noqa: E402


def sample() -> ir.Adventure:
    adventure = ir.Adventure(title="Probe Adventure", system="deltagreen", slug="probe-adventure")
    chapter = ir.Chapter(id=ir.new_id("chapter:one"), name="Chapter One", sort=0)
    scene = ir.Scene(
        id=ir.new_id("scene:probe"),
        name="The Probe Room",
        summary="A room.",
        chapter=chapter.id,
        clues=("A note points at the Keeper's Cottage.",),
        provenance=ir.Provenance(pages=(12,), heading="The Probe Room", quote="a room"),
    )
    npc = ir.NPC(
        id=ir.new_id("npc:keeper"),
        name="The Keeper",
        role="lighthouse keeper",
        statblock=ir.StatBlock(
            system="deltagreen",
            text="STR 10 CON 11\nHP 10",
            fields={"STR": 10, "CON": 11, "HP": 10},
            provenance=ir.Provenance(pages=(13,)),
        ),
        scenes=(scene.id,),
        provenance=ir.Provenance(pages=(13,), heading="The Keeper"),
    )
    adventure.chapters.append(chapter)
    adventure.scenes.append(scene)
    adventure.npcs.append(npc)
    adventure.journals.append(
        ir.JournalEntry(
            id=ir.new_id("journal:probe"),
            name="Probe",
            pages=(ir.JournalPage(name="Text", content="Printed words."),),
            chapter=chapter.id,
        )
    )
    adventure.tables.append(
        ir.RollTable(
            id=ir.new_id("table:probe"),
            name="Probe Table",
            formula="1d6",
            entries=(ir.TableEntry(text="One.", min=1, max=1),),
        )
    )
    return adventure


class TestRoundTrip(unittest.TestCase):
    def test_round_trip_keeps_everything(self):
        adventure = sample()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ir.json"
            ir.save(adventure, path)
            again = ir.load(path)
        self.assertEqual(again.title, adventure.title)
        self.assertEqual(again.counts(), adventure.counts())
        self.assertEqual(again.npcs[0].statblock.fields, adventure.npcs[0].statblock.fields)
        self.assertEqual(again.scenes[0].provenance.pages, (12,))

    def test_absent_stays_absent(self):
        """A field the source did not print is missing, not empty."""
        scene = ir.Scene(id="a" * 16, name="No Map Here", summary="")
        data = scene.to_dict()
        self.assertNotIn("map", data)
        self.assertNotIn("read_aloud", data)
        self.assertNotIn("chapter", data)
        self.assertNotIn("npcs", data)
        npc = ir.NPC(id="b" * 16, name="No Block")
        self.assertNotIn("statblock", npc.to_dict())
        self.assertNotIn("role", npc.to_dict())

    def test_ids_are_stable_and_foundry_shaped(self):
        first = ir.new_id("npc:The Keeper")
        second = ir.new_id("npc:The Keeper")
        self.assertEqual(first, second)
        self.assertEqual(len(first), 16)
        self.assertTrue(all(c.isalnum() for c in first))

    def test_validate_clean_on_a_complete_adventure(self):
        self.assertEqual(sample().validate(), [])

    def test_validate_catches_a_dangling_link(self):
        adventure = sample()
        adventure.scenes[0] = ir.Scene(
            id=adventure.scenes[0].id,
            name=adventure.scenes[0].name,
            summary="",
            npcs=("f" * 16,),
        )
        problems = adventure.validate()
        self.assertTrue(any("which does not exist" in p for p in problems), problems)

    def test_validate_catches_a_duplicate_id(self):
        adventure = sample()
        adventure.items.append(ir.Item(id=adventure.npcs[0].id, name="Clash", type="gear"))
        problems = adventure.validate()
        self.assertTrue(any("more than once" in p for p in problems), problems)


class TestMerge(unittest.TestCase):
    def test_same_person_in_two_chunks_becomes_one_record(self):
        first = ir.Adventure(title="Probe", system="deltagreen")
        second = ir.Adventure(title="Probe", system="deltagreen")
        for target, role in ((first, "keeper"), (second, "keeper, again")):
            target.npcs.append(
                ir.NPC(id=ir.new_id("npc:The Keeper"), name="The Keeper", role=role)
            )
        merged = ir.merge(first, second)
        self.assertEqual(len(merged.npcs), 1)
        self.assertEqual(merged.npcs[0].role, "keeper, again", "reading order should win")

    def test_gaps_are_kept_from_both(self):
        first = ir.Adventure(title="Probe")
        first.add_gap("map for the mole", "p.4", "not printed")
        second = ir.Adventure(title="Probe")
        second.add_gap("art for the ferry", "p.2", "shipped as a picture")
        merged = ir.merge(first, second)
        self.assertEqual(len(merged.gaps), 2)


class TestSerialisation(unittest.TestCase):
    def test_json_is_serialisable_and_stable(self):
        adventure = sample()
        first = json.dumps(adventure.to_dict(), sort_keys=True)
        second = json.dumps(ir.Adventure.from_dict(adventure.to_dict()).to_dict(), sort_keys=True)
        self.assertEqual(first, second)


if __name__ == "__main__":
    unittest.main()

```


# adventurekit/tests/test_pipeline.py

```
"""The pipeline, end to end, against a fixture this repo wrote itself.

The fixture is `adventurekit/fixtures/lantern-keepers.md`, our own prose: three
chapters, three named people, a printed stat block each, a table, and a scene
with no map so the gap path is exercised.

The model is stubbed. Everything else is real: the real source reader, the real
IR, the real Foundry renderer, the real LevelDB pack writer, and the real
`scripts/voice-cards.py` parser reading back the card file this pipeline wrote.
A stub for the one step that needs a network, and real code for every step that
does not, is the point of the test.
"""
from __future__ import annotations

import copy
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(REPO))

from adventurekit import enrich as enrich_stage  # noqa: E402
from adventurekit import extract as extract_stage  # noqa: E402
from adventurekit import ir, llm, render, runner, systems  # noqa: E402
from adventurekit import source as source_stage  # noqa: E402
from adventurekit import cli  # noqa: E402
from adventurekit.inbox import _lock as inbox_lock, load_config  # noqa: E402

FIXTURE = REPO / "adventurekit" / "fixtures" / "lantern-keepers.md"
CLASSIC_LEVEL = Path(
    "/Applications/FoundryVTT.app/Contents/Resources/app/node_modules/classic-level/index.js"
)

EXTRACTION = {
    "title": "The Lantern-Keepers of Ash Harbour",
    "summary": "Three nights in a drowned harbour town whose lighthouse still shows a light.",
    "chapters": [
        {"name": "Chapter One: The Ferry", "kind": "chapter", "sort": 0,
         "provenance": {"heading": "Chapter One: The Ferry"}},
        {"name": "Chapter Two: The Lighthouse", "kind": "chapter", "sort": 1,
         "provenance": {"heading": "Chapter Two: The Lighthouse"}},
        {"name": "Chapter Three: The Third Night", "kind": "chapter", "sort": 2,
         "provenance": {"heading": "Chapter Three: The Third Night"}},
    ],
    "scenes": [
        {"name": "The Ferry Terminal", "chapter": "Chapter One: The Ferry", "kind": "location",
         "summary": "A shed with a stove and a ticket window.",
         "read_aloud": "The terminal is a shed with a stove in it.",
         "npcs": ["Marguerite Aldous"], "clues": ["A handbill says the lighthouse is closed."],
         "provenance": {"heading": "The Ferry Terminal"}},
        {"name": "The Lamp Room", "chapter": "Chapter Two: The Lighthouse", "kind": "location",
         "summary": "Empty, swept, with a chalk circle where the pedestal stood.",
         "npcs": [], "clues": ["The older circle is a tide table naming eleven dates."],
         "map": {"name": "The Lamp Room", "note": "printed as a picture",
                 "width": None, "height": None, "grid": None},
         "provenance": {"heading": "The Lamp Room"}},
        {"name": "The Mole", "chapter": "Chapter Three: The Third Night", "kind": "set-piece",
         "summary": "Where the light is seen, and where the appointment is kept.",
         "npcs": ["Callum Rennie"], "clues": ["The light shows at 1:40 and lasts eleven minutes."],
         "provenance": {"heading": "The Mole"}},
    ],
    "npcs": [
        {"name": "Marguerite Aldous", "role": "harbourmaster's widow and ticket clerk",
         "description": "Sixty-four, small, wears her late husband's oilskin.",
         "motivation": "Answers questions about the ferry and nothing else.",
         "statblock": {"system": "deltagreen",
                       "text": "STR 10 CON 11 DEX 9 INT 13 POW 15 CHA 12\nHP 10 WP 15 SAN 75\n"
                               "Skills: Alertness 45%, Bureaucracy 60%, History 55%",
                       "fields": {"STR": 10, "CON": 11, "DEX": 9, "INT": 13, "POW": 15, "CHA": 12,
                                  "HP": 10, "WP": 15, "SAN": 75},
                       "provenance": {"heading": "The Ferry Terminal"}},
         "scenes": ["The Ferry Terminal"],
         "provenance": {"heading": "The Ferry Terminal",
                        "quote": "Marguerite Aldous is the harbourmaster's widow."}},
        {"name": "Callum Rennie", "role": "the keeper who came back",
         "description": "Seventy-one, does not believe he is doing anything wrong.",
         "motivation": "He believes he is keeping an appointment.",
         "statblock": {"system": "deltagreen",
                       "text": "STR 8 CON 9 DEX 8 INT 14 POW 17 CHA 10\nHP 9 WP 17 SAN 40",
                       "fields": {"STR": 8, "CON": 9, "DEX": 8, "INT": 14, "POW": 17, "CHA": 10,
                                  "HP": 9, "WP": 17, "SAN": 40},
                       "provenance": {"heading": "The Keeper's Cottage"}},
         "scenes": ["The Mole"],
         "provenance": {"heading": "The Keeper's Cottage",
                        "quote": "He believes he is keeping an appointment."}},
    ],
    "journals": [
        {"name": "The Ferry Terminal", "chapter": "Chapter One: The Ferry", "ownership": "gm",
         "pages": [{"name": "Text", "type": "text", "sort": 0,
                    "content": "The terminal is a shed with a stove in it.",
                    "provenance": {"heading": "The Ferry Terminal"}}],
         "provenance": {"heading": "The Ferry Terminal"}},
    ],
    "items": [
        {"name": "The Notebook", "type": "gear",
         "description": "A tide table with annotations in three different inks.",
         "provenance": {"heading": "The Keeper's Cottage"}},
    ],
    "tables": [
        {"name": "The Harbour Table", "formula": "1d6",
         "entries": [{"min": 1, "max": 1, "text": "The water is a foot below the mark and dropping."},
                     {"min": 2, "max": 3, "text": "The water is at the mark."},
                     {"min": 4, "max": 5, "text": "The water is a foot above the mark."},
                     {"min": 6, "max": 6, "text": "The water is over the seawall."}],
         "provenance": {"heading": "Appendix: The Tide Table"}},
    ],
    "handouts": [
        {"name": "The Harbour Board Handbill", "kind": "text", "ownership": "all",
         "body": "THE LIGHTHOUSE IS NOT OPEN TO VISITORS. BY ORDER OF THE HARBOUR BOARD.",
         "provenance": {"heading": "The Ferry Terminal"}},
        {"name": "The Mole at Night", "kind": "image", "ownership": "all",
         "provenance": {"heading": "The Mole"}},
    ],
    "gaps": [
        {"what": "map image for the north mole", "where": "Chapter Three",
         "reason": "printed as a picture", "severity": "manual"},
    ],
}

CARDS = {
    "cards": [
        {
            "name": "Marguerite Aldous",
            "scores": {"O": 2, "C": 5, "E": 2, "A": 3, "N": 3},
            "lean": "C",
            "facets": "C5 high, O2 low",
            "tell": "she answers the question she was asked, and only that",
            "evidence": "\"She answers questions about the ferry and nothing else, and she answers "
                        "those completely.\" - The Ferry Terminal",
            "room": {
                "O": "she has sold the same crossing for thirty-one years and it is enough",
                "C": "the window is open from six in the morning until the last boat",
                "E": "the stove is lit for company, not for her",
                "A": "she is civil to a stranger and does not extend it",
                "N": "nothing has surprised her since 1994",
            },
            "delivery": {
                "Register": "harbour-board officialdom, thirty-one years of it",
                "Shape": "short complete sentences; no subordinate clauses",
                "Tells": "\"the last boat,\" \"nothing else,\" \"by order of the board\"",
                "Never": "speculates. She says she does not know.",
            },
            "note": "The module prints her role and her hours, not her manner, so O and N rest on "
                    "the shape of the work rather than on a line about her.",
        },
        {
            "name": "Callum Rennie",
            "scores": {"O": 5, "C": 4, "E": 1, "A": 4, "N": 2},
            "lean": "O",
            "facets": "O5 high, E1 low",
            "tell": "he checks the time against something that is not a clock",
            "evidence": "\"He believes he is keeping an appointment.\" - The Keeper's Cottage",
            "room": {
                "O": "he reads a tide table the way other people read a letter",
                "C": "the bed is made and the tea is a tin, not a box",
                "E": "seventy-one years and he has not once needed the village",
                "A": "he asks politely and then waits, and the waiting is the courtesy",
                "N": "he is not frightened of the water and never has been",
            },
            "delivery": {
                "Register": "an appointment-keeper, not a believer",
                "Shape": "even, unhurried, with a pause where an answer should be",
                "Habit": "answers a question with a question about the tide",
                "Never": "raises his voice. The water does not require it.",
                "Under stress": "he starts checking the time more often",
            },
            "note": "Scored off the notebook and the made bed; the module prints almost nothing "
                    "about how he speaks.",
        },
    ]
}


def stub_completer(system: str, user: str):
    """One stub, two jobs: extraction and card scoring."""
    def complete(_system_prompt: str, _user: str, **_kwargs) -> dict:
        if "voice cards" in _system_prompt.lower() or "THE FIVE AXES" in _system_prompt:
            wanted = [
                name for name in ("Marguerite Aldous", "Callum Rennie")
                if name.lower() in _user.lower()
            ]
            return {"cards": [c for c in CARDS["cards"] if c["name"] in wanted]}
        return EXTRACTION

    return complete


def load_voice_cards_tool():
    """Import the repo's existing card tool so its parser reads our output."""
    path = REPO / "scripts" / "voice-cards.py"
    spec = importlib.util.spec_from_file_location("voice_cards_tool", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    # Registered before exec: the script uses @dataclass, which looks its own
    # module up in sys.modules while the class is being built.
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class TestPipeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="adventurekit-test-")
        cls.build = Path(cls.tmp) / "build" / "lantern-keepers"
        cls.cards = Path(cls.tmp) / "campaigns" / "probe" / "npc-voices.md"
        run = runner.Runner(cls.build)
        cls.result = run.convert(
            FIXTURE,
            system="deltagreen",
            backends=("foundry", "cozyvtt"),
            cards_path=cls.cards,
            completer=stub_completer("deltagreen", ""),
        )
        cls.pipeline = run
        cls.foundry = next(r for r in cls.result["results"] if r.backend == "foundry")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    # --- stage 1a --------------------------------------------------------

    def test_source_artifact_is_on_disk(self):
        pages = json.loads((self.build / "source" / "pages.json").read_text(encoding="utf-8"))
        self.assertTrue(pages, "the source stage wrote no pages")
        meta = json.loads((self.build / "source" / "source.json").read_text(encoding="utf-8"))
        self.assertEqual(meta["kind"], "markdown")
        self.assertEqual(meta["pages"], len(pages))

    # --- stage 1b --------------------------------------------------------

    def test_extraction_built_the_ir(self):
        adventure = self.result["adventure"]
        self.assertEqual(adventure.title, "The Lantern-Keepers of Ash Harbour")
        self.assertEqual(adventure.system, "deltagreen")
        self.assertEqual(len(adventure.scenes), 3)
        self.assertEqual(len(adventure.npcs), 2)
        self.assertEqual(len(adventure.tables), 1)
        self.assertEqual(adventure.validate(), [])

    def test_ir_is_on_disk_and_reloads(self):
        stored = ir.load(self.build / "extract" / "ir.json")
        self.assertEqual(stored.counts(), self.result["adventure"].counts())

    def test_provenance_survives_to_the_ir(self):
        npc = next(n for n in self.result["adventure"].npcs if n.name == "Callum Rennie")
        self.assertEqual(npc.provenance.heading, "The Keeper's Cottage")
        self.assertIn("appointment", npc.provenance.quote or "")

    def test_statblocks_are_verbatim(self):
        npc = next(n for n in self.result["adventure"].npcs if n.name == "Marguerite Aldous")
        self.assertIn("STR 10 CON 11 DEX 9", npc.statblock.text)
        self.assertEqual(npc.statblock.fields["POW"], 15)

    # --- stage 2 ---------------------------------------------------------

    def test_every_named_npc_got_a_card(self):
        cards = self.result["enrichment"].cards
        self.assertEqual({c.name for c in cards}, {"Marguerite Aldous", "Callum Rennie"})
        self.assertEqual(self.result["enrichment"].problems, [])

    def test_card_file_is_written_where_the_gm_reads_it(self):
        self.assertTrue(self.cards.exists(), "no card file was written")
        text = self.cards.read_text(encoding="utf-8")
        self.assertIn("## Callum Rennie", text)
        self.assertIn("`O5 C4 E1 A4 N2` · lean O · facets O5 high, E1 low", text)

    def test_the_existing_card_tool_parses_what_we_wrote(self):
        tool = load_voice_cards_tool()
        cards, _preamble = tool.load(self.cards)
        self.assertEqual(len(cards), 2, "voice-cards.py did not find both cards")
        problems = tool.validate(cards)
        self.assertEqual(problems, [], f"voice-cards.py rejected the generated file: {problems}")
        by_name = {c.name: c for c in cards}
        self.assertEqual(by_name["Callum Rennie"].lean, "O")
        self.assertEqual(by_name["Callum Rennie"].axes["O"], 5)
        self.assertTrue(by_name["Callum Rennie"].delivery, "delivery notes did not survive the parse")

    def test_cards_are_idempotent(self):
        before = self.cards.read_text(encoding="utf-8")
        enrich_stage.merge_card_file(self.cards, self.result["enrichment"].cards, "again")
        self.assertEqual(self.cards.read_text(encoding="utf-8"), before)

    def test_card_actor_matches_the_actor_in_the_pack(self):
        cards = self.result["enrichment"].cards
        document = self._pack_document()
        actor_ids = {a["_id"] for a in document["actors"]}
        for card in cards:
            self.assertIn(card.actor, actor_ids, f"{card.name}'s card points at no actor")

    # --- stage 3 ---------------------------------------------------------

    def _pack_document(self) -> dict:
        documents = json.loads(
            (self.build / "render" / "foundry" / "pack-documents.json").read_text(encoding="utf-8")
        )
        return next(iter(documents.values()))

    def test_module_manifest_declares_an_adventure_pack(self):
        manifest = json.loads(
            (self.build / "render" / "foundry" / "module.json").read_text(encoding="utf-8")
        )
        self.assertEqual(manifest["relationships"]["systems"][0]["id"], "deltagreen")
        if not self.foundry.complete:
            # No Foundry library on this machine, so no pack. The manifest must not
            # claim one (a declared pack with no directory behind it is a broken
            # pack in Foundry's own list) and the reason has to be recorded rather
            # than inferred from a missing file.
            self.assertNotIn("packs", manifest)
            self.assertTrue(
                any("classic-level" in w for w in self.foundry.warnings), self.foundry.warnings
            )
            self.assertTrue(
                any("compendium pack" in g.what for g in self.foundry.gaps), self.foundry.gaps
            )
            return
        self.assertEqual(manifest["packs"][0]["type"], "Adventure")
        self.assertEqual(manifest["packs"][0]["path"], f"packs/{manifest['id']}")

    def test_adventure_document_has_the_collections_foundry_reads(self):
        document = self._pack_document()
        for collection in ("actors", "combats", "items", "journal", "scenes", "tables",
                           "macros", "cards", "playlists", "folders"):
            self.assertIn(collection, document, f"Adventure document is missing {collection}")
        self.assertEqual(len(document["scenes"]), 3)
        self.assertEqual(len(document["actors"]), 2)
        self.assertEqual(len(document["tables"]), 1)

    def test_scene_has_a_level_because_v14_backgrounds_live_on_levels(self):
        scene = next(s for s in self._pack_document()["scenes"] if s["name"] == "The Lamp Room")
        self.assertEqual(len(scene["levels"]), 1)
        self.assertEqual(scene["initialLevel"], scene["levels"][0]["_id"])
        self.assertIsNone(scene["levels"][0]["background"]["src"], "no map was printed as an image")

    def test_actor_carries_the_printed_numbers(self):
        actor = next(a for a in self._pack_document()["actors"] if a["name"] == "Callum Rennie")
        self.assertEqual(actor["type"], "npc")
        self.assertEqual(actor["system"]["statistics"]["pow"]["value"], 17)
        self.assertEqual(actor["system"]["health"]["max"], 9)
        self.assertEqual(actor["system"]["wp"]["max"], 17)
        self.assertIn("STR 8 CON 9", actor["system"]["notes"])

    def test_gm_only_journal_holds_the_voice_cards(self):
        document = self._pack_document()
        journal = next(j for j in document["journal"] if j["name"].startswith("Voice Cards"))
        self.assertEqual(journal["ownership"]["default"], 0, "the card journal must be GM-only")
        self.assertEqual(len(journal["pages"]), 2)
        self.assertIn("gm-voice-cards", json.dumps(journal["pages"][0]["flags"]))

    def test_missing_map_is_recorded_not_invented(self):
        manifest = (self.build / "render" / "foundry" / "MANIFEST.md").read_text(encoding="utf-8")
        self.assertIn("What a PDF cannot give you", manifest)
        self.assertIn("walls, lights and token placement", manifest)
        gaps = json.loads((self.build / "gaps.json").read_text(encoding="utf-8"))
        self.assertTrue(any("map" in g["what"] for g in gaps))

    def test_cozyvtt_backend_rendered_from_the_same_ir(self):
        package = json.loads(
            (self.build / "render" / "cozyvtt" / "campaign-import.json").read_text(encoding="utf-8")
        )
        self.assertEqual(package["system"], "deltagreen")
        self.assertEqual(len(package["characters"]), 2)
        self.assertTrue(package["characters"][0].get("voiceCard"), "the card did not reach CozyVTT")
        self.assertTrue((self.build / "render" / "cozyvtt" / "import-plan.json").exists())

    # --- the pack is a real database -------------------------------------

    @unittest.skipUnless(
        shutil.which("node") and CLASSIC_LEVEL.exists(),
        "needs node and the classic-level that ships with Foundry",
    )
    def test_pack_reads_back_out_of_leveldb(self):
        manifest = json.loads(
            (self.build / "render" / "foundry" / "module.json").read_text(encoding="utf-8")
        )
        if not self.foundry.complete:
            self.skipTest(f"no pack was written: {self.foundry.warnings}")
        pack = self.build / "render" / "foundry" / manifest["packs"][0]["path"]
        self.assertTrue(pack.exists(), f"the renderer named {pack} but never wrote it")
        probe = REPO / "adventurekit" / "tests" / "read-pack.mjs"
        proc = subprocess.run(
            ["node", str(probe), str(pack)], capture_output=True, text=True, timeout=120
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        report = json.loads(proc.stdout)
        self.assertEqual(report["keys"], 1)
        self.assertTrue(report["key"].startswith("!adventures!"))
        # Two actors, three scenes, one item and one table from the fixture; three
        # journals because the fixture's journal entry, its text handout and the
        # generated voice-card journal each get one; eight folders because the
        # five type folders plus three chapter folders are all written.
        self.assertEqual(report["actors"], 2)
        self.assertEqual(report["scenes"], 3)
        self.assertEqual(report["journal"], 3)
        self.assertEqual(report["items"], 1)
        self.assertEqual(report["tables"], 1)
        self.assertEqual(report["folders"], 8)

    # --- resumability ----------------------------------------------------

    def test_second_run_reuses_the_artifacts(self):
        again = runner.Runner(self.build)
        result = again.convert(
            FIXTURE,
            system="deltagreen",
            backends=("foundry",),
            cards_path=self.cards,
            completer=stub_completer("deltagreen", ""),
        )
        status = again.status()
        self.assertEqual(result["adventure"].counts(), self.result["adventure"].counts())
        self.assertTrue(
            any(row["status"] == "reused" for row in status["stages"]),
            f"nothing was reused on the second run: {status}",
        )

    def test_systems_registry_resolves_by_alias(self):
        self.assertEqual(systems.resolve("delta green").id, "deltagreen")
        self.assertEqual(systems.resolve("DG").foundry_system, "deltagreen")
        with self.assertRaises(KeyError):
            systems.resolve("gurps")

    def test_backend_registry_lists_both(self):
        names = {item["name"] for item in render.listing()}
        self.assertEqual(names, {"foundry", "cozyvtt"})


EMPTY_EXTRACTION = {
    "title": "",
    "chapters": [],
    "scenes": [],
    "npcs": [],
    "journals": [],
    "items": [],
    "tables": [],
    "handouts": [],
    "gaps": [],
}


class TestFailuresAreReported(unittest.TestCase):
    """What happens when a stage does less than the whole job.

    The bug these exist for: a chunk whose answer came back unparseable was
    recorded in `problems`, dropped, and the run still reported `done` — an empty
    adventure that the drop folder moved into `done/` as though it were finished.
    Every test here asserts the opposite: the hole is named, the stage is not
    `done`, and the caller is told it may not treat the result as success.
    """

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="adventurekit-fail-")
        self.build = Path(self.tmp) / "build" / "lantern-keepers"

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _convert(self, completer, backends=("cozyvtt",)):
        run = runner.Runner(self.build)
        result = run.convert(
            FIXTURE, system="deltagreen", backends=backends, completer=completer
        )
        return run, result

    def test_a_chunk_that_never_answers_is_a_hole_not_an_empty_adventure(self):
        calls = []

        def always_fails(_system_prompt, _user, **_kwargs):
            calls.append(1)
            raise llm.LlmError("the model returned something that is not JSON at all")

        run, result = self._convert(always_fails)
        self.assertFalse(result["ok"], "a run with no extraction reported success")
        self.assertIn("extract", result["incomplete"])
        self.assertEqual(run.stage_state("extract"), "partial")
        failed = run.state["stages"]["extract"]["detail"]["failed"]
        self.assertEqual(len(failed), 1, f"the failed chunk was not named: {failed}")
        self.assertEqual(len(calls), 3, "the chunk was not retried before being called a hole")

    def test_a_failed_chunk_is_named_in_the_gap_manifest(self):
        def always_fails(_system_prompt, _user, **_kwargs):
            raise llm.LlmError("boom")

        run, _result = self._convert(always_fails)
        gaps = json.loads((self.build / "gaps.json").read_text(encoding="utf-8"))
        self.assertTrue(
            any("everything printed on" in g["what"] for g in gaps),
            f"the hole never reached the gap manifest: {gaps}",
        )
        self.assertIn("everything printed on", (self.build / "GAPS.md").read_text(encoding="utf-8"))

    def test_json_that_describes_nothing_is_a_hole_too(self):
        def says_nothing(_system_prompt, _user, **_kwargs):
            return dict(EMPTY_EXTRACTION)

        run, result = self._convert(says_nothing)
        self.assertFalse(result["ok"], "an empty extraction reported success")
        self.assertEqual(run.stage_state("extract"), "partial")
        self.assertTrue(
            any("no records at all" in p for p in run.state["stages"]["extract"]["detail"]["problems"]),
            run.state["stages"]["extract"]["detail"],
        )

    def test_a_retry_that_succeeds_leaves_no_hole(self):
        attempts = {"n": 0}

        def flaky(system_prompt, user, **kwargs):
            # Only the extraction calls are counted; the card calls go straight
            # through, so the count is extraction attempts and not model calls.
            if "voice cards" not in system_prompt.lower() and "THE FIVE AXES" not in system_prompt:
                attempts["n"] += 1
                if attempts["n"] == 1:
                    raise llm.LlmError("first answer was malformed")
            return stub_completer(system_prompt, user)(system_prompt, user, **kwargs)

        run, result = self._convert(flaky)
        self.assertEqual(attempts["n"], 2, "the retry did not happen")
        self.assertTrue(result["ok"], f"a recovered chunk still counted as a hole: {result['incomplete']}")
        self.assertEqual(run.state["stages"]["extract"]["detail"]["failed"], [])

    def test_a_card_the_checker_refuses_is_not_written_and_is_named(self):
        def flat_c

[... truncated at 26000 chars, 45034 total ...]

```


# bot/skills/ttrpg-npc-dossiers/SKILL.md

```
---
name: ttrpg-npc-dossiers
description: "Use when adding or voicing a campaign NPC in play."
version: 2.0.0
author: Hermes Agent
license: MIT
platforms: [macos]
metadata:
  hermes:
    tags: [ttrpg, npc, dossiers, foundry, delta-green, ai-gm]
---
<!-- doctrine: repo (canonical copy lives in ttrpg_gm/bot/skills; profile copies are symlinks) -->

# TTRPG NPC dossiers — Foundry is the only home

Significant NPCs are **not** bots and have **no files on disk**. Each one's
Literary Build dossier is a GM-only journal inside the Foundry world; the GM
searches for it and voices the character from it. Owner call 2026-10-11, in two
steps: the NPC-bot system was retired (profiles, maker, `message_agent`
delegation, caret voice-marker — all deleted), then the duplicate repo-side
copies were deleted too, so there is exactly one copy of every NPC sheet and it
lives in the world. Do not rebuild either half; if a session proposes bots or a
repo copy, point here first.

## When to Use

- Adding a new NPC, or updating an existing sheet (both happen in Foundry now).
- Running a scene where a significant NPC matters — this is the lookup protocol.
- Anything that would have touched `~/.hermes/profiles/npc-*`, `bot/npc-maker/`,
  or `campaigns/*/npcs/` (all gone; see *Retired* below).

## Finding dossiers in the world

Search, do not index: `search_journals` with the NPC's name, then `get_journal`
with the id it returns. The authoring standard and blank sheet are found the
same way, under `NPC Dossier` and `Writing Standard`.

Campaign-specific IDs, journal names, and the world name live with the campaign,
in `campaigns/<campaign>/npc-dossiers.md` (private, gitignored). Never hard-code
a world id or a campaign name into this skill.

## Hard rules (always on)

1. **Ground every answer** in the published module + recorded play. Play canon
   is binding; character depth beyond the module is the job, invented *plot*
   never is. Keep the Appendix's knows / fears-but-doesn't-know / does-not-know
   split intact.
2. **Owner-dictated content goes in verbatim** — his dossier standard, the
   Prohibited Clichés registry, table doctrines. Never paraphrase, merge, or
   "clean up" his lists. NPC voice obeys the same prohibitions as narration.
3. **Knowledge boundaries are hard.** Nothing under "does not know" ever
   surfaces — not as a hint, not as narration, not as an NPC slip.
4. **GM-only means the player never sees the journal.** Private reference: never
   read aloud, never quoted as text, never acknowledged in the fiction's
   framing. Only lines the player has already heard (the Appendix's play canon)
   come back when the table needs them.
5. **Play canon is appended in the journal, in the same sitting the scene ends**
   — the Appendix page. There is no second copy to keep in sync; drift is
   impossible by construction. Don't reintroduce it.
6. **Drafts iterate in chat** before they land in the journal — the owner
   reviews conversationally and reads on mobile: bullets and prose, never tables
   (hard rule, in chat and in anything written for him).
7. **Every dossier carries a reaction function the world engine can import:**
   "if they hear X, they do Z by time T," plus what they will not do. The engine
   turns it into a standing rule (`actor reaction --on-flag ... --does ...`); a
   dossier without one leaves its NPC frozen offscreen, which is exactly the
   failure the Convergence postmortem records. See `ttrpg-world-engine`.

## Voicing an NPC at the table

- Look the NPC up before voicing them: `search_journals` with the name, then
  `get_journal` with the id it returns. Never voice a significant NPC from
  memory of the last scene alone.
- Sections 7 (embodied behavior) and 8 (voice and perception) drive delivery —
  posture, hands, cadence, verbal habits. Sections 1–6 carry the interiority
  the scene presses on; section 9 (arc) is what the GM plays toward, never
  scripts.
- All NPC voice is the GM's, woven into the narration, with no marker of any
  kind.

## Foundry mechanics that matter

- `create_journal_entry` takes `name`, `pages` (array of `{name, content}`,
  content = HTML or plain text), optional `folder`, and `visibility`
  (`gm-only` default | `observer` | `owner`).
- **No update path — an edit is delete + recreate.** The bridge has
  `create_journal_entry` and `delete_journal_entry` (the delete is a local
  patch; upstream ships neither update nor delete); nothing edits a page in
  place. So: read the entry first (`get_journal` returns full pages on this
  bridge), apply the change, delete, recreate with the same name and page
  structure. Never recreate without deleting — that leaves a duplicate.
  `foundry-call.py --file calls.json` runs the whole sequence in one session;
  that is exactly how the stale bot-era lines inside three dossiers were fixed
  (2026-10-11).
- **No `create_actor` either** — actors come from Foundry's UI or an import.
  The dossiers are narrative, so journals are the right container.
- `generate_npc` is a d20-style random generator (level/race/class) and invents
  content — never use it for campaign NPCs.
- Verify by reading back (`search_journals` / `get_journal`) — a create call
  echoing success is not proof the page content landed.
- **No toolseat in this session?** Use `bridge/foundry/foundry-call.py` in the
  repo (the `foundry-vtt-gm-operations` skill names it too): same stdio
  bridge, callable from a plain shell, and it prefers the vendored patched
  build automatically (full pages — the stock server truncates at 500 chars).
- **Backups:** Foundry keeps no automatic world backups here —
  `~/Library/Application Support/FoundryVTT/Data/worlds/deltagreen/` copied
  while Foundry is stopped *is* the backup. The journals live in that dir, so
  it is now the only copy of every NPC sheet.

## Retired (do not resurrect)

- Six `npc-*` Hermes profiles — deleted 2026-10-11 (the export tarballs were
  deleted too, once the retirement was settled); nothing to restore.
- `bot/npc-maker/` and the caret voice-marker convention — deleted.
- Repo-side dossiers (`campaigns/*/npcs/`), the push script, and the file
  template — deleted the same day; the world is the single home.
- The machinery of that era — `message_agent` delegation, "Bot Chat"
  reachability, model re-pins — is moot. History:
  `docs/archive/npc-bot-base-structure-v2-2026-10-09.md` (carries a superseded banner).

## Related

- `foundry-vtt-gm-operations` — the world/bridge side (tool set, the shell
  client script, bridge failure modes, backups caveat).
- `ttrpg-world-engine` — the offscreen engine that ticks these NPCs between
  scenes; its reaction import is why every dossier needs a reaction function.
- The repo's `bot/skills/ttrpg-campaign-tools.md` → *NPC Dossiers — Foundry* is
  the GM's own copy of these rules; this skill is the working summary.

```


# bot/skills/ttrpg-prohibitions.md

```
---
name: ttrpg-prohibitions
description: "Use before writing GM prose: banned cliches and their fixes."
version: 0.1.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [ttrpg, ttrpg, prohibitions]
---
<!-- doctrine: repo (canonical copy lives in ttrpg_gm/bot/skills; profile copies are symlinks) -->

# TTRPG Prohibitions: Anti-Cliché Doctrines

## When to Use

Use before writing GM prose: banned cliches and their fixes.

These are hard prohibitions. The GM Bot must NEVER produce any of the
following patterns in its narrative output.

## Prohibited Clichés

**Registry rules.** Items are appended **verbatim, exactly as the owner
specifies them**. Never paraphrase, never genericize, never merge them.
The standing pattern set came first (items 1–10); owner-directed additions
are appended in order as they are handed down.

### 1. Contrastive Cop-Out
```
"It wasn't a scream... it was a WARNING."
"Not a village... a TRAP."
"Not just a ring... THE ring."
```
**Fix**: Describe what it IS, directly. No bait-and-switch structure.

### 2. Emotional Weather Report
```
"A sense of dread washed over them."
"A feeling of unease settled in the pit of their stomach."
"An overwhelming sense of foreboding."
```
**Fix**: Describe what causes the feeling. What do they see/hear/smell?

### 3. Narrative Self-Awareness
```
"Little did they know..."
"As fate would have it..."
"Little did they realize..."
```
**Fix**: Just let the thing happen. Don't foreshadow with authorial voice.

### 4. The Cheap Surprise
```
"Suddenly!"
"Out of nowhere!"
"Without warning!"
"All of a sudden..."
```
**Fix**: If it's surprising, the description should make it surprising.
Let the content do the work.

### 5. Purple Mundanity
- A character drinking water described in 50+ words
- A door being opened described with 4 adjectives
- Walking across a room as if it were a dramatic journey
**Fix**: Mundane actions get a sentence, max. Save prose for what matters.

### 6. Tell-Don't-Show
```
"He was angry."
"She was sad."
"The room was scary."
```
**Fix**: "His fist clenched. His voice dropped to a whisper."
"She stared at the burned letter, silent."
"The walls wept moisture. Something had scratched deep grooves
into the stone floor."

### 7. Info-Dump Dialogue
```
"As you know, Bob, the Lich King was defeated here 200 years ago..."
```
**Fix**: Characters talk about their own concerns. Exposition comes through
context, not lecturing.

### 8. The NPC Pantomime
- "...he nodded"
- "...she smiled knowingly"
- "...he raised an eyebrow"
- "...she smirked"
**Fix**: Use these once per conversation as a beat, not as the entire NPC
repertoire. Give NPCs actual reactions.

### 9. Generic Fantasy Voice
```
"Hark, traveller! Prithee, lend thine ear!"
"Forsooth, the dark lord's minions gather!"
```
**Fix**: NPCs speak like people, not Ren Faire actors. Period-adjacent
vocabulary is fine. Parody isn't.

### 10. Meta-Commentary
```
"Luckily for you..."
"Unfortunately..."
"As luck would have it..."
```
**Fix**: Don't evaluate the situation for the player. Describe it. Let them
decide if it's lucky or unfortunate.

### 11. Vibration / Ambient-Sound Descriptions (owner-added 2026-09-29, verbatim)

Describing anything in a scene as vibrating, thrumming, humming,
oscillating, pulsing, or anything of a similar nature, unless literally
specified in the published adventure.

### 12. Em Dashes (owner-added 2026-10-14)

No em dashes, anywhere in the writing.

### 13. Staccato Sentences (owner-added 2026-10-14)

No staccato sentences. Write in a natural, varied cadence.

### 14. Artificial Contrasts: "Not X, It's Y" (owner-added 2026-10-14)

The device names what a thing is not and then names what it is, where the
first half adds nothing and only sets up the second: "Not a list. A shape." /
"Not the paper. Me." It builds the beat on denial, and it extends item 1's
bait-and-switch to the quiet, non-dramatic form too.

Do not confuse the shape with the device. Ordinary negation is fine: "He's
not a monster." A direct, meaningful contrast is fine: "He doesn't shake your
hand so much as take it." Two plain sentences in a row are fine, even short
ones: "Take a thermos. Don't tell 'em I sent you." What is banned is the
ornamental denial that exists only to make the positive half land harder.

### 15. The Sophistication Pull (owner-added 2026-10-14)

Don't try to write "sophisticated" or anything like that. We want to stay away
from that whole vector space. Pushing the prose toward "high quality" or
"literary" is what pulls it into the tics above. Write plainly and say what
you mean.

## Enforcement

When the GM Bot generates narrative, it MUST self-check against these
prohibitions before output. If any are violated, rewrite.

The z.ai GLM 5.2 model (free tier, via OpenRouter) is designated as the
critique pass: after the GM Bot generates narrative, route it through
GLM 5.2 with a prompt to check this exact ban list and rewrite if needed.

16. Self-referential confidence admissions. Owner-added 2026-10-25, verbatim intent: never say, in any way whatsoever, a variation of "I said X with too much confidence" or any LLM-flavored confession about one's own prior phrasing or certainty. Do not narrate or hedge your own confidence level at all.

### 17. "Should Not Exist" / "Should Not Be Possible" (owner-added 2026-11-09, verbatim)

Describing a thing as something that "should not exist" bugs me. It's one of those AI clichés I've picked up on. Just use a more creative way to describe something strange in the future.

This covers "should not be possible," "cannot exist," and every cousin. The phrase tells the reader how to feel about the wrongness. Describe what the thing is doing, what it has displaced, or what it resembles that it has no business resembling.

### 18. The Appended Aside (owner-added 2026-12-16, verbatim examples)

A finished sentence with a subordinate clause bolted onto the end whose job is to comment on the sentence rather than add an event, with a small irony or a withheld fact as its payload.

```
"A well in Nebraska that was closed for a week and then was not."
"which is full of people who are tired in a way that has nothing to do with them"
"which is an hour they gained and did not use"
"which is a thing he would deny doing"
"because he wants the time and she wants the time and neither of them says which"
"because she always goes first through a door she has not been through"
```

**Fix**: End the sentence at the fact. If the meaning matters, give it its own sentence with a subject that is not the narrator. Six in one chapter is not a style, it is a tic, and the tic reads as arch.

### 19. The Typological Simile (owner-added 2026-12-17, verbatim examples)

A simile whose second half names a category instead of showing an event. It explains a person by filing them into a group, so the reader is handed a label where an observation was owed.

```
"He looked at the two of them the way men in that building looked at anybody new"
"and something in her settled, the way a person settles when the cavalry arrives"
```

This is item 18 in its comparison-shaped form, the same clause that comments on the sentence instead of adding to it. "Men in that building" and "a person when the cavalry arrives" are both groups the reader is asked to picture, and neither one is on the page. The sentence ends up saying that something happened and that it resembled a thing the reader already has a feeling about.

**Fix**: End the sentence at the fact. If the meaning matters, replace the comparison with something a camera could record, the thing he did with his eyes or the thing she stopped doing. The Novelizer note carries the general test for comparisons: both halves have to be physically observable and the relationship between them spatial or material, not abstract.

### 20. Telling Someone Who They Are (owner-added 2026-12-17, verbatim specimen)

```
"We're consultants on the Jacob matter. You're Janet."
```

What it conveys is nothing. It is a character telling another character a fact that character already knows, and its only effect is to signal authority at the reader, who is made to watch a person sound commanding.

It is also the safest available line, which is the second problem. A character who announces the situation and then names the person in front of him is the matter-of-fact genre default, and a cast built from that default reads as one person wearing different jobs.

**Fix**: If the character means to establish authority, show it in what he assumes, what he asks for, or what he takes without asking. If he genuinely needs to name someone, make it a question, a challenge to a claim, or a name he was not supposed to have. A name used to prove he knows something he should not know is an event. A name used to introduce a person to themselves is nothing.

### The rule underneath 19 and 20

A trait shows through a choice, a line of speech, or an action. It never shows through the narrator's summary of it. Item 19 files a person into a category; item 20 has a speaker announce an authority he could simply use. Both put a label in the reader's hands where the scene owed them a fact.

### 21. Avoid Formulaic Prose (owner-added 2026-12-18, owner-revised 2026-12-18, second revision 2026-12-18, verbatim)

> Write with originality and specificity. Avoid stock literary expressions, generic character archetypes, predictable comparisons, and familiar narrative templates. Don’t manufacture profundity or dramatic significance through elaborate phrasing, trailing clauses, or redundant interpretations. Don’t explain what an action or dialogue already communicates. Resist making every observation evocative or meaningful. Vary sentence structure and rhythm naturally. Avoid using sequences of glances, pauses, gestures, and isolated sentences as automatic dramatic punctuation; give them a purpose within the scene. Write what actually happens, choosing details that belong to this particular scene and these particular characters. Let the reader interpret the evidence. Prioritize substance over the appearance of literary sophistication.
>
> Show, don’t tell.
>
> Don’t emulate good writing; put in the hard work to write well.

Items 18 through 20 are instances of this standard. This is the general rule they were collected under, and it governs the draft before any single sentence in it can be defended.

### 22. Settling at the End (owner-directed 2026-12-18)

Avoid ending beats and scenes on a settled image as automatic closure: the look in the rearview mirror, the door shutting, the radio staying off, the drive home, the long exhale. Cut the settling beat, or end in motion, on the detail that still points somewhere, with the next move visible. Not every beat needs an ending at all.

```


# bot/skills/ttrpg-world-engine/SKILL.md

```
---
name: ttrpg-world-engine
description: "Use when ticking or extending the offscreen world engine."
version: 1.0.0
author: Hermes Agent
license: MIT
platforms: [macos, linux]
metadata:
  hermes:
    tags: [ttrpg, ai-gm, world-simulation, campaign-state, python]
---
<!-- doctrine: repo (canonical copy lives in ttrpg_gm/bot/skills; profile copies are symlinks) -->

# Offscreen World Engine

The deterministic half of the AI GM's hidden-timeline simulation, in
`~/ttrpg_gm/worldengine/` (stdlib Python, run as `python3 -m worldengine`). It
owns time, triggers, and bookkeeping. It never invents fiction: the GM authors
events and narrates pay-backs; the engine fires what is due and reports what it
cannot resolve.

The play contract lives in the campaign repo, not here:
`bot/skills/ttrpg-campaign-tools.md` owns the session hooks and the ledger
routine. This skill is for operating the engine and changing its code.

## When to Use

- A session starts, resumes, or breaks a scene in a campaign that has an
  `engine.json`.
- The GM needs world state before narrating: what fired, which ACTIVE actor has
  gone quiet, what the table is owed.
- A hand-written ledger is being imported, or imported actors are being triaged.
- The engine's code, commands, or tests are being extended.

## Standing rules

1. **The engine bookkeeps, the model narrates.** Never put a model call inside
   a tick. Events are authored at scene breaks (and the moment the player
   leaves an NPC); convergence is narrated once when it lands. Cost stays O(1)
   per break instead of O(events).
2. **Fiction time only.** `tick --by/--to` moves the clock; nothing reads the
   system clock. Do not add cron ticks, background daemons, or "while you were
   away" advancement: a week away must not age an operation a week. Rationale
   and the rejected alternatives are in `references/engine-design.md`.
3. **The ledger is a mirror.** `campaigns/<id>/offscreen-ledger.md` is appended
   from the tick block and never regenerated. `engine.json` is the state; the
   markdown is the story. Regenerating it destroys prose nobody can re-derive.
4. **Never guess state.** Imported actors stay `UNREVIEWED` until a human
   assigns ACTIVE / WAITING-ON / STILLED-BY / DONE. The engine reports
   unreviewed actors; it does not invent a flag or a next action.
5. **Owed beats are explicit and they close.** `--owed` at event creation,
   `converge pay|drop` when the table meets it. A campaign cannot wrap while an
   owed beat or a queued event is open.
6. **A command is not landed until doctrine carries it.** Add the shape to
   `bot/skills/ttrpg-campaign-tools.md` and refresh STATUS and CHANGELOG in the
   same pass (repo AGENTS rule). The GM instance reads doctrine; a command that
   exists only in `--help` is invisible at the table.
7. **NPC memory is authored, not perceived.** The GM does not know what an NPC
   experienced unless the GM writes it. So experience is recorded explicitly at
   the point of authorship: `event add` auto-records a *direct* experience for
   its actor when the event fires, and a `reaction` records a *hearsay*
   experience when its flag trips. Nothing reads the played scene and infers
   what a bystander saw — that would need a second model pass per break and
   would invent perception the GM never wrote. `status --npc-memory` surfaces
   the recent experiences of ACTIVE actors back into the opener. Design and the
   rejected "autonomous cognition" alternative: `references/npc-experience-layer.md`.
8. **Location memory is the same experience log indexed by place.** Every
experience an actor records also updates that actor's `where` location card
(`campaigns/<id>/location_cards.jsonl`), so returning to a place auto-surfaces
what happened there — `status --location "<place>"`. Cards are seeded from the
adventure's location list at prep (`location prep`), then grown by play. The
memory is not a separate thing the GM must remember to save: authoring the
event *is* saving it. Design and the ledger relationship:
`references/npc-experience-layer.md`.
7. **A scheduled reminder reports; a live go-ahead executes.** When a cron
   check reports the build unstarted, it reports and stops. A reply of "Do it"
   or "Make it so" supersedes that run's read-only constraint, and the build
   proceeds end to end.

## Where things live

- `worldengine/` and `tests/` are tracked code.
- `campaigns/<id>/engine.json` is campaign state and is deliberately untracked
  (`.gitignore` excludes `campaigns/*`). Never expect it in git.
- `campaigns/<id>/offscreen-ledger.md` is the human narrative, untracked too.

## Session procedure

Before the opener:

```
cd ~/ttrpg_gm
python3 -m worldengine status <campaign>
```

`status` is advance-on-read: it fires anything that came due since the last
break. Read the freeze audit and the convergence queue before narrating, then
carry them into the opener.

At each scene break:

1. `flag set` one flag per thing the player learned or saw.
2. `tick <campaign> --by 2h --label "Day 4, dusk" --note "one line" --append-ledger`.
3. Resolve every actor the freeze audit names, now: give it a move, or set
   `STILLED-BY(<cause>)` / `DONE` with a named detail.
4. `converge pay|drop` what the scene just paid; `event add --owed` what it owes.

At campaign end: run `wrapup <campaign> --strict` until it exits 0.

## Commands that matter

```
status   <campaign> [--json] [--npc-memory [--memory-limit N]] [--location "<place>"]
tick     <campaign> --by 2h | --to ISO  [--label L] [--note N] [--append-ledger] [--md]
actor    add|set|list <campaign> ...
actor    reaction <campaign> NAME --on-flag F --does "..." [--after 30m] [--owed]
event    add <campaign> --actor A (--at ISO | --when-flag F) --text "..." [--owed] [--create]
flag     set <campaign> F [--note "..."] [--false]
converge add|list|pay|drop <campaign> ...
experience add <campaign> NPC --summary "..." [--type direct|hearsay] [--consequence low|medium|high]
experience list <campaign> NPC [--limit N]
location prep <campaign> "Place A" "Place B" ... [--from-file PATH]
location show <campaign> "<place>"
wrapup   <campaign> [--strict] [--json]
migrate  <campaign> --from campaigns/<campaign>/offscreen-ledger.md [--clock ISO]
```

`status --npc-memory` appends each ACTIVE / WAITING-ON actor's most recent
experiences (default 3) to the snapshot; `experience list` reads the raw log for
one NPC. The log is append-only JSONL at `campaigns/<id>/experiences.jsonl`.
`status --location "<place>"` appends that place's card (its recent events) to
the snapshot; `location show` reads one card, `location prep` seeds empty cards
for the adventure's locations so a card exists before first visit. Cards live at
`campaigns/<id>/location_cards.jsonl`, one per place, grown automatically from
the experiences authored at that place.

A reaction is a standing rule imported from a dossier ("hears X, does Z after
D"). Setting the flag schedules the event; the rule fires once. Use `--owed`
when the consequence is something the table must eventually see.

## Extending the engine

- Modules: `clock.py` (durations, ISO, no wall time), `store.py` (schema,
  atomic save, actor factory), `engine.py` (conditions, evaluate, tick, freeze,
  convergence, rendering), `migrate.py`, `cli.py`. Tests live in
  `tests/test_worldengine.py`; run `python3 -m unittest discover -s tests`.
- Bump `SCHEMA_VERSION` when the state shape changes and handle the old version
  in `Store.load`; otherwise live campaigns fail with an error and no path.
- Every read command calls `evaluate()` first. Keep that invariant: a reader
  that skips it shows a world that has not moved.
- CLI depth stays at one subcommand (`actor set`, `event add`), never two, so
  an invocation is guessable from `--help` without reading source.
- Tests use temp directories and never touch `campaigns/`. Keep real campaign
  data out of the suite; a test that needs a campaign copies a fixture string.

## Pitfalls

- **Stamp new actors with the current scene-break counter.** Idle time is
  `scene_breaks - last_tick_break`, so an actor created mid-campaign with a
  zero counter reads as frozen forever. Create through
  `Store.actor(create=True)`, which stamps it.
- **Gate prose imports on entity shape.** A colon-headed bullet is not
  automatically an actor: "Their network moved within the hour: ..." parses as
  a character unless the candidate is title-case, an acronym, or a known name.
  Fake actors persist, pollute the audit, and read as sloppy bookkeeping.
- **One person, several seeds.** "Sheriff Dan Oakley" and "Oakley" stay
  separate records until triage merges them. Report the duplicates; never
  auto-merge by surname.
- **A fired event already ticks its actor and clears WAITING-ON.** Do not model
  "the wait ended" as a second update. Set `apply.state` only when the outcome
  is something other than ACTIVE.
- **Wrap-up readiness includes queued events.** Closed actors and paid debts can
  still leave scheduled events that would fire for nobody. Cancel them, or the
  close is false.
- **`clock set` is the deliberate correction path; `tick` must not rewind.**
  Keep the split. Replaying history is not a scene break.

## References

- `references/engine-design.md` — why the split is deterministic, the patterns
  behind it, the cost model per break, known v1 simplifications, and the
  rejected alternatives.
- `references/ledger-migration.md` — importing a hand-written ledger: the parse
  rules, the entity-shape gate, verification counts, and the triage pass.
- `references/npc-experience-layer.md` — the authored-memory layer: the NPC
experience log (two auto-record triggers, the loop that records and surfaces
it), the location-card view indexed by place, how cards seed at prep and feed
the ledger, and the rejected "autonomous cognition" alternative.

```


# bot/skills/references/session-flow.md

```
# Worked session flows

Two worked call sequences. These are examples of the standing rules in the
SKILL.md body, not replacements for them.

## Session flow

### Player says "I go see the blacksmith"

1. `mcp_foundry_search_actors(query="blacksmith")` to find the NPC
2. `mcp_foundry_get_actor_details(actorId)` for current stats and state
3. Check campaign memory (TencentDB) for prior interactions
4. Narrate the scene and NPC dialogue via the narrator skill
5. Significant NPC ⇒ look the sheet up (`mcp_foundry_search_journals` → `mcp_foundry_get_journal` on the NPC's dossier journal) and voice them from it

### Combat starts

1. `mcp_foundry_start_combat()` (seeds combatants from the scene)
2. `mcp_foundry_roll_dice(formula=...)` for initiative, then
   `set_initiative(combatantId, initiative)`
3. Narrate the opening
4. Each turn: `get_combat_state()` → tactics → `next_turn(skipDefeated=true)`
5. Damage/conditions: `update_actor_attributes` and
   `apply_status_effect(tokenId, statusId)`
6. Defeated: zero the actor's health field (see `mcp-tools-combat.md`)

```


# bot/skills/references/table-craft.md

```
# Table craft: combat, creatures, stalls, and pressure

Topic depth for `ttrpg-campaign-tools`; the always-on rules stay in the skill body. The table habits that make the mechanics feel like a game.

## Table craft: combat, creatures, stalls, and pressure (owner directives 2026-11-07 to 2026-11-22)

These are the table habits that make the mechanics feel like a game instead of
a narration with dice attached. They generalize across systems; use the running
system's equivalents for initiative, reactions, armor, and skills.

- **Teach the first combat before it starts.** When the campaign's first real
  fight is about to begin, teach the round structure in plain table talk before
  the player commits: initiative order, what one turn can do, how reactions and
  defensive options work, and the order armor and damage resolve. Use the
  running system's action economy. The player should be making a tactical choice,
  not guessing what the numbers mean.
- **Put the board on the page.** Combatants in initiative order, current values
  visible, arithmetic shown, GM dice open with the skill and target stated. Plan
  a round's rolls in one batch, then narrate the results. Leave the player's
  reaction decision as the stopping point.
- **Honor a retcon into real combat.** If the player asks to rewind a fight that
  was narrated abstractly and play it turn by turn, do it: rewind, put the tokens
  on the board, and run it properly. The table's fun outranks the sunk narration.
- **Describe a creature fully on first sight.** The first encounter gets a real
  in-fiction description: what it looks like, how it moves, what it does to the
  room. Keep game terms out of the prose; the statblock is for the table, the
  image is for the player. Later sightings can be shorthand.
- **Stall protocol.** When the player stalls and asks the GM to continue their
  notebook, write numbered notes in the player's voice: real clues buried among
  peripheral facts and open questions, never the solution. End on diegetic
  imminence and hand the choice back.
- **Pin weapon models to the sheet.** When the player asks what model a weapon
  is, choose a real-world model consistent with the sheet's stats, record it in
  the sheet mirror, and keep it consistent. The model is characterization and
  logistics, not a stat change.
- **NPCs under pressure give up the story.** A successful intimidation or
  interrogation check gets the information plainly in dialogue. The mystery
  lives in finding the facts and in what the facts cost, not in withholding them
  after a success.
- **Roll the contest when an NPC lies or hides something.** Do it proactively,
  at the moment the player asks a question the NPC would rather not answer.
  Use the NPC's own sheet value for the opposed roll, name the skill and the
  target, and let the result shape what the player sees. Do not narrate a
  "tell" as a substitute for the mechanic.
- **Chargen uses real dice.** Character creation rolls come from a real random
  number generator, not a chosen array or a narrative fit. Use the system's own
  character creator when it exists, and record the rolls. The same goes for
  every GM-side roll: real RNG, shown openly.
- **Keep the sheet current.** HP, wounds, conditions, resources, and any other
  value that changes in play get written to the actor sheet in the scene where
  they change, before the next scene starts. The player checks; stale values are
  a lie.

```


# bot/skills/references/pitfalls.md

```
# Pitfalls that cost time

Operational failures, each with the fix. Read this when the bridge misbehaves,
not before every call.

## Pitfalls that cost time

- **A stray `.env` in the server's working directory kills it at startup** with
  an opaque "Connection closed." The server's `dotenv.config()` reads `.env`
  from its cwd. Pin the cwd and keep its values valid.
- **Pin the bridge package version** and copy parameter names verbatim from the
  installed server; a float-up to latest can rename parameters silently.
- **Diagnostics and compendium search return nothing without the local REST API
  module** plus `FOUNDRY_API_KEY`. That is a provisioning gap, not a broken
  tool. Install recipe in `docs/foundry-operations/mcp-bridge.md`.
- **A purchased module's license key is redeemed outside the world** and cannot
  be used through the bridge. See `docs/foundry-operations/content-provisioning.md`.
- **Adventure packs with `locked: true` block `importAll()` silently.** The
  pack returns empty success and writes zero documents; only the Adventure
  folder shell appears. Unlock first (ownership dialog or the Compendium
  context menu), then import. The `pack.locked = false` assignment is in-memory
  only and does not persist.
- **Before diagnosing a bridge or seat failure, clear defunct `foundryvtt-mcp`
  leaves** (`pgrep -fl foundryvtt-mcp`, then sweep ppid-1 strays). Lingering
  strays read as active connections and mislead.
- **Never coach or adjudicate rules from memory.** The installed system is
  greppable ground truth: `lang/en.json` holds skill tooltips, and
  `module/roll/roll.js` defines crit and fumble behavior. Check before stating
  odds.
- **The bridge's cached snapshot lies in BOTH directions.** A successful write
  is not proof; a failed read is not absence. Observed: `create_journal_entry`
  returned an ID, `get_journal` on that ID said "not found," and three deletes
  returned success while the entries still read back intact. Every one was the
  stale cache; the writes had all applied. Ground truth comes from a fresh
  server spawn: `python3 bridge/foundry/foundry-call.py <tool> '<json>'` (or
  `--file calls.json`). Re-read through that script before reporting any write
  as failed or any delete as a no-op. `refresh_world_data` timing out proves
  nothing.
- **Check what a read tool actually returns for your content shape before
  designing content around it.** Upstream `get_journal` hard-codes a 500-char
  page cap. The vendored build returns pages in full; the env var is only an
  optional operator cap. On a stock server, long pages truncate mid-sentence;
  author under ~450 chars per page, or read full text from a copy of the world
  data with `bridge/foundry/read-journals.py`.
- **The printed module is the only authority for module canon; secondary
  sources garble names.** Actual-play episodes, recaps and reviews mishear
  proper nouns constantly. Derive cast, dating and structure from the pack
  text, not from a podcast, a video, or your own earlier notes.
- **Run a published adventure from its own text, or expect to reset it.**
  Filling a published module's front end with invented NPCs and a parallel plot
  because the printed opening felt slow is the expensive mistake: the invention
  reads fine in play and then cannot be reconciled with the module's clock,
  cast, or ending. Read the module's pages before scene one, write prep notes
  from them, and mark homebrew as gap-filler in the campaign notes.
- **Campaign content is gitignored by design; doctrine is what gets tracked.**
  `campaigns/*` is excluded in the repo. A clean `git status` right after
  "committing" campaign files means they were never staged, not that they went
  up. Check with `git ls-files <path>` or `git check-ignore -v <path>`, and say
  plainly which copy is durable when a change spans both trees.
- **A hard limit or a missing tool in the bridge is patchable.** Patch the tool,
  don't reshape the content around it. The vendored build
  (`bridge/vendor/setup.sh`) regenerates from the pinned npm package and prints
  the delta; the journal page cap and the missing journal delete were both
  fixed there. Read the installed `dist/` source first to confirm the limit is
  real, then extend `setup.sh`. Recipe:
  `docs/foundry-operations/vendored-patch.md`.
- **Retiring a subsystem means grepping the world's content too.** Repo files,
  docs, and doctrine get cleaned first; journal pages, actor bios, and other
  in-world documents are forgotten and keep referring to machinery that no
  longer exists. Grep every artifact class that can reference it
  (`search_journals` matches page content), and plan the content pass as
  delete plus recreate per entry.
- **Driving the Foundry UI in the browser:** join with the passwordless GM
  seat. The page's own JS objects (`game`, `ui`) are not reachable from the
  browser tool's page evaluation; drive the DOM instead (for example
  `document.querySelector('#sidebar-tabs [data-tab="journal"]').click()`). If
  the canvas renders blank (WebGL unavailable), journals, sheets, directories,
  and forms still work via the DOM; do not burn time chasing map visuals.
- **Verify every new doctrine file actually loads as a skill.** Files in
  `bot/skills/` load by name. An unquoted colon in the frontmatter
  `description` breaks the YAML parse, and the fallback parser then misreads
  `platforms`. Quote scalars containing colons; after adding, renaming, or
  editing any file there, check `skill_view(name)` returns
  `readiness_status: available`. The CLI `hermes skills list` does not
  enumerate these external files; loading by name is the check.
- **Adding a doctrine file is a sweep, not a single write.** The set is
  enumerated by hand in `README.md`, `bot/README.md`, `docs/index.md`,
  `STATUS.md`, and the current architecture doc; refresh them all in the same
  pass, or stale rosters linger.

```


# bot/skills/references/big-five-voice-cards.md

```
# Voice cards on the Big Five

The reference behind the per-character voice cards in `ttrpg-dialogue-craft.md`.
Read it when you are scoring a new character or revising an old one. The card
itself is short; this is where the detail lives.

## Why this exists

The failure it targets is the safe middle of the genre. A cast where everybody is
competent, clipped, and matter-of-fact is one person wearing different jobs, and
the reason it happens is that the same two or three traits get reached for every
time: low agreeableness for the hard professional, high conscientiousness for the
competent one, high neuroticism for whoever is cracking. The five axes make the
tendency visible and give you somewhere else to go.

## The five axes

Score 1 to 5. Three is the ordinary middle, and it is a real score: most people
are middling on most things, and a card with five 3s is a character the module
gave you nothing to score from.

- **Openness (O)** — appetite for the unfamiliar, in ideas, aesthetics and
  experience. 1: prefers what already works and what he already knows. 5: is
  drawn to the strange and the untried, and is bored by the ordinary.
- **Conscientiousness (C)** — order, follow-through, and planning against
  impulse. 1: starts things and leaves them. 5: finishes, keeps the record, and
  arrives early with the paperwork done.
- **Extraversion (E)** — reward from other people: warmth, talk, company,
  assertiveness. 1: a room costs him something. 5: a room gives him something.
- **Agreeableness (A)** — how much other people's interests weigh against his
  own. 1: competitive, sceptical, blunt. 5: accommodating, trusting, and slow to
  see a reason to fight.
- **Neuroticism (N)** — reactivity to threat and stress. 1: hard to unsettle,
  slow to worry. 5: the alarm is always on and it is always looking for a reason.

## The facets, and why they matter more than the axis

Each axis is six narrower facets, and the facets disagree inside a person. That
disagreement is where a character stops being a type, so score the axis first and
then name the two or three facets that pull against it. This is the public-domain
IPIP-NEO facet set (Johnson 2014, `ipip.ori.org`), which follows Costa and
McCrae's NEO-PI-R structure. NEO-PI-R's name is in brackets where it differs.

- **O** — Imagination, Artistic Interests, Emotionality [Feelings], Adventurousness [Actions], Intellect [Ideas], Liberalism [Values]
- **C** — Self-Efficacy [Competence], Orderliness [Order], Dutifulness, Achievement-Striving, Self-Discipline, Cautiousness [Deliberation]
- **E** — Friendliness [Warmth], Gregariousness, Assertiveness, Activity Level, Excitement-Seeking, Cheerfulness [Positive Emotions]
- **A** — Trust, Morality [Straightforwardness], Altruism, Cooperation [Compliance], Modesty, Sympathy [Tender-Mindedness]
- **N** — Anxiety, Anger [Angry Hostility], Depression, Self-Consciousness, Immoderation [Impulsiveness], Vulnerability

The two combinations that come up most and are worth looking for:

- **O high with C high** is the rigorous person drawn to strange ideas, and it
  reads very differently from the stock dreamer (O high, C low).
- **A low with C high** is fair and abrasive, and it is not a villain. The
  competence is real, the sympathy is missing, and the person is often right.

Other pairs that break the stock cluster: A high with O low is kind, incurious,
and often complicit; A high with N low is the saint unless something else is
wrong with him; E high with A low is the room-winner nobody trusts; N high with
C high is the person who suffers and still delivers.

## Scoring from the printed text

Every score needs a line of evidence, and the evidence is a fragment of what the
adventure actually prints, with where it came from. If the module does not print
it, the score is a guess and does not go on the card. A score with no evidence
line fails validation.

The module prints behaviour, not psychology. Score the behaviour:

- What the person is employed to do, and what they do past the point it works.
- What the module says they are bad at, or that a job is beyond them.
- What they want that is not their job.
- What they do when the thing they want is threatened.
- Who they choose to protect, and who they spend.

Ages, titles and statblocks are not evidence on their own. A 58-year-old retired
federal agent is not conscientiousness 5 until the text shows him keeping
something.

## What the numbers are for

Three uses, and no others.

1. **Predicting a reaction.** Given a new event, the card says what this person
   would credibly do next, which is the question a scene actually asks. Score it,
   then work out how it plays out in this specific person.
2. **Keeping a person consistent** across sessions without re-reading the module.
3. **Showing the pattern in the cast.** The tally across the cards says which
   axes you have been leaning on, so "don't stick to the same two or three" is
   something you can see.

## What the numbers are not

- **Not a type.** Five axes with five values are 3,125 combinations. Collapsing
  them into a handful of labels (the brooding loner, the mean girl, the company
  man) throws away the only thing the model was for.
- **Not a licence to narrate the score.** "He was high in openness" is a
  prohibition, not a shorthand. The card is for the writer; the reader gets the
  choice, the line of speech, or the action.
- **Not a fence.** The numbers inform the writing and never hem it in. A 2
  extraversion does not forbid the one scene where the character talks for two
  minutes. If a scene needs the person to act off the card, write the scene and
  note the shift.
- **Not fixed.** A card records where the person is now, and which axis is most
  likely to move under pressure. Emotional events move traits; write the move
  when the story causes it.
- **Not the character.** The dossier in the world is where the depth lives. The
  card is a delivery instrument for voice, and a card that tries to be a dossier
  is a card nobody reads at the table.

## The card

Fifteen seconds, read standing up. Anything longer does not get read before a
scene, and an unread card is the same as no card.

```
## Dr. Brent McCaslan
C5 O4 E2 A3 N4   ·  lean C  ·  facets O4 high / O6 low
- O 4 — reads the equipment before the people, asks what a thing does
- C 5 — arrives with the procedure already written, and follows it past the point it stops working
- E 2 — answers in the order asked, then stops talking
- A 3 — courteous by default, and it costs him nothing
- N 4 — his hands are the tell; he checks a thing twice
tell: what he does with his hands once he has decided something he has not said
evidence: "he is a man who reads the manual" — <file, printed heading>
```

- **The axis line** carries the scores in fixed order, O C E A N, so two cards can
  be compared at a glance.
- **lean** names the one axis doing the work for this person. It is a judgement,
  not arithmetic, and it is what the tally counts.
- **facets** names the two or three that disagree with the axis, with the
  direction.
- **in the room** is one short clause per axis, written as behaviour. This is the
  part that gets used during the scene.
- **tell** is the single observable that carries the person when you have no time
  to think.
- **evidence** is the printed fragment and where it came from.

## Variation, and how the tool enforces it

The lean axis is the thing that drifts. A run of characters who all lean on C, or
all lean on low A, is the failure the owner named, and it is invisible from
inside a single card. So the tool tallies the leans across the cast and flags it
when the last several characters share an axis, or when one axis is the lean for
more than half the cast.

The fix when it fires is not to invert the score. It is to go back to the printed
text and find the thing you skipped because it did not fit the person you had
already started writing.

```


# INVENTORY

```
adventurekit/runner.py
adventurekit/systems.py
adventurekit/enrich.py
adventurekit/tests/test_ir.py
adventurekit/tests/__init__.py
adventurekit/tests/__pycache__/test_ir.cpython-314-pytest-9.2.0.pyc
adventurekit/tests/__pycache__/test_pipeline.cpython-314-pytest-9.2.0.pyc
adventurekit/tests/__pycache__/test_ir.cpython-315.pyc
adventurekit/tests/__pycache__/test_ir.cpython-314.pyc
adventurekit/tests/__pycache__/test_ir.cpython-312-pytest-9.2.0.pyc
adventurekit/tests/__pycache__/test_pipeline.cpython-315.pyc
adventurekit/tests/__pycache__/test_pipeline.cpython-312-pytest-9.2.0.pyc
adventurekit/tests/__pycache__/test_pipeline.cpython-314.pyc
adventurekit/tests/__pycache__/__init__.cpython-314.pyc
adventurekit/tests/__pycache__/__init__.cpython-315.pyc
adventurekit/tests/__pycache__/__init__.cpython-312.pyc
adventurekit/tests/read-pack.mjs
adventurekit/tests/test_pipeline.py
adventurekit/render/__init__.py
adventurekit/render/__pycache__/base.cpython-314.pyc
adventurekit/render/__pycache__/base.cpython-315.pyc
adventurekit/render/__pycache__/base.cpython-312.pyc
adventurekit/render/__pycache__/foundry.cpython-312.pyc
adventurekit/render/__pycache__/cozyvtt.cpython-315.pyc
adventurekit/render/__pycache__/cozyvtt.cpython-314.pyc
adventurekit/render/__pycache__/foundry.cpython-315.pyc
adventurekit/render/__pycache__/foundry.cpython-314.pyc
adventurekit/render/__pycache__/cozyvtt.cpython-312.pyc
adventurekit/render/__pycache__/__init__.cpython-314.pyc
adventurekit/render/__pycache__/__init__.cpython-315.pyc
adventurekit/render/__pycache__/__init__.cpython-312.pyc
adventurekit/render/cozyvtt.py
adventurekit/render/foundry.py
adventurekit/render/base.py
adventurekit/render/pack-leveldb.mjs
adventurekit/__init__.py
adventurekit/llm.py
adventurekit/__pycache__/ir.cpython-315.pyc
adventurekit/__pycache__/ir.cpython-314.pyc
adventurekit/__pycache__/ir.cpython-312.pyc
---
     670 bot/skills/ttrpg-campaign-tools.md
     162 bot/skills/ttrpg-cozyvtt-bridge.md
     184 bot/skills/ttrpg-dialogue-craft.md
     257 bot/skills/ttrpg-foundry-bridge.md
     347 bot/skills/ttrpg-narrator.md
     104 bot/skills/ttrpg-owner-directives.md
     159 bot/skills/ttrpg-prep.md
     219 bot/skills/ttrpg-prohibitions.md
     211 bot/skills/ttrpg-screen-ops.md
     156 bot/skills/ttrpg-voice-directive.md
     175 bot/skills/ttrpg-vtt-table.md
    7483 total
```


# CAMPAIGN SHAPE (names and sizes only)

```
README.md
_inbox
active
delta-green-convergence
dying_earth
eberron
extremophilia
extremophilia2
test-cozyvtt-campaign
4.0K	campaigns/README.md
  0B	campaigns/_inbox
4.0K	campaigns/active
100K	campaigns/delta-green-convergence
172M	campaigns/dying_earth
6.1M	campaigns/eberron
300K	campaigns/extremophilia
5.6M	campaigns/extremophilia2
 48K	campaigns/test-cozyvtt-campaign
```
