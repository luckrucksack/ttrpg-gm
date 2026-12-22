#!/usr/bin/env python3
"""voice-cards.py — put the Big Five voice cards in front of the writer.

The cards live in a campaign's `npc-voices.md`, one `##` section per character,
each opening with an axis line:

    `O3 C5 E2 A2 N3` · lean C · facets C5 high, A2 low
    actor: 2ucNWdPeVynYFo7U
    - O 3 — what the score looks like in a room
    ...
    tell: the one observable that carries the person
    evidence: "<printed fragment>" — <file, printed heading>

Subcommands:

    list                       every card, one line each
    stage NAME [NAME ...]      the full card for whoever is on stage, and log it
    validate                   missing axis, bad score, missing evidence, ...
    tally                      which axes the cast leans on, and whether the
                               last several characters share one
    axes                       the five axes and their facets
    push [--dry-run]           mirror the cards into Foundry (actor flags plus a
                               GM-only journal) and read them back
    verify                     diff the Foundry copy against this file

`--cards PATH` overrides the file. The default is the only
`campaigns/*/npc-voices.md` under the repo, so a second campaign is found
without a flag as soon as it has one.

Exit codes: 0 fine, 1 validation or drift found, 2 usage.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
AXES = "OCEAN"
AXIS_NAMES = {
    "O": "Openness",
    "C": "Conscientiousness",
    "E": "Extraversion",
    "A": "Agreeableness",
    "N": "Neuroticism",
}
FACETS = {
    "O": ["Imagination", "Artistic Interests", "Emotionality", "Adventurousness", "Intellect", "Liberalism"],
    "C": ["Self-Efficacy", "Orderliness", "Dutifulness", "Achievement-Striving", "Self-Discipline", "Cautiousness"],
    "E": ["Friendliness", "Gregariousness", "Assertiveness", "Activity Level", "Excitement-Seeking", "Cheerfulness"],
    "A": ["Trust", "Morality", "Altruism", "Cooperation", "Modesty", "Sympathy"],
    "N": ["Anxiety", "Anger", "Depression", "Self-Consciousness", "Immoderation", "Vulnerability"],
}
# How many characters back the "you are leaning on one axis" check looks.
RUN = 4

AXIS_LINE = re.compile(
    r"`O(?P<o>[1-5])\s+C(?P<c>[1-5])\s+E(?P<e>[1-5])\s+A(?P<a>[1-5])\s+N(?P<n>[1-5])`"
    r"\s*·\s*lean\s+(?P<lean>[OCEAN])\s*·\s*facets\s+(?P<facets>.+?)\s*$"
)
ROOM_LINE = re.compile(r"^-\s*(?P<axis>[OCEAN])\s*(?P<score>[1-5])\s*[—–-]\s*(?P<text>.+)$")
ACTOR_LINE = re.compile(r"^actor:\s*(?P<actor>[A-Za-z0-9]{16})(?:\s*\(.*\))?\s*$")
TELL_LINE = re.compile(r"^tell:\s*(?P<tell>.+)$")
EVIDENCE_LINE = re.compile(r"^evidence:\s*(?P<evidence>.+)$")
HEADING = re.compile(r"^##\s+(?P<name>.+?)\s*$")
DELIVERY = re.compile(r"^-\s+\*\*(?P<key>[^:*]+):?\*\*\s*(?P<text>.*)$")
FOUNDRY_ID = re.compile(r"^[A-Za-z0-9]{16}$")
JSON_BLOCK = re.compile(r"```json\s*(?P<body>.*?)```", re.S)


@dataclass
class Card:
    name: str
    axes: dict[str, int] = field(default_factory=dict)
    lean: str | None = None
    facets: str = ""
    actor: str | None = None
    room: dict[str, str] = field(default_factory=dict)
    tell: str = ""
    evidence: str = ""
    delivery: dict[str, str] = field(default_factory=dict)
    prose: list[str] = field(default_factory=list)
    line: int = 0
    raw: list[str] = field(default_factory=list)

    @property
    def axis_line(self) -> str:
        return " ".join(f"{a}{self.axes[a]}" for a in AXES if a in self.axes)


def default_cards_path() -> Path | None:
    """The campaign card file, when there is only one obvious candidate.

    Several campaigns can each carry an `npc-voices.md`, so pick the one most
    recently written and say so on stderr. Pass `--cards` to be explicit.
    """
    found = sorted(REPO.glob("campaigns/*/npc-voices.md"))
    if not found:
        return None
    if len(found) > 1:
        found.sort(key=lambda p: p.stat().st_mtime, reverse=True)
        others = ", ".join(str(p.relative_to(REPO)) for p in found[1:])
        print(f"cards: {found[0].relative_to(REPO)} (newest; also present: {others})", file=sys.stderr)
    return found[0]


def load(path: Path) -> tuple[list[Card], list[str]]:
    """Parse the card file. Returns the cards and the file's preamble lines."""
    text = path.read_text(encoding="utf-8")
    cards: list[Card] = []
    preamble: list[str] = []
    current: Card | None = None

    for lineno, line in enumerate(text.splitlines(), start=1):
        heading = HEADING.match(line)
        if heading:
            name = heading.group("name")
            if name.lower().startswith(("the agents", "the cast")):
                current = None
                continue
            current = Card(name=name, line=lineno)
            cards.append(current)
            continue
        if current is None:
            preamble.append(line)
            continue

        current.raw.append(line)
        stripped = line.strip()
        if not stripped:
            continue
        axis = AXIS_LINE.match(stripped)
        if axis and not current.axes:
            current.axes = {k: int(axis.group(k.lower())) for k in AXES}
            current.lean = axis.group("lean")
            current.facets = axis.group("facets")
            continue
        actor = ACTOR_LINE.match(stripped)
        if actor and current.actor is None:
            current.actor = actor.group("actor")
            continue
        tell = TELL_LINE.match(stripped)
        if tell and not current.tell:
            current.tell = tell.group("tell")
            continue
        evidence = EVIDENCE_LINE.match(stripped)
        if evidence and not current.evidence:
            current.evidence = evidence.group("evidence")
            continue
        room = ROOM_LINE.match(stripped)
        if room:
            current.room[room.group("axis")] = room.group("text")
            continue
        delivery = DELIVERY.match(stripped)
        if delivery:
            current.delivery[delivery.group("key").strip()] = delivery.group("text").strip()
            continue
        current.prose.append(stripped)

    return cards, preamble


