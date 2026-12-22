"""adventurekit.extract — stage 1b: page-addressed text to the adventure IR.

The source is cut into page chunks, each chunk is extracted on its own, and the
chunk results are merged in reading order. Chunking is what makes a 300-page
book work at all: the old pipeline truncated anything past 60,000 characters and
left a note in the text, which silently lost the back half of every long
adventure.

Two properties matter as much as the extraction itself:

* **Resumable.** Each chunk writes `extract/chunk-NNN.json` before the next one
  starts. A failure at chunk 9 of 12 costs chunk 9, not the run. Re-running skips
  chunks whose artifact is already on disk and whose source hash matches.
* **Provenanced.** Each chunk is told which printed pages it holds, and is
  required to cite them. The IR's `Provenance.pages` therefore survives all the
  way to the renderer.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

from . import ir, llm, systems

#: How many times one chunk is asked for before it counts as a hole. A model that
#: returns unparseable JSON usually returns parseable JSON on the second ask, and
#: the third catches the rest. Past that, the chunk is reported, never dropped.
CHUNK_ATTEMPTS = 3
#: A chunk this long that yields no records at all is a failed extraction, not an
#: empty section of the book. Short chunks (a title page, a full-page plate) are
#: allowed to carry nothing.
SUBSTANTIAL_CHARS = 200

#: Target characters per chunk. Small enough that a chunk plus its prompt fits a
#: long-context model with room to answer; large enough that a chapter is not
#: split mid-stat-block in the common case.
CHUNK_CHARS = 24_000
#: A chunk never exceeds this, even when a single page is enormous.
CHUNK_CEILING = 60_000

SYSTEM_PROMPT = """You are the ingestion stage of a tabletop adventure pipeline. You read a \
section of a published adventure and return one JSON object describing what is printed in it.

The output is machine-read by a renderer that builds a virtual tabletop module. Accuracy is \
the only thing that matters. The rules below are not style advice.

WHAT TO RETURN

{
  "title": "<the adventure's title, if this section prints it>",
  "authors": ["<printed author or designer names>"],
  "publisher": "<printed publisher>",
  "summary": "<two or three sentences of what the adventure is, only if this section says>",
  "chapters": [{"name": "...", "kind": "chapter|act|area", "sort": 0, "provenance": P}],
  "scenes": [{"name": "...", "chapter": "<chapter name or null>", "kind": "location|map|encounter|set-piece",
              "summary": "...", "read_aloud": "<boxed or italic read-aloud text, verbatim, if printed>",
              "npcs": ["<npc name>"], "clues": ["<clue, one line>"],
              "map": {"name": "...", "note": "<what the map shows>", "width": null, "height": null, "grid": null},
              "provenance": P}],
  "journals": [{"name": "...", "chapter": "<chapter name or null>", "ownership": "gm|all",
                "pages": [{"name": "<page or section title>", "content": "<markdown>", "type": "text", "sort": 0,
                           "provenance": P}],
                "provenance": P}],
  "npcs": [{"name": "...", "role": "<what they are>", "description": "<what the text prints about them>",
            "motivation": "<what they want, only if printed>",
            "statblock": {"system": "{system_id}", "text": "<the stat block verbatim>",
                          "fields": {"<printed stat name>": "<printed value>"}, "provenance": P},
            "scenes": ["<scene name>"], "provenance": P}],
  "items": [{"name": "...", "type": "<system item type>", "description": "...", "provenance": P}],
  "tables": [{"name": "...", "formula": "1d20", "description": "...",
              "entries": [{"min": 1, "max": 4, "text": "..."}], "provenance": P}],
  "handouts": [{"name": "...", "kind": "text|image|document", "body": "<player-facing text, verbatim>",
                "ownership": "all", "provenance": P}],
  "gaps": [{"what": "<something this section refers to but does not print>", "where": "<where it was referenced>",
            "reason": "<what is missing>", "severity": "missing|partial|manual"}]
}

