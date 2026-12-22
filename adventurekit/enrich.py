"""adventurekit.enrich — stage 2: what can be derived once the IR exists.

Today that is four things, and all four come from the printed text rather than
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
* **Clock mentions.** A keyword scan over the printed clue text that lists
  clues carrying a time of day or a deadline word.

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
    clock_mentions: list[dict] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    #: The people whose card was refused or never came back. Named here so a run
    #: can tell "everyone in the book has a card" from "the file is short".
    failed_cards: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "cards": [c.to_dict() for c in self.cards],
            "cast_index": self.cast_index,
            "scene_graph": self.scene_graph,
            "clock_mentions": self.clock_mentions,
            "problems": self.problems,
            "failed_cards": self.failed_cards,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Enrichment":
        return cls(
            cards=[VoiceCard.from_dict(c) for c in data.get("cards") or ()],
            cast_index=list(data.get("cast_index") or ()),
            scene_graph=list(data.get("scene_graph") or ()),
            clock_mentions=list(data.get("clock_mentions") or ()),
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


def clock_mentions(adventure: ir.Adventure) -> list[dict]:
    """A keyword scan over the printed clue text.

    Lists the clues that carry a time of day or a deadline word, paired with
    their scene name. It cannot know what those mentions mean or whether the
    module carries a schedule.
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
        clock_mentions=clock_mentions(adventure),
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