def validate(cards: list[Card]) -> list[str]:
    problems: list[str] = []
    seen: dict[str, int] = {}
    for card in cards:
        where = f"{card.name} (line {card.line})"
        if card.name in seen:
            problems.append(f"{where}: duplicate name, first at line {seen[card.name]}")
        seen[card.name] = card.line

        if not card.axes:
            problems.append(f"{where}: no axis line — five scores in the form `O3 C5 E2 A2 N3`")
        else:
            missing = [a for a in AXES if a not in card.axes]
            if missing:
                problems.append(f"{where}: axis line is missing {' '.join(missing)}")
            for axis, score in card.axes.items():
                if not 1 <= score <= 5:
                    problems.append(f"{where}: {axis}{score} is outside 1-5")
            extra = [a for a in card.room if a not in card.axes]
            if extra:
                problems.append(f"{where}: room line for {' '.join(extra)} with no score on the axis line")
            # A flat card is not an error, but a card of five 3s says nothing.
            if card.axes and all(v == 3 for v in card.axes.values()):
                problems.append(f"{where}: all five axes are 3 — the card cannot tell the writer anything")

        if not card.lean:
            problems.append(f"{where}: no `lean` on the axis line")
        elif card.lean not in AXES:
            problems.append(f"{where}: lean {card.lean!r} is not one of O C E A N")

        if not card.facets:
            problems.append(f"{where}: no facets named — the two or three that disagree with the axis")
        else:
            for letter in re.findall(r"\b([OCEAN])\d?", card.facets):
                if letter not in AXES:
                    problems.append(f"{where}: unknown facet axis {letter!r}")

        if not card.evidence:
            problems.append(f"{where}: no evidence line — a score with no evidence is a guess")
        elif '"' not in card.evidence and "'" not in card.evidence:
            problems.append(f"{where}: evidence line carries no quoted fragment from the printed text")

        if not card.tell:
            problems.append(f"{where}: no tell")

        for axis, score in card.axes.items():
            if axis not in card.room:
                problems.append(f"{where}: no room line for {axis}")

        if card.actor and not FOUNDRY_ID.match(card.actor):
            problems.append(f"{where}: actor {card.actor!r} is not a Foundry id")

    return problems


