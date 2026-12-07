# Review Brief

Written 2026-12-07 for an outside reviewer who cannot clone the repository and is reading pasted text. If you are that reviewer, read this first: it states what exists, what does not, and what evidence there is.

## What this repository is

An AI game master that runs **published** tabletop adventures in Foundry VTT. Three parts: a doctrine set that governs how the GM behaves, a bridge that lets the GM read and write a live Foundry world, and two small engines, one for the offscreen world and one for the adventure structure itself. It is not a rules engine and it does not implement any game system's mechanics; the system in Foundry does that.

## Corrections to premises you may have been given

**There is no "Foundry ghost module" in this repository.** Nothing by that name exists in any commit, tracked file, module manifest or document. If you were asked to review one, it is not here.

**There is no "Hermes tool schema" document here.** The MCP tool definitions exist, but inside a vendored third-party build at `bridge/vendor/foundryvtt-mcp/`, which is gitignored and reconstituted by `bridge/vendor/setup.sh`. It is a dependency, not an artifact of this project. The project's own contract with the tool layer is `bridge/foundry-call.py` plus the doctrine in `bot/skills/ttrpg-foundry-bridge.md`.

**There is a live relay, and it is not a WebSocket pipeline.** `bridge/ttrpg-gm-bridge/` is a Foundry *module* whose client script polls a local receiver for roll requests and executes them inside the running Foundry client, so the game system's own roll entry point produces the result and Foundry's own chat card is posted. The reason is fidelity, not architecture taste: a GM process cannot compute a Delta Green check correctly without reading the sheet's target and letting the system apply modifiers, and a fabricated die would be indistinguishable from a real one in the transcript. Polling with an `x-foundry-client: 1` heartbeat header was chosen over WebSockets so that a health probe cannot make a roll look deliverable. Rolls are public by default; a secret roll is a per-roll exception with a stated reason and is whispered through `options.messageMode = "gm"`. With no client connected, a check fails loudly and posts nothing.

## The parts, with sizes

`playkit/` — 870 lines including tests. The adventure runtime: canon declared as data (nodes, clues, conclusions, ticks, cast), a fidelity contract, tethered improvisation, and a VTT-agnostic seam. Design: `docs/playkit-architecture.md`.

`worldengine/` — 1416 lines. The offscreen world: actors, clocks, semantic triggers, convergence, and a CLI that emits a wrap-up report.

`bridge/` — the Foundry integration: actor reads against the world's own LevelDB (`read-actor.cjs`), per-system profiles (`systems/deltagreen.json`, plus Call of Cthulhu 7e and D&D 5e fixtures), the roll relay module, and `foundry-call.py` for one-shot tool calls.

`bot/skills/` — 1994 lines of doctrine, nine files. `ttrpg-owner-directives.md` is the record of the standing instructions the owner has given, generalised so they apply to any adventure and any system. `ttrpg-voice-directive.md` governs prose. `ttrpg-foundry-bridge.md` governs the table.

## The claim that matters, and how it is checked

The central design claim is that authored adventure content and improvised content can be the same kind of object, distinguished by provenance and gating, so that fidelity and flexibility stop competing. Two mechanisms carry it:

**Five fidelity invariants**, each a boolean check over the declaration: every reference resolves; every truth is reachable by three independent routes; no node is stranded; the clock names actors that exist; invented material names its anchor.

**A counted flexibility namespace.** `bridge.clue()`, `bridge.actor()` and `bridge.scene()` refuse to accept anything that does not name a piece of declared canon as its anchor, and `bridge.audit()` lists every invented element with its tether. `contract.drift()` combines provenance counts with coverage and a bypassed-node list, because counting alone cannot tell a campaign carrying mortar from one that has quietly replaced the wall.

**Its honest limit, stated in the code:** none of this detects a GM who contradicts a printed fact without adding material. That class of drift is caught only by reading the source page before running a scene.

## Evidence, reproducible

