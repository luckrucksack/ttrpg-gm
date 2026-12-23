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
from dataclasses import dataclass, field, fields, is_dataclass, replace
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
                "title": self.title if self.title.strip() else None,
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
            title=data.get("title") or "",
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


def _is_empty(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return not value.strip()
    if isinstance(value, (tuple, list, dict)):
        return len(value) == 0
    if isinstance(value, StatBlock):
        return _is_empty(value.text) and _is_empty(value.fields)
    if isinstance(value, MapRef):
        return _is_empty(value.name) and all(
            _is_empty(getattr(value, name)) for name in ("image", "width", "height", "grid", "note")
        )
    return False


def _merge_provenance(earlier: Provenance, later: Provenance) -> Provenance:
    """Fill the earlier location's gaps from the later one.

    A printed location outranks an inferred one whichever has the page number, and
    nothing a record already carries is dropped: the earlier pages, heading and
    quote stand, and the later fills only what is missing.
    """
    kind = PRINTED if PRINTED in (earlier.kind, later.kind) else later.kind
    return Provenance(
        pages=earlier.pages or later.pages,
        heading=earlier.heading or later.heading,
        quote=earlier.quote or later.quote,
        kind=kind,
    )


def _sequence_item_key(item: Any) -> Any:
    """What makes two items in a sequence the same item.

    A roll table's row is where it starts as well as what it says: two rows that
    both say "nothing happens" from different numbers are two rows, and keying them
    on text alone would silently merge one away, while a reprinted row whose range
    was corrected still starts where it started and refines in place. An item with
    no key of its own is never merged with anything, which is the safe answer for a
    value nobody has identified.
    """
    if isinstance(item, TableEntry):
        return (TableEntry, item.text, item.min)
    if isinstance(item, JournalPage):
        return (JournalPage, item.name)
    if is_dataclass(item) and not isinstance(item, type):
        for attr in ("id", "name"):
            if hasattr(item, attr):
                return (type(item), getattr(item, attr))
    try:
        hash(item)
    except TypeError:
        return None
    return item


def _merge_sequence(earlier: tuple[Any, ...] | list[Any], later: tuple[Any, ...] | list[Any]) -> list[Any]:
    result: list[Any] = []
    index: dict[Any, int] = {}
    for item in (*earlier, *later):
        key = _sequence_item_key(item)
        if key is not None and key in index:
            result[index[key]] = item
        else:
            if key is not None:
                index[key] = len(result)
            result.append(item)
    return result


def _merge_value(earlier: Any, later: Any) -> Any:
    if isinstance(earlier, Provenance) and isinstance(later, Provenance):
        return _merge_provenance(earlier, later)
    if _is_empty(later):
        return earlier
    if _is_empty(earlier):
        return later
    if is_dataclass(earlier) and not isinstance(earlier, type) and type(earlier) is type(later):
        return _merge_record(earlier, later)
    if isinstance(earlier, dict) and isinstance(later, dict):
        merged = dict(earlier)
        for key, value in later.items():
            merged[key] = _merge_value(merged[key], value) if key in merged else value
        return merged
    if isinstance(earlier, (tuple, list)) and isinstance(later, (tuple, list)):
        return type(earlier)(_merge_sequence(earlier, later))
    return later


def _merge_record(earlier: Any, later: Any) -> Any:
    if isinstance(earlier, Provenance) and isinstance(later, Provenance):
        return _merge_provenance(earlier, later)
    updates = {
        f.name: _merge_value(getattr(earlier, f.name), getattr(later, f.name))
        for f in fields(earlier)
        if f.name != "id"
    }
    return replace(earlier, **updates)


def merge(base: Adventure, extra: Adventure) -> Adventure:
    """Fold a second extraction into the first, merging collisions field-wise.

    Used when a long source is extracted chunk by chunk in reading order. A
    populated field never loses to an empty value (None, blank string, empty
    container, or empty StatBlock/MapRef). Where both records populate a scalar,
    the later value wins. Sequence fields become order-preserving unions, nested
    records merge recursively, and Provenance keeps the earlier value unless the
    later has pages where the earlier has none or is printed where the earlier
    is inferred. For the adventure title, the base title wins when non-blank
    (judged on `.strip()`); otherwise the extra title is used. After merging,
    NPC.scenes is populated from the merged scenes for NPC ids that exist.
    """
    #: Keyed by collection and id, so a record is never replaced by a record of
    #: a different type. Two records sharing an id in different collections are
    #: both kept; `Adventure.validate` flags the collision.
    by_id: dict[tuple[str, str], tuple[str, Any]] = {}
    for source in (base, extra):
        for name in COLLECTIONS:
            for record in getattr(source, name):
                key = (name, record.id)
                existing = by_id.get(key)
                if existing is not None and type(existing[1]) is type(record):
                    by_id[key] = (name, _merge_record(existing[1], record))
                else:
                    by_id[key] = (name, record)

    out = Adventure(
        title=base.title if base.title.strip() else extra.title,
        system=base.system if base.system != "generic" else extra.system,
        slug=base.slug or extra.slug,
        summary=base.summary if (base.summary or "").strip() else extra.summary,
        description=base.description if (base.description or "").strip() else extra.description,
        authors=tuple(_merge_sequence(base.authors, extra.authors)),
        publisher=base.publisher if (base.publisher or "").strip() else extra.publisher,
        source=base.source or extra.source,
    )
    for name, record in by_id.values():
        getattr(out, name).append(record)

    out.chapters.sort(key=lambda c: c.sort)
    out.scenes.sort(key=lambda s: (s.chapter or "", s.name))
    out.journals.sort(key=lambda j: (j.chapter or "", j.name))
    out.npcs.sort(key=lambda n: n.name)

    npc_ids = {n.id for n in out.npcs}
    scenes_by_npc: dict[str, list[str]] = {}
    for scene in out.scenes:
        for npc_id in scene.npcs:
            if npc_id in npc_ids:
                scenes_by_npc.setdefault(npc_id, []).append(scene.id)
    out.npcs = [
        replace(npc, scenes=tuple(_merge_sequence(npc.scenes, scenes_by_npc[npc.id])))
        if npc.id in scenes_by_npc
        else npc
        for npc in out.npcs
    ]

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
