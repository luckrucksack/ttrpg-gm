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
            # pack-documents.json; the pack is not written, so `module.json` must
            # not declare one (a declared pack with no directory behind it shows
            # up in Foundry's own pack list as a broken pack), and the failure is
            # named in the gap manifest and the warnings a person reads.
            complete = False
            documents = sum(len(v) for v in built.document.values() if isinstance(v, list))
            manifest.pop("packs", None)
            (out_dir / "module.json").write_text(
                json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
            )
            gaps.append(
                ir.Gap(
                    what=f"the compendium pack ({documents} documents, unbuilt)",
                    where=f"packs/{module_id}",
                    reason=(
                        f"{reason}. The documents are in pack-documents.json; re-render once "
                        "Foundry's classic-level is reachable, or point FOUNDRY_CLASSIC_LEVEL at it"
                    ),
                    severity="manual",
                )
            )
            warnings.append(f"compendium pack not written: {reason}")

        self._write_manifest_md(out_dir, adventure, enrichment, built, manifest, gaps, warnings, verified)

        files = ["module.json", "MANIFEST.md", "pack-documents.json"]
        if complete:
            files.append(f"packs/{module_id}")
        return RenderResult(
            backend=self.name,
            path=out_dir,
            files=files,
            gaps=gaps,
            warnings=warnings,
            complete=complete,
            next_step=(
                f"copy {out_dir} into Foundry's Data/modules/{module_id}, restart the world, "
                "then Modules > Install/Import Adventure > this module's pack"
                if complete else
                f"this module has no pack: {reason}. Fix that and re-render before installing it"
            ),
        )

    @staticmethod
    def _manifest(
        adventure: ir.Adventure,
        profile: systems.SystemProfile,
        module_id: str,
        version: str,
        built: PackDocuments,
    ) -> dict[str, Any]:
        manifest: dict[str, Any] = {
            "id": module_id,
            "title": adventure.title,
            "description": adventure.summary or adventure.description or adventure.title,
            "version": version,
            "compatibility": {"minimum": "12", "verified": "14"},
            "authors": [{"name": name} for name in (adventure.authors or ("Generated by adventurekit",))],
            "license": "See the source adventure's own licence; this module is a conversion.",
            "readme": "MANIFEST.md",
            "packs": [
                {
                    "name": module_id,
                    "label": adventure.title,
                    "path": f"packs/{module_id}",
                    "type": "Adventure",
                    "ownership": {"PLAYER": "OBSERVER", "ASSISTANT": "OWNER"},
                }
            ],
            "flags": {"adventurekit": {"generated": True, "source": adventure.source.path
                                       if adventure.source else None}},
        }
        if adventure.publisher:
            manifest["description"] = f"{adventure.summary or adventure.title} ({adventure.publisher})"
        if profile.foundry_system:
            manifest["relationships"] = {
                "systems": [
                    {
                        "id": profile.foundry_system,
                        "type": "system",
                        "compatibility": {"minimum": "1.5.0", "verified": "2.0.1"},
                    }
                ]
            }
        return manifest

    @staticmethod
    def _write_manifest_md(
        out_dir: Path,
        adventure: ir.Adventure,
        enrichment: Enrichment | None,
        built: PackDocuments,
        manifest: dict[str, Any],
        gaps: list[ir.Gap],
        warnings: list[str],
        verified: str,
    ) -> None:
        counts = adventure.counts()
        lines = [
            f"# {adventure.title} — conversion manifest",
            "",
            f"Generated by adventurekit from {adventure.source.path if adventure.source else 'an unnamed source'}"
            + (f" (sha256 {adventure.source.sha256[:12]}…, {adventure.source.pages} pages)"
               if adventure.source else ""),
            "",
            "## What is in the pack",
            "",
        ]
        for name, count in counts.items():
            lines.append(f"- {name}: {count}")
        lines.append(f"- module id: {manifest['id']}, version {manifest['version']}")
        lines.append(f"- pack verification: {verified}")
        if enrichment and enrichment.cards:
            lines.append(f"- voice cards: {len(enrichment.cards)}")
        lines += ["", "## Provenance", "",
                  "Every record in the pack carries the printed page and heading it came from, under",
                  "`flags.adventurekit.provenance`. Nothing in this module was invented: the stat blocks",
                  "are the printed text verbatim, and the numbers placed on an actor are the ones the",
                  "block printed.", ""]
        lines += ["## What a PDF cannot give you", "",
                  "These are recorded rather than filled in. Each one is a job for a person, and the",
                  "list is the whole of what is missing.", ""]
        if gaps:
            for gap in gaps:
                lines.append(f"- **{gap.what}** ({gap.severity}) — {gap.reason}")
                if gap.where:
                    lines.append(f"  - from {gap.where}")
        else:
            lines.append("- nothing recorded as missing")
        if warnings:
            lines += ["", "## Worth a look", ""]
            for warning in warnings:
                lines.append(f"- {warning}")
        lines += ["", "## How to install", "",
                  f"1. Copy this directory to Foundry's `Data/modules/{manifest['id']}`.",
                  "2. Restart the world, or reload with F5.",
                  "3. In Foundry, open Compendium Packs, right-click the adventure pack, and choose",
                  "   Import All Content. Foundry's own importer creates the folders, scenes, journals,",
                  "   actors, items and tables in the world.",
                  "4. The GM-only journal “Voice Cards - Big Five (GM)” arrives with the pack; the cards",
                  "   are also mirrored onto the actors by `scripts/voice-cards.py push` once the pack is",
                  "   imported.", ""]
        (out_dir / "MANIFEST.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def install(module_dir: Path, data_dir: Path, *, dry_run: bool = False) -> Path:
    """Copy a rendered module into Foundry's Data/modules directory.

    Kept as a separate, explicit step: writing into Foundry's data tree is the
    one action in this pipeline that touches the live table, so it is never
    something a conversion does on its own.
    """
    module_dir = Path(module_dir).resolve()
    if not (module_dir / "module.json").exists():
        raise FileNotFoundError(f"{module_dir} has no module.json; render it first")
    module_id = json.loads((module_dir / "module.json").read_text(encoding="utf-8"))["id"]
    target = Path(data_dir).expanduser() / "modules" / module_id
    if dry_run:
        return target
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(module_dir, target)
    return target
