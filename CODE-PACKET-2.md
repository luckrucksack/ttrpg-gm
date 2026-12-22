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