- `python3 -m unittest discover -s playkit/tests` — 17 tests, pass.
- `python3 -m unittest discover -s tests` — 63 tests, pass.
- `python3 -m compileall -q playkit worldengine` — clean.
- `python3 -m playkit lint campaigns/<campaign>/scenario.yaml` — for the campaign in progress: 10 nodes, 24 clues, 5 conclusions, 14 clock ticks, 0 errors.

## Where a reviewer will find real weakness

1. **The playkit test suite asserts invariants on fixtures, not on the campaign.** The campaign declaration is linted but not unit-tested; a schema change could pass 17 tests and still break the live declaration.
2. **The scenario declaration is hand-authored from the printed module.** Nothing verifies it against the module text mechanically. The three-clue rule catches thinness, not inaccuracy.
3. **`bridge/vendor/` is a patched third-party build.** Patches are re-applied by script; a rebuild can silently diverge. This has already happened once, which is why `bridge/vendor/patches/` holds them as files.
4. **The relay depends on a browser client being open.** That is deliberate, but it means a headless run cannot roll, and the failure mode is a refusal rather than a fallback.
5. **Doctrine is prose.** Only the invariants are compiled into checks. The rest is disciplined by review, not by code.

## How to review this in ten minutes

1. `docs/playkit-architecture.md` — the design and its justifications.
2. `playkit/contract.py` and `playkit/bridge.py` — the two mechanisms the claim rests on.
3. `playkit/runtime.py`, function `thin_conclusions` — the query that turns the design into a decision at the table.
4. `bot/skills/ttrpg-owner-directives.md` — the behavioural contract, 52 numbered rules.
5. `bridge/ttrpg-gm-bridge/scripts/module.js` — the relay, and whether its refusals are correct.

If you only read one file, read `playkit/contract.py`. It is 123 lines and it is where the project either earns its claim or does not.


---

# Source under review

## playkit/contract.py

