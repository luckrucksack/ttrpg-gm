"""Record one real-model run over a fixture, so quality can be scored without a network.

    python3 -m evals.record
    python3 -m evals.record --fixture adventurekit/fixtures/lantern-keepers.md --system deltagreen

One extraction call and one card batch on a three-page fixture: a few tenths of a
cent at the published price. What it writes is the evidence, and `evals.score`
replays it forever after with no key and no network:

    adventurekit/fixtures/recorded/<slug>/calls.json   every prompt and answer
    adventurekit/fixtures/recorded/<slug>/meta.json    model, date, tokens, cost

Re-record when the prompt changes. The recording is a fact about one model on one
day, not a claim about the pipeline in general, and `meta.json` says which.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from adventurekit import llm, runner, source as source_stage

from . import cost

REPO = Path(__file__).resolve().parent.parent
DEFAULT_FIXTURE = REPO / "adventurekit" / "fixtures" / "lantern-keepers.md"
DEFAULT_SYSTEM = "deltagreen"


def stage_of(system_prompt: str) -> str:
    """Which stage asked. The two prompts are distinct and stay distinct."""
    if "voice cards" in system_prompt.lower():
        return "enrich"
    return "extract"


class Recorder:
    """A completer that answers from the model and keeps the exchange."""

    def __init__(self) -> None:
        self.calls: list[dict] = []

    def __call__(self, system: str, user: str, **_kwargs) -> dict:
        usage: dict = {}
        answer = llm.openrouter(system, user, usage_sink=usage)
        self.calls.append(
            {"stage": stage_of(system), "system": system, "user": user,
             "answer": answer, "usage": usage}
        )
        return answer


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="evals.record")
    parser.add_argument("--fixture", default=str(DEFAULT_FIXTURE))
    parser.add_argument("--system", default=DEFAULT_SYSTEM)
    parser.add_argument("--out", default=None, help="default: beside the fixture's recording")
    args = parser.parse_args(argv)

    fixture = Path(args.fixture)
    if not fixture.exists():
        print(f"no fixture at {fixture}", file=sys.stderr)
        return 2
    out = Path(args.out) if args.out else (
        REPO / "adventurekit" / "fixtures" / "recorded" / fixture.stem
    )

    recorder = Recorder()
    with tempfile.TemporaryDirectory(prefix="adventurekit-record-") as tmp:
        build = runner.Runner(Path(tmp) / fixture.stem)
        result = build.convert(
            fixture, system=args.system, backends=("foundry",), completer=recorder
        )

    if not recorder.calls:
        print("the model was never asked: the run reused artifacts or failed early", file=sys.stderr)
        return 1

    model = llm.model()
    out.mkdir(parents=True, exist_ok=True)
    (out / "calls.json").write_text(
        json.dumps(recorder.calls, indent=1, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    stages: dict[str, dict] = {}
    for call in recorder.calls:
        entry = stages.setdefault(call["stage"], {"calls": 0, "prompt_tokens": 0,
                                                  "completion_tokens": 0, "usd": 0.0,
                                                  "priced": True})
        prompt, completion = cost.tokens(call["usage"])
        entry["calls"] += 1
        entry["prompt_tokens"] += prompt
        entry["completion_tokens"] += completion
        money = cost.estimate(model, call["usage"])
        if money is None:
            entry["priced"] = False
        else:
            entry["usd"] += money

    meta = {
        "fixture": str(fixture.relative_to(REPO)) if fixture.is_relative_to(REPO) else str(fixture),
        "sha256": hashlib.sha256(fixture.read_bytes()).hexdigest(),
        "system": args.system,
        "model": model,
        "recorded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "prices_read_on": cost.PRICES_READ_ON,
        "stages": stages,
        "usd_total": sum(s["usd"] for s in stages.values()) if all(
            s["priced"] for s in stages.values()) else None,
        "adventure": {
            "title": result["adventure"].title,
            "counts": result["adventure"].counts(),
        },
    }
    (out / "meta.json").write_text(
        json.dumps(meta, indent=1, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    print(f"recorded {len(recorder.calls)} call(s) from {model} to {out}")
    for name, entry in stages.items():
        print(f"  {name}: {entry['calls']} call(s), {entry['prompt_tokens']:,} in / "
              f"{entry['completion_tokens']:,} out, ${entry['usd']:.4f}")
    total = meta["usd_total"]
    print(f"  total: {'$%.4f' % total if total is not None else 'unpriced'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
