"""Score a recorded real-model run against what the fixture must produce.

    python3 -m evals.score
    python3 -m evals.score --recorded adventurekit/fixtures/recorded/lantern-keepers

No network and no key: the answers come out of `calls.json`, written once by
`evals.record`, and go back through the same stages a live run uses. The point is
that a change to the merge, the id derivation, the renderer or the prompt is
measured against a real model's answer instead of a stub that was written to pass.

Prints one line per stage with checks passed, pass rate and what that stage cost
to record. Exits 1 when any check fails, so it can be run by hand after a change.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tempfile
from pathlib import Path
from typing import Callable

from adventurekit import ir, runner

from . import cost

REPO = Path(__file__).resolve().parent.parent
DEFAULT_RECORDED = REPO / "adventurekit" / "fixtures" / "recorded" / "lantern-keepers"

#: The checks read the fixture's own numbers from `expectations.json` beside the
#: recording, so scoring a second adventure means writing that file, not editing
#: this one.
EXPECTATIONS = "expectations.json"


def load_expectations(recorded: Path) -> dict:
    path = recorded / EXPECTATIONS
    if not path.exists():
        raise SystemExit(f"no {EXPECTATIONS} at {path}; it says what the fixture must produce")
    return json.loads(path.read_text(encoding="utf-8"))


class Replay:
    """Answers from the recording, in the order the pipeline asks."""

    def __init__(self, calls: list[dict]) -> None:
        self.calls = calls
        self.used = 0

    def __call__(self, system: str, user: str, **_kwargs) -> dict:
        if self.used >= len(self.calls):
            raise RuntimeError(
                f"the pipeline asked a question the recording does not hold "
                f"(call {self.used + 1} of {len(self.calls)}); re-record"
            )
        call = self.calls[self.used]
        self.used += 1
        if call["system"] != system:
            raise RuntimeError(f"call {self.used}: the system prompt changed since recording")
        if call["user"] != user:
            raise RuntimeError(
                f"call {self.used}: the user prompt changed since recording, so the "
                "recorded answer belongs to a different question; re-record"
            )
        return call["answer"]


def _pack_document(build: Path) -> dict:
    documents = json.loads(
        (build / "render" / "foundry" / "pack-documents.json").read_text(encoding="utf-8")
    )
    return next(iter(documents.values()))


def _manifest(build: Path) -> dict:
    return json.loads((build / "render" / "foundry" / "module.json").read_text(encoding="utf-8"))


Check = tuple[str, Callable[..., bool]]


def extract_checks(adventure: ir.Adventure, build: Path, want: dict) -> list[Check]:
    marker = want.get("stat_block_marker", "")
    blocks = [n.statblock.text for n in adventure.npcs if n.statblock]
    return [
        ("the printed title reaches the IR", lambda: adventure.title == want["title"]),
        ("every link resolves", lambda: adventure.validate() == []),
        (f"{want['chapters']} printed divisions",
         lambda: len(adventure.chapters) == want["chapters"]),
        (f"{want['scenes']} scenes", lambda: len(adventure.scenes) == want["scenes"]),
        (f"{want['people']} named people", lambda: len(adventure.npcs) == want["people"]),
        (f"a printed stat block is kept verbatim ({marker} and more)",
         lambda: any(marker in text and len(text) > 40 for text in blocks)),
        ("every scene carries its provenance",
         lambda: all(s.provenance.pages or s.provenance.heading for s in adventure.scenes)),
        ("no placeholder title", lambda: adventure.title != "Untitled adventure"),
    ]


def enrich_checks(adventure: ir.Adventure, enrichment, build: Path) -> list[Check]:
    names = {c.name for c in enrichment.cards}
    return [
        ("a card for every named person",
         lambda: names == {n.name for n in adventure.npcs}),
        ("every card is scored on five axes",
         lambda: all(len(c.scores) == 5 and all(1 <= v <= 5 for v in c.scores.values())
                     for c in enrichment.cards)),
        ("every card points at a real actor",
         lambda: all(c.actor in {a["_id"] for a in _pack_document(build)["actors"]}
                     for c in enrichment.cards)),
        ("no card was refused", lambda: enrichment.failed_cards == []),
    ]


def render_checks(adventure: ir.Adventure, enrichment, build: Path, rendered,
                  want: dict) -> list[Check]:
    document = _pack_document(build)
    actors = document["actors"]
    missing = " ".join(g.what for g in rendered.gaps).lower()
    checks: list[Check] = [
        ("the manifest declares an Adventure pack",
         lambda: _manifest(build)["packs"][0]["type"] == "Adventure"),
        ("every scene reaches the pack",
         lambda: len(document["scenes"]) == len(adventure.scenes)),
        ("the missing map is a gap, not an invention",
         lambda: "map" in missing and all(not s["levels"][0]["background"]["src"]
                                          for s in document["scenes"])),
    ]
    if want.get("foundry_statistics"):
        # Only a system whose profile carries stat paths puts numbers on an actor,
        # so this check belongs to that system and not to every fixture.
        checks.append(("the actor carries the printed numbers",
                       lambda: any(a["system"].get("statistics") for a in actors)))
    return checks


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="evals.score")
    parser.add_argument("--recorded", default=str(DEFAULT_RECORDED))
    args = parser.parse_args(argv)

    recorded = Path(args.recorded)
    calls_path, meta_path = recorded / "calls.json", recorded / "meta.json"
    for path in (calls_path, meta_path):
        if not path.exists():
            print(f"no recording at {path}; run `python3 -m evals.record` first", file=sys.stderr)
            return 2
    calls = json.loads(calls_path.read_text(encoding="utf-8"))
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    want = load_expectations(recorded)

    fixture = REPO / meta["fixture"]
    if not fixture.exists():
        print(f"no fixture at {fixture}", file=sys.stderr)
        return 2
    digest = hashlib.sha256(fixture.read_bytes()).hexdigest()
    if digest != meta.get("sha256"):
        print(
            f"the fixture changed since it was recorded ({(meta.get('sha256') or '')[:12]} "
            f"-> {digest[:12]}), so the recorded answers answer a different source; re-record",
            file=sys.stderr,
        )
        return 2
    replay = Replay(calls)
    with tempfile.TemporaryDirectory(prefix="adventurekit-score-") as tmp:
        build = Path(tmp) / fixture.stem
        result = runner.Runner(build).convert(
            fixture, system=meta["system"], backends=("foundry",), completer=replay
        )
        adventure, enrichment = result["adventure"], result["enrichment"]
        stages = [
            ("extract", extract_checks(adventure, build, want)),
            ("enrich", enrich_checks(adventure, enrichment, build)),
            ("render", render_checks(adventure, enrichment, build,
                                     result["results"][0], want)),
        ]
        # Scored here, inside the build directory: the checks read files the run
        # wrote, and a lambda evaluated after the temp dir is cleaned up reports a
        # missing file rather than a failed check.
        scored: list[tuple[str, int, int]] = []
        failures: list[str] = []
        for name, checks in stages:
            passed = 0
            for label, fn in checks:
                try:
                    ok = bool(fn())
                except Exception as err:  # a check that cannot look is a failure, named
                    ok = False
                    label = f"{label} ({type(err).__name__}: {err})"
                passed += ok
                if not ok:
                    failures.append(f"{name}: {label}")
            scored.append((name, passed, len(checks)))

    print(f"{meta['fixture']}  model {meta['model']}  recorded {meta['recorded_at']}")
    print(f"{'stage':8} {'checks':>8} {'rate':>6}  cost of the recorded calls")
    for name, passed, total in scored:
        entry = meta["stages"].get(name, {})
        usd = entry.get("usd")
        if not entry:
            money = "$0.0000 (no model call)"     # render reads the IR; it never asks
        elif usd is not None and entry.get("priced"):
            money = f"${usd:.4f}"
        else:
            money = "unpriced"
        print(f"{name:8} {passed:3}/{total:<4} {passed / total:5.0%}  {money}")

    total = meta.get("usd_total")
    print(f"{'total':8} {'':>8} {'':>6}  {'$%.4f' % total if total is not None else 'unpriced'}")
    unused = len(calls) - replay.used
    if unused:
        failures.append(
            f"recording: {unused} recorded call(s) were not asked for again, so the "
            "answers no longer line up with the pipeline; re-record"
        )
    if failures:
        print("\nfailed checks:")
        for line in failures:
            print(f"  {line}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