def tally(cards: list[Card], log_path: Path | None = None) -> tuple[dict[str, list[str]], list[str]]:
    """Axis leans across the cast, plus the flags that come out of them."""
    by_axis: dict[str, list[str]] = {a: [] for a in AXES}
    for card in cards:
        if card.lean in by_axis:
            by_axis[card.lean].append(card.name)

    flags: list[str] = []
    total = sum(len(v) for v in by_axis.values())
    if total:
        for axis in AXES:
            share = len(by_axis[axis]) / total
            if share > 0.5:
                flags.append(
                    f"{AXIS_NAMES[axis]} is the lean for {len(by_axis[axis])} of {total} "
                    f"characters ({share:.0%}). That is the axis you are writing, not the cast."
                )

    recent = recent_names(cards, log_path)
    if len(recent) >= RUN:
        window = recent[-RUN:]
        leans = []
        for name in window:
            card = next((c for c in cards if c.name == name), None)
            if card and card.lean:
                leans.append((name, card.lean))
        if len(leans) == RUN and len({lean for _, lean in leans}) == 1:
            axis = leans[0][1]
            flags.append(
                f"the last {RUN} characters on stage all lean on {AXIS_NAMES[axis]} "
                f"({', '.join(n for n, _ in leans)}). Go back to the printed text for the next one "
                f"and find what you skipped."
            )
    return by_axis, flags


def recent_names(cards: list[Card], log_path: Path | None) -> list[str]:
    """Most recent first-to-last, from the stage log when there is one."""
    if log_path and log_path.exists():
        names = []
        for lineno, line in enumerate(log_path.read_text(encoding="utf-8").splitlines(), 1):
            try:
                entry = json.loads(line)
            except json.JSONDecodeError as e:
                print(f"stage log line {lineno}: {e}", file=sys.stderr)
                continue
            for name in entry.get("staged", []):
                names.append(name)
        if names:
            return names
    return [c.name for c in cards]


def stage_log_path(cards_path: Path) -> Path:
    return cards_path.parent / "voice-card-stage-log.jsonl"


def log_staged(cards_path: Path, names: list[str]) -> None:
    from datetime import datetime, timezone

    path = stage_log_path(cards_path)
    entry = {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "staged": names}
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry) + "\n")


def render(card: Card) -> str:
    out = [f"## {card.name}"]
    if card.axes:
        out.append(f"   {card.axis_line}   lean {card.lean}   facets {card.facets}")
    if card.actor:
        out.append(f"   actor {card.actor}")
    out.append("")
    for axis in AXES:
        if axis in card.room:
            out.append(f"   {axis} {card.axes.get(axis, '?')} — {card.room[axis]}")
    out.append("")
    if card.tell:
        out.append(f"   tell: {card.tell}")
    if card.evidence:
        out.append(f"   evidence: {card.evidence}")
    for key, text in card.delivery.items():
        out.append(f"   {key}: {text}")
    for line in card.prose:
        out.append(f"   {line}")
    return "\n".join(out)


def find(cards: list[Card], needle: str) -> list[Card]:
    n = needle.strip().lower()
    exact = [c for c in cards if c.name.lower() == n]
    if exact:
        return exact
    return [c for c in cards if n in c.name.lower()]


def payload_for(cards: list[Card]) -> dict:
    out = {}
    for card in cards:
        out[card.name] = {
            "axes": card.axes,
            "lean": card.lean,
            "facets": card.facets,
            "actor": card.actor,
            "room": card.room,
            "tell": card.tell,
            "evidence": card.evidence,
            "delivery": card.delivery,
        }
    return out


JOURNAL_NAME = "Voice Cards - Big Five (GM)"
FLAG_SCOPE = "gm-voice-cards"