P is a provenance object: {"pages": [<printed page numbers this came from>], "heading": "<the printed
heading it sits under>", "quote": "<a short verbatim fragment that justifies it>"}.

THE RULES

1. **Do not invent.** If the text does not say it, the key is absent. No placeholder prose, no
   plausible name, no guessed number, no summary of a stat block that is not printed.
2. **Copy printed numbers exactly.** Do not convert, normalise, round, or re-scale anything. If a
   block prints 45% it is 45, not 0.45.
3. **`statblock.text` is verbatim.** It is the authority; `fields` is only the numbers lifted out of
   it. If a section prints no block for a person, omit `statblock` entirely.
4. **Prose is preserved, not rewritten.** Journal `content` and `read_aloud` are the adventure's own
   words. Do not improve them, do not shorten them, do not add narration.
5. **Every record carries provenance.** The page numbers are the ones this section covers, given
   below. A record with no page and no heading is a record you could not place; do not emit it.
6. **Names are the join key.** A scene lists `npcs` by the same `name` the npc record uses, and an
   npc lists `scenes` by the same `name` the scene record uses. Spelling must match exactly.
7. **Split by the adventure's own divisions.** Chapters are the printed chapters, acts or area
   groups. Scenes are the places, encounters and set pieces. Do not merge two printed sections into
   one record, and do not split one printed section into two.
8. **Record gaps, do not fill them.** A map mentioned but not present, a stat block referenced but
   printed elsewhere, art the PDF ships as a picture: each is a `gaps` entry with its severity.
9. **Return JSON only.** No commentary outside the object.
"""


@dataclass(frozen=True)
class Chunk:
    index: int
    pages: tuple[int | None, ...]
    text: str

    @property
    def label(self) -> str:
        nums = [p for p in self.pages if p is not None]
        if not nums:
            return f"chunk {self.index} (no page numbers)"
        return f"chunk {self.index}, printed pages {nums[0]}-{nums[-1]}"

    def page_note(self) -> str:
        nums = [p for p in self.pages if p is not None]
        if not nums:
            return "This section has no printed page numbers; cite headings instead of pages."
        return f"Printed page numbers covered by this section: {', '.join(str(n) for n in nums)}."


def chunk_pages(pages, target: int = CHUNK_CHARS, ceiling: int = CHUNK_CEILING) -> list[Chunk]:
    """Group pages into chunks, never splitting a page."""
    chunks: list[Chunk] = []
    current: list = []
    size = 0
    for page in pages:
        length = len(page.text)
        if current and (size + length > target or size + length > ceiling):
            chunks.append(_make(len(chunks), current))
            current, size = [], 0
        current.append(page)
        size += length
    if current:
        chunks.append(_make(len(chunks), current))
    return chunks


def _make(index: int, pages) -> Chunk:
    text = "\n\n".join(
        (f"[page {p.number}]\n{p.text}" if p.number is not None else p.text) for p in pages
    )
    return Chunk(index=index, pages=tuple(p.number for p in pages), text=text)


def _provenance_of(data: dict, chunk: Chunk) -> ir.Provenance:
    raw = data.get("provenance") or {}
    pages = raw.get("pages")
    if not pages:
        pages = [p for p in chunk.pages if p is not None] or None
    return ir.Provenance(
        pages=tuple(int(p) for p in (pages or ()) if str(p).strip().isdigit()),
        heading=raw.get("heading"),
        quote=raw.get("quote"),
        kind=raw.get("kind", ir.PRINTED),
    )


def _key(name: str) -> str:
    return ir.slugify(name or "unnamed")


def to_adventure(data: dict, chunk: Chunk, system: str) -> ir.Adventure:
    """Turn one chunk's JSON into a partial Adventure.

    Ids are derived from the printed name, so the same person mentioned in two
    chunks collapses to one record at merge time instead of arriving twice, and
    a reference that arrives before its definition resolves to the same id the
    definition will produce.
    """
    adventure = ir.Adventure(
        title=(data.get("title") or "").strip() or "Untitled adventure",
        system=system,
    )
    adventure.authors = tuple(a for a in (data.get("authors") or []) if a)
    if data.get("publisher"):
        adventure.publisher = data["publisher"]
    if data.get("summary"):
        adventure.summary = data["summary"]

    chapter_by_name: dict[str, str] = {}
    for sort, raw in enumerate(data.get("chapters") or []):
        name = (raw.get("name") or "").strip()
        if not name:
            continue
        cid = ir.new_id(f"chapter:{_key(name)}")
        chapter_by_name[_key(name)] = cid
        adventure.chapters.append(
            ir.Chapter(
                id=cid,
                name=name,
                sort=int(raw.get("sort", sort)),
                kind=raw.get("kind", "chapter"),
                provenance=_provenance_of(raw, chunk),
            )
        )

    def chapter_id(name: str | None) -> str | None:
        if not name:
            return None
        return chapter_by_name.get(_key(name))

    npc_by_name: dict[str, str] = {}
    for raw in data.get("npcs") or []:
        name = (raw.get("name") or "").strip()
        if not name:
            continue
        nid = ir.new_id(f"npc:{_key(name)}")
        npc_by_name[_key(name)] = nid
        block = raw.get("statblock")
        statblock = None
        if block and (block.get("text") or "").strip():
            statblock = ir.StatBlock(
                system=block.get("system") or system,
                text=block["text"].strip(),
                fields={k: v for k, v in (block.get("fields") or {}).items() if v not in (None, "")},
                provenance=_provenance_of(block, chunk),
            )
        adventure.npcs.append(
            ir.NPC(
                id=nid,
                name=name,
                role=raw.get("role"),
                description=raw.get("description"),
                motivation=raw.get("motivation"),
                statblock=statblock,
                scenes=(),
                provenance=_provenance_of(raw, chunk),
            )
        )

    def npc_ref(name: str) -> str:
        return npc_by_name.get(_key(name)) or ir.new_id(f"npc:{_key(name)}")

    scene_by_name: dict[str, str] = {}
    for raw in data.get("scenes") or []:
        name = (raw.get("name") or "").strip()
        if not name:
            continue
        sid = ir.new_id(f"scene:{_key(name)}")
        scene_by_name[_key(name)] = sid
        mapref = None
        if raw.get("map"):
            mapref = ir.MapRef(
                name=raw["map"].get("name") or name,
                width=raw["map"].get("width"),
                height=raw["map"].get("height"),
                grid=raw["map"].get("grid"),
                note=raw["map"].get("note"),
                provenance=_provenance_of(raw["map"], chunk),
            )
        adventure.scenes.append(
            ir.Scene(
                id=sid,
                name=name,
                summary=raw.get("summary") or "",
                chapter=chapter_id(raw.get("chapter")),
                kind=raw.get("kind", "location"),
                read_aloud=raw.get("read_aloud"),
                npcs=tuple(npc_ref(n) for n in (raw.get("npcs") or [])),
                clues=tuple(c for c in (raw.get("clues") or []) if c),
                map=mapref,
                provenance=_provenance_of(raw, chunk),
            )
        )

    for raw in data.get("journals") or []:
        name = (raw.get("name") or "").strip()
        if not name:
            continue
        pages = tuple(
            ir.JournalPage(
                name=(p.get("name") or "Text").strip(),
                content=p.get("content") or "",
                type=p.get("type", "text"),
                sort=int(p.get("sort", i)),
                provenance=_provenance_of(p, chunk),
            )
            for i, p in enumerate(raw.get("pages") or [])
            if (p.get("content") or "").strip()
        )
        if not pages:
            continue
        adventure.journals.append(
            ir.JournalEntry(
                id=ir.new_id(f"journal:{_key(name)}"),
                name=name,
                pages=pages,
                chapter=chapter_id(raw.get("chapter")),
                ownership=raw.get("ownership", "gm"),
                provenance=_provenance_of(raw, chunk),
            )
        )

    for raw in data.get("items") or []:
        name = (raw.get("name") or "").strip()
        if not name:
            continue
        adventure.items.append(
            ir.Item(
                id=ir.new_id(f"item:{_key(name)}"),
                name=name,
                type=raw.get("type") or "gear",
                description=raw.get("description"),
                provenance=_provenance_of(raw, chunk),
            )
        )

    for raw in data.get("tables") or []:
        name = (raw.get("name") or "").strip()
        if not name:
            continue
        entries = tuple(
            ir.TableEntry(
                text=(e.get("text") or "").strip(),
                min=e.get("min"),
                max=e.get("max"),
                weight=e.get("weight"),
            )
            for e in (raw.get("entries") or [])
            if (e.get("text") or "").strip()
        )
        if not entries:
            continue
        adventure.tables.append(
            ir.RollTable(
                id=ir.new_id(f"table:{_key(name)}"),
                name=name,
                entries=entries,
                formula=raw.get("formula"),
                description=raw.get("description"),
                provenance=_provenance_of(raw, chunk),
            )
        )

    for raw in data.get("handouts") or []:
        name = (raw.get("name") or "").strip()
        if not name:
            continue
        adventure.handouts.append(
            ir.Handout(
                id=ir.new_id(f"handout:{_key(name)}"),
                name=name,
                kind=raw.get("kind", "text"),
                body=raw.get("body"),
                ownership=raw.get("ownership", "all"),
                provenance=_provenance_of(raw, chunk),
            )
        )

    for raw in data.get("gaps") or []:
        if not (raw.get("what") or "").strip():
            continue
        adventure.gaps.append(
            ir.Gap(
                what=raw["what"].strip(),
                where=raw.get("where", ""),
                reason=raw.get("reason", ""),
                severity=raw.get("severity", "missing"),
            )
        )

    return adventure


def extract_chunk(
    chunk: Chunk,
    system: str,
    completer: llm.Completer,
    *,
    title_hint: str | None = None,
) -> ir.Adventure:
    data = completer(_system_prompt(system), _user_prompt(chunk, system, title_hint))
    return to_adventure(data, chunk, systems.resolve(system).id)


def _extract_with_retries(
    chunk: Chunk,
    system: str,
    completer: llm.Completer,
    *,
    title_hint: str | None = None,
    progress=None,
) -> tuple[dict, str | None]:
    """Ask for one chunk up to `CHUNK_ATTEMPTS` times.

    Returns the parsed answer and `None`, or `{}` and the reason every attempt
    failed. The caller decides what a hole means; this function never decides
    that a failure is nothing worth mentioning, and it never returns an empty
    answer as though the model had said the chunk was empty.
    """
    last = "no attempt was made"
    for attempt in range(1, CHUNK_ATTEMPTS + 1):
        try:
            data = completer(_system_prompt(system), _user_prompt(chunk, system, title_hint))
        except llm.LlmError as err:
            last = str(err)
        else:
            if isinstance(data, dict):
                return data, None
            last = f"the answer was a JSON {type(data).__name__}, not an object"
        if attempt < CHUNK_ATTEMPTS and progress:
            progress(f"  {chunk.label}: attempt {attempt} failed ({last}); asking again")
    return {}, last


@dataclass
class ExtractReport:
    adventure: ir.Adventure
    chunks: int
    reused: int
    problems: list[str]
    #: The chunks that produced nothing, named. A run with any of these is not a
    #: finished extraction however clean the artifact looks, and every caller that
    #: can fail has to be able to see that from this object alone.
    failed: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.failed


def run(
    pages,
    out_dir: Path,
    system: str,
    completer: llm.Completer,
    *,
    title_hint: str | None = None,
    source_sha: str | None = None,
    force: bool = False,
    progress=None,
) -> ExtractReport:
    """Extract every chunk, reusing artifacts already on disk.

    The artifacts are the point: `extract/chunk-NNN.json` holds each chunk's raw
    answer, so a later change to merging, id derivation or the renderer does not
    cost another pass over the model.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    chunks = chunk_pages(pages)
    stamp = out_dir / "chunks.json"
    stamp.write_text(
        json.dumps(
            {
                "source_sha256": source_sha,
                "title_hint": title_hint,
                "count": len(chunks),
                "labels": [c.label for c in chunks],
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    adventure = ir.Adventure(title=title_hint or "Untitled adventure", system=systems.resolve(system).id)
    reused = 0
    problems: list[str] = []
    failed: list[str] = []

    for chunk in chunks:
        # Reuse is keyed on the text this chunk actually read, which is what the
        # artifacts always claimed to record. Keying it on the file instead left two
        # bad options: redo the whole book after any repair, or reuse an extraction of
        # text that is no longer there. An OCR pass over a scanned book improves some
        # pages and leaves the rest exactly as they were, and only the text can tell
        # those apart.
        text_sha = hashlib.sha256(chunk.text.encode("utf-8")).hexdigest()
        artifact = out_dir / f"chunk-{chunk.index:03d}.json"
        data = None
        from_artifact = False
        if artifact.exists() and not force:
            try:
                data = json.loads(artifact.read_text(encoding="utf-8"))
            except json.JSONDecodeError as err:
                problems.append(f"{artifact.name}: unreadable ({err}); re-extracting")
                data = None
            if data is not None and data.get("text_sha256") not in (None, text_sha):
                problems.append(f"{artifact.name}: extracted from different text; re-extracting")
                data = None
            if data is not None and data.get("source_sha256") not in (None, source_sha):
                problems.append(f"{artifact.name}: extracted from a different source; re-extracting")
                data = None
            from_artifact = data is not None

        if data is None:
            if progress:
                progress(f"  {chunk.label}: extracting")
            data, error = _extract_with_retries(
                chunk, system, completer, title_hint=title_hint, progress=progress
            )
            if error is not None:
                failed.append(chunk.label)
                problems.append(f"{chunk.label}: {error}")
                adventure.gaps.append(
                    ir.Gap(
                        what=f"everything printed on {chunk.label}",
                        where=chunk.label,
                        reason=f"no usable extraction after {CHUNK_ATTEMPTS} attempts: {error}",
                        severity="manual",
                    )
                )
                continue
            data["source_sha256"] = source_sha
            data["text_sha256"] = text_sha
            artifact.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        elif progress:
            progress(f"  {chunk.label}: reused")

        partial = to_adventure(data, chunk, adventure.system)
        partial.gaps.extend(ir.Gap.from_dict(g) for g in data.get("gaps_from_merge") or [])
        if not any(partial.counts().values()):
            if len(chunk.text.strip()) >= SUBSTANTIAL_CHARS:
                # JSON that parses and describes nothing is the failure that hides:
                # the module comes out empty and every stage still reports success.
                failed.append(chunk.label)
                problems.append(
                    f"{chunk.label}: no records at all from {len(chunk.text)} characters"
                )
                adventure.gaps.append(
                    ir.Gap(
                        what=f"everything printed on {chunk.label}",
                        where=chunk.label,
                        reason=(
                            "the model returned JSON with no chapters, scenes, people, items or "
                            "tables in it"
                        ),
                        severity="manual",
                    )
                )
                continue
        adventure = ir.merge(adventure, partial)
        if from_artifact:
            reused += 1

    if adventure.title in ("", "Untitled adventure") and title_hint:
        adventure.title = title_hint

    problems.extend(adventure.validate())
    return ExtractReport(
        adventure=adventure,
        chunks=len(chunks),
        reused=reused,
        problems=problems,
        failed=failed,
    )


def _system_prompt(system: str) -> str:
    # Plain substitution, not %-formatting: the prompt prints a literal "45%".
    return SYSTEM_PROMPT.replace("{system_id}", systems.resolve(system).id)


def _user_prompt(chunk: Chunk, system: str, title_hint: str | None) -> str:
    profile = systems.resolve(system)
    return "\n".join(
        [
            profile.prompt_block(),
            f"Adventure title, if known from the source's own metadata: {title_hint or 'unknown'}",
            chunk.page_note(),
            f"This is {chunk.label}.",
            "",
            "--- SOURCE SECTION BEGINS ---",
            chunk.text,
            "--- SOURCE SECTION ENDS ---",
            "",
            "Return the JSON object now.",
        ]
    )


def load_ir(path: Path) -> ir.Adventure:
    return ir.load(path)


def save_ir(adventure: ir.Adventure, path: Path) -> None:
    ir.save(adventure, path)