```python
"""The contract: what fidelity means, and where flexibility lives.

Fidelity and flexibility pull against each other, so the system states them
separately and refuses to blur them.

Fidelity invariants are non-negotiable. Any violation is a defect in the
declaration, not a judgement call at the table.

Flexibility is a declared surface, not a loophole. Invented material is legal
provided it (a) names the canon it attaches to, and (b) is marked as invented,
so that a later session can tell the module from the bridge.
"""
from __future__ import annotations
from dataclasses import dataclass
from .model import Scenario
from .state import State
from .lint import lint, Issue

FIDELITY, FLEXIBILITY = "fidelity", "flexibility"


@dataclass(frozen=True)
class Invariant:
    id: str
    kind: str
    rule: str
    codes: tuple[str, ...] = ()


INVARIANTS: tuple[Invariant, ...] = (
    Invariant("F1", FIDELITY, "every declaration resolves to something real",
              ("DANGLING_CLUE", "DANGLING_ANCHOR", "DANGLING_TICK")),
    Invariant("F2", FIDELITY, "every truth is reachable by three routes", ("THREE_CLUE",)),
    Invariant("F3", FIDELITY, "no node is stranded", ("ORPHAN_NODE", "UNREACHABLE")),
    Invariant("F4", FIDELITY, "the clock names actors that exist", ("CLOCK_UNKNOWN_ACTOR",)),
    Invariant("F5", FIDELITY, "invented material names its anchor", ("IMPROV_UNANCHORED", "UNANCHORED")),
)

_by_code = {code: inv for inv in INVARIANTS for code in inv.codes}


@dataclass(frozen=True)
class Report:
    violations: tuple[Issue, ...]
    warnings: tuple[Issue, ...]
    invented: tuple[str, ...]

    @property
    def ok(self) -> bool:
        return not self.violations

    def invariant_for(self, issue: Issue) -> str:
        inv = _by_code.get(issue.code)
        return inv.id if inv else "?"


def report(scn: Scenario, st: State | None = None) -> Report:
    issues = lint(scn)
    viol = tuple(i for i in issues if i.severity == "error")
    warn = tuple(i for i in issues if i.severity != "error")
    invented = tuple(sorted(
        [f"clue:{c.id}" for c in scn.clues if c.source == "improvised"]
        + [f"actor:{a.id}" for a in scn.actors if a.source == "improvised"]
        + [f"improv:{i.id}" for i in scn.improv]
    ))
    return Report(viol, warn, invented)


DRIFT_RATIO_ALARM = 1.0   # invented material outweighing printed material


def drift(scn: Scenario, st: State | None = None) -> dict:
    """The paraphrase alarm.

    Provenance counts alone are a smoke alarm, not a verdict: a campaign can
    carry a lot of invented scaffolding and still be faithful, because the
    spine is printed and the scaffolding sits between its joints. So this
    combines four signals and reports them together.

      printed       things the module contains
      invented      bridge material, all of it tethered
      ratio         invented routes per printed route
      coverage      share of printed nodes the player has actually entered
      bypassed      printed nodes reachable but not visited, once their
                    neighbours have been seen (the text quietly skipped)
    """
    printed_nodes = [n for n in scn.nodes]
    printed_clues = [c for c in scn.clues if c.source == "printed"]
    inv_clues = [c for c in scn.clues if c.source != "printed"]
    ratio = (len(inv_clues) / len(printed_clues)) if printed_clues else 0.0
    out = {
        "printed_clues": len(printed_clues),
        "invented_clues": len(inv_clues),
        "invented_actors": sum(1 for a in scn.actors if a.source != "printed"),
        "bridge_scenes": len(scn.improv),
        "ratio": round(ratio, 3),
    }
    if st is not None:
        visited_printed = [n.id for n in printed_nodes if n.id in st.visited]
        out["coverage"] = round(len(visited_printed) / len(printed_nodes), 3) if printed_nodes else 0.0
        neighbours_seen = {n.id for n in printed_nodes
                           if n.id in st.visited or n.id in st.resolved}
        bypassed = []
        for n in printed_nodes:
            if n.id in st.visited or n.id in st.resolved:
                continue
            inbound = [c for c in scn.clues
                       if c.leads_to == n.id and (c.found_at is None or c.found_at in neighbours_seen)]
            if inbound:
                bypassed.append(n.id)
        out["bypassed"] = bypassed
    out["alarm"] = ratio > DRIFT_RATIO_ALARM or bool(out.get("bypassed"))
    return out


def flexibility_used(scn: Scenario) -> dict[str, int]:
    """How much bridge material a campaign is carrying, by kind."""
    return {
        "improvised_clues": sum(1 for c in scn.clues if c.source == "improvised"),
        "improvised_actors": sum(1 for a in scn.actors if a.source == "improvised"),
        "bridge_scenes": len(scn.improv),
        "printed_clues": sum(1 for c in scn.clues if c.source == "printed"),
    }
```

## playkit/bridge.py