def foundry_push_js(cards: list[Card]) -> str:
    """The GM client runs this in the world. One writer, and it is Foundry.

    A card lands under the actor its `actor:` line names. Several printed
    people can share one archetype actor (the module ships one `The Infected`
    for Holsey, Christina and the role itself), so the flag holds a list of
    cards rather than one, and nothing is silently overwritten.
    """
    all_cards = payload_for(cards)
    grouped: dict[str, list[dict]] = {}
    for card in cards:
        if not card.actor:
            continue
        grouped.setdefault(card.actor, []).append(
            {"name": card.name, **all_cards[card.name]}
        )
    return (
        "(async () => {"
        f"const cards = {json.dumps(all_cards, ensure_ascii=False)};"
        f"const byActor = {json.dumps(grouped, ensure_ascii=False)};"
        f"const FLAG = {json.dumps(FLAG_SCOPE)};"
        f"const NAME = {json.dumps(JOURNAL_NAME)};"
        "const flagged = [];"
        "for (const [id, cards] of Object.entries(byActor)) {"
        "  const actor = game.actors.get(id);"
        "  if (!actor) { flagged.push([id, 'no such actor']); continue; }"
        "  await actor.update({flags: {[FLAG]: {cards}}});"
        "  flagged.push([id, actor.name + ' (' + cards.map(c => c.name).join(', ') + ')']);"
        "}"
        "const html = (name, card) => {"
        "  const rows = ['O','C','E','A','N'].filter(a => card.room[a])"
        "    .map(a => `<li><b>${a} ${card.axes[a]}</b> — ${card.room[a]}</li>`).join('');"
        "  const del = Object.entries(card.delivery || {})"
        "    .map(([k, v]) => `<li><b>${k}</b> ${v}</li>`).join('');"
        "  return `<h2>${name}</h2>`"
        "    + `<p><b>${['O','C','E','A','N'].map(a => a + (card.axes[a] ?? '?')).join(' ')}</b>`"
        "    + ` · lean ${card.lean} · facets ${card.facets}</p>`"
        "    + `<ul>${rows}</ul>`"
        "    + (card.tell ? `<p><b>tell</b> ${card.tell}</p>` : '')"
        "    + (card.evidence ? `<p><b>evidence</b> ${card.evidence}</p>` : '')"
        "    + (del ? `<ul>${del}</ul>` : '');"
        "};"
        "const pages = Object.entries(cards).map(([name, card]) => ({"
        "  name, type: 'text', title: {show: true},"
        "  text: {format: 1, content: html(name, card)},"
        "}));"
        "let journal = game.journal.getName(NAME);"
        "if (journal) { await journal.delete(); }"
        "journal = await JournalEntry.create({name: NAME, ownership: {default: 0}, pages});"
        "return {flagged, journal: journal ? journal.name : null,"
        "        pages: journal ? journal.pages.size : 0};"
        "})()"
    )


def foundry_read_js() -> str:
    return (
        "(() => {"
        f"const FLAG = {json.dumps(FLAG_SCOPE)};"
        f"const NAME = {json.dumps(JOURNAL_NAME)};"
        "const flags = {};"
        "for (const actor of game.actors) {"
        "  const held = (actor.flags || {})[FLAG];"
        "  if (held) flags[actor.id] = {name: actor.name, cards: held.cards || []};"
        "}"
        "const journal = game.journal.getName(NAME);"
        "return {flags, journal: journal ? journal.name : null,"
        "        pages: journal ? journal.pages.map(p => p.name) : []};"
        "})()"
    )


def gm_client(repo: Path, expression: str, timeout: int = 180) -> dict:
    script = repo / "bridge" / "gm-client.mjs"
    if not script.exists():
        raise SystemExit(f"no GM client at {script}")
    proc = subprocess.run(
        ["node", str(script), "eval", expression],
        capture_output=True, text=True, timeout=timeout, cwd=repo,
    )
    if proc.returncode != 0:
        raise SystemExit(f"gm-client failed ({proc.returncode}): {proc.stderr.strip()[:400]}")
    try:
        return json.loads(proc.stdout).get("value")
    except json.JSONDecodeError:
        raise SystemExit(f"gm-client returned nothing usable: {proc.stdout[:400]}")


