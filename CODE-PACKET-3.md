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