```python
"""Making improvisation first-class, so it can be audited and reused.

The GM invents when player choice leaves the text. That invention is legal,
but it is not free-floating: every piece attaches to canon, and the attachment
is recorded so the next session knows what the module said and what we made up.
"""
from __future__ import annotations
from dataclasses import replace
from .model import Scenario, Clue, Actor, Improv


class Unanchored(Exception):
    pass


def _require(scn: Scenario, anchor: str) -> None:
    if anchor not in scn.ids():
        raise Unanchored(f"{anchor!r} is not a declared part of this scenario")


def clue(scn: Scenario, *, id: str, text: str, leads_to: str, anchor: str,
         found_at: str | None = None) -> Scenario:
    """Add an invented route to something the module already contains."""
    _require(scn, anchor)
    _require(scn, leads_to)
    return replace(scn, clues=scn.clues + (Clue(
        id=id, text=text, leads_to=leads_to, source="improvised",
        anchor=anchor, found_at=found_at),))


def actor(scn: Scenario, *, id: str, name: str, anchor: str, note: str = "") -> Scenario:
    """Add a person the module did not name, tied to someone or something it did."""
    _require(scn, anchor)
    return replace(scn, actors=scn.actors + (Actor(
        id=id, name=name, source="improvised", anchor=anchor, note=note),))


def scene(scn: Scenario, *, id: str, anchor: str, why: str, text: str) -> Scenario:
    """Record a bridge scene: what forced it, what it attaches to, what happened."""
    _require(scn, anchor)
    return replace(scn, improv=scn.improv + (Improv(
        id=id, anchor=anchor, why=why, text=text),))


def audit(scn: Scenario) -> list[str]:
    """Everything invented, with its tether. Empty means play has stayed in the text."""
    out = []
    for c in scn.clues:
        if c.source == "improvised":
            out.append(f"clue {c.id} -> {c.anchor} ({c.leads_to})")
    for a in scn.actors:
        if a.source == "improvised":
            out.append(f"actor {a.id} -> {a.anchor}")
    for i in scn.improv:
        out.append(f"scene {i.id} -> {i.anchor}: {i.why}")
    return out
```

## playkit/runtime.py

```python
"""Queries against scenario + state. Pure functions; no I/O.

The interesting one is thin_conclusions(): the list of things the players must
be able to work out that currently have fewer than three live routes. That list
is the GM's invention brief, and every item on it names what the new material
attaches to.
"""
from __future__ import annotations
from .model import Scenario
from .state import State


def available(scn: Scenario, st: State) -> list:
    """Nodes the players can enter right now."""
    out = []
    for n in scn.nodes:
        if n.id in st.resolved:
            continue
        if all(req in st.facts for req in n.requires):
            out.append(n)
    return out


def live_clues(scn: Scenario, st: State, target: str) -> list:
    """Clues pointing at target that have not been burned."""
    live = []
    for c in scn.clues:
        if c.leads_to != target or c.id in st.resolved:
            continue
        if c.found_at is None or c.found_at in st.visited:
            live.append(c)
    return live


def thin_conclusions(scn: Scenario, st: State, minimum: int = 3) -> list[dict]:
    """Conclusions with too few live routes, with the material to anchor new ones."""
    thin = []
    for con in scn.conclusions:
        live = live_clues(scn, st, con.id)
        if len(live) < minimum:
            anchors = sorted({c.found_at for c in scn.clues if c.found_at} & st.visited)
            routes_at = sorted({c.found_at for c in scn.clues
                                if c.leads_to == con.id and c.found_at})
            thin.append({
                "conclusion": con.id,
                "statement": con.statement,
                "live": len(live),
                "need": minimum - len(live),
                "anchors": anchors,
                "routes_at": routes_at,
            })
    return thin


def due_ticks(scn: Scenario, st: State) -> list:
    """Scheduled events that have come due and not been logged."""
    return [t for t in scn.ticks if t.day <= st.day and t.id not in st.resolved]


def brief(scn: Scenario, st: State) -> str:
    av = available(scn, st)
    lines = [f"{scn.title} — day {st.day}, {st.clock}"]
    lines.append("open nodes: " + (", ".join(n.id for n in av) or "none"))
    dues = due_ticks(scn, st)
    if dues:
        lines.append("due now: " + ", ".join(f"{t.id} ({t.actor})" for t in dues))
    thin = thin_conclusions(scn, st)
    if thin:
        lines.append("thin conclusions:")
        for t in thin:
            where = ", ".join(t["routes_at"]) or "nowhere yet"
            lines.append(f"  - {t['conclusion']} ({t['live']} live, needs {t['need']} more); "
                         f"routes are at: {where}; anchor new material to: "
                         + (", ".join(t["anchors"]) or "any visited node"))
    return "\n".join(lines)
```

## playkit/backend.py

```python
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