def cmd_push(cards: list[Card], repo: Path, dry_run: bool) -> int:
    if dry_run:
        print(json.dumps(payload_for(cards), indent=2, ensure_ascii=False))
        return 0
    result = gm_client(repo, foundry_push_js(cards))
    if not result:
        print("push: the world returned nothing", file=sys.stderr)
        return 1
    flagged = result.get("flagged", [])
    missing = [n for n, where in flagged if str(where).startswith("no such actor")]
    print(f"journal: {result.get('journal')} ({result.get('pages')} pages)")
    print(f"actor flags written: {len(flagged) - len(missing)} of {len(flagged)}")
    for name, where in flagged:
        if str(where).startswith("no such actor"):
            print(f"  {name}: {where}")
    return 1 if missing else 0


def cmd_verify(cards: list[Card], repo: Path) -> int:
    live = gm_client(repo, foundry_read_js())
    if not live:
        print("verify: the world returned nothing", file=sys.stderr)
        return 1
    flags = live.get("flags", {})
    # file cards grouped by actor id
    want: dict[str, list[Card]] = {}
    for card in cards:
        if card.actor:
            want.setdefault(card.actor, []).append(card)
    problems = []
    for actor_id, want_cards in want.items():
        got = flags.get(actor_id)
        if not got:
            for card in want_cards:
                problems.append(f"{card.name}: no flag on actor {actor_id}")
            continue
        got_cards = got.get("cards", [])
        if len(got_cards) != len(want_cards):
            problems.append(f"{actor_id} ({got.get('name')}): world has {len(got_cards)} cards, file has {len(want_cards)}")
        # match by name
        want_by_name = {c.name: c for c in want_cards}
        for got_card in got_cards:
            name = got_card.get("name")
            if name not in want_by_name:
                problems.append(f"{actor_id}: world has a card for {name} with no line in the file")
                continue
            card = want_by_name[name]
            if got_card.get("axes") != card.axes:
                problems.append(f"{name}: axes differ, file {card.axes} world {got_card.get('axes')}")
            if got_card.get("lean") != card.lean:
                problems.append(f"{name}: lean differs, file {card.lean} world {got_card.get('lean')}")
    for actor_id, got in flags.items():
        if actor_id not in want:
            for gc in got.get("cards", []):
                problems.append(f"world has a card for {gc.get('name')} on actor {actor_id} with no line in the file")
    pages = set(live.get("pages") or [])
    for card in cards:
        if card.name not in pages:
            problems.append(f"{card.name}: no journal page in the world")
    print(f"journal: {live.get('journal')} — {len(pages)} pages")
    print(f"actor flags: {len(flags)} in the world, {len(want)} actors in the file")
    if problems:
        print("drift:")
        for p in problems:
            print(f"  {p}")
        return 1
    print("in step")
    return 0


def cmd_evidence(cards: list[Card], sources: list[Path]) -> int:
    """Every quoted fragment in an `evidence:` line must exist in the source text.

    The card file is written by hand and the sources are printed text, so a
    quote that is not in the sources is a quote somebody made up. Two things
    are folded before comparing: typography and whitespace (curly quotes, en
    dashes, line breaks differ between hand and print), and an ellipsis, which
    is an honest elision and is checked as its own segments. Pass the directory
    of printed text, and a dump of the actor sheets for a card whose evidence
    is a character sheet rather than a book.
    """
    present = [p for p in sources if p.exists()]
    for missing_source in [p for p in sources if not p.exists()]:
        print(f"evidence: no sources at {missing_source}", file=sys.stderr)
    if not present:
        return 2
    haystack = " ".join(
        fold(p.read_text(encoding="utf-8", errors="ignore"))
        for root in present
        for p in ([root] if root.is_file() else sorted(root.rglob("*")))
        if p.is_file() and p.suffix in {".txt", ".md", ".json", ".html", ".csv"}
    )
    missing: list[str] = []
    checked = 0
    for card in cards:
        for quote in re.findall(r"[\"\u201c](.+?)[\"\u201d]", card.evidence):
            for segment in re.split(r"\s*(?:\.\.\.|\u2026)\s*", fold(quote)):
                segment = segment.strip()
                if len(segment) < 12:
                    continue
                checked += 1
                if segment not in haystack:
                    missing.append(f"{card.name}: {segment!r}")
    for m in missing:
        print(f"NOT IN SOURCES  {m}")
    print(f"{checked} quoted fragments checked against {len(present)} source(s)")
    if missing:
        print(f"{len(missing)} not found")
        return 1
    print("every quoted fragment is in the printed text")
    return 0


def fold(text: str) -> str:
    """Fold typography and whitespace so a hand-typed quote can match print."""
    table = {
        "\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"',
        "\u2013": "-", "\u2014": "-", "\u2212": "-", "\u00a0": " ", "\u2026": "...",
    }
    for src, dst in table.items():
        text = text.replace(src, dst)
    return re.sub(r"\s+", " ", text)


def build_parser() -> argparse.ArgumentParser:
    """The same shape as every other CLI here: subcommands, flags under them.

    `adventurekit`, `playkit` and `worldengine` each build their parser this way,
    and a tool that is driven by hand and by an agent should not be the one that
    does it differently.
    """
    ap = argparse.ArgumentParser(
        prog="voice-cards.py",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument("--cards", type=Path, default=None,
                    help="the card file; default: the one campaign that has one")
    sub = ap.add_subparsers(dest="command", required=True)

    sub.add_parser("list", help="every card, one line each")
    sub.add_parser("validate", help="structural problems; non-zero when there are any")
    sub.add_parser("tally", help="which axes the cast leans on, and whether one dominates")
    sub.add_parser("axes", help="the five axes and their facets")

    stage = sub.add_parser("stage", help="the full card for whoever is on stage, and log it")
    stage.add_argument("names", nargs="+", help="who is on stage")

    evidence = sub.add_parser("evidence", help="check each card's quote against the printed text")
    evidence.add_argument("--sources", type=Path, action="append", default=None,
                          help="a file or directory of source text; repeatable")

    push = sub.add_parser("push", help="mirror the cards into Foundry, then read them back")
    push.add_argument("--repo", type=Path, default=REPO)
    push.add_argument("--dry-run", action="store_true", help="print the payload, touch nothing")

    verify = sub.add_parser("verify", help="diff the Foundry copy against this file")
    verify.add_argument("--repo", type=Path, default=REPO)
    return ap


def main() -> int:
    args = build_parser().parse_args()

    if args.command == "axes":
        for axis in AXES:
            print(f"{axis}  {AXIS_NAMES[axis]}")
            for i, facet in enumerate(FACETS[axis], start=1):
                print(f"     {axis}{i}  {facet}")
        return 0

    path = args.cards or default_cards_path()
    if path is None or not Path(path).exists():
        print(f"no card file (looked for campaigns/*/npc-voices.md)", file=sys.stderr)
        return 2
    path = Path(path)
    cards, _ = load(path)

    if args.command == "list":
        width = max((len(c.name) for c in cards), default=0)
        for card in cards:
            actor = card.actor or "-"
            print(f"{card.name:<{width}}  {card.axis_line:<14} lean {card.lean}  {actor}")
        print(f"\n{len(cards)} cards, {path}")
        return 0

    if args.command == "validate":
        problems = validate(cards)
        for p in problems:
            print(p)
        print(f"\n{len(cards)} cards checked, {len(problems)} problems")
        return 1 if problems else 0

    if args.command == "stage":
        staged: list[str] = []
        for needle in args.names:
            hits = find(cards, needle)
            if not hits:
                print(f"no card matches {needle!r}", file=sys.stderr)
                return 1
            for card in hits:
                if card.name in staged:
                    continue
                print(render(card))
                print()
                staged.append(card.name)
        if staged:
            log_staged(path, staged)
            print(f"— {len(staged)} card(s) on stage, logged")
        return 0

    if args.command == "tally":
        by_axis, flags = tally(cards, stage_log_path(path))
        total = sum(len(v) for v in by_axis.values())
        for axis in AXES:
            names = by_axis[axis]
            share = f"{len(names) / total:.0%}" if total else "0%"
            print(f"{axis}  {AXIS_NAMES[axis]:<18} {len(names):>2}  {share:>4}  {', '.join(names)}")
        print()
        if flags:
            for f in flags:
                print(f"FLAG  {f}")
            return 1
        print(f"no axis dominates the cast ({total} cards, none over half, last {RUN} not all one axis)")
        return 0

    if args.command == "evidence":
        sources = args.sources or [path.parent / "research" / "module"]
        return cmd_evidence(cards, sources)

    if args.command == "push":
        return cmd_push(cards, args.repo, args.dry_run)

    if args.command == "verify":
        return cmd_verify(cards, args.repo)

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
