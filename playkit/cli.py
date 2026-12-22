"""Command line: lint a scenario, inspect state, get the day's brief."""
from __future__ import annotations
import argparse, os
from .engine import Campaign, Now
from .model import load
from .lint import lint, ERROR
from .state import State
from . import runtime


def state_path(scenario: str, override: str | None) -> str:
    if override:
        return override
    return os.path.join(os.path.dirname(os.path.abspath(scenario)), "play-state.json")


def _engine_dir(spath: str) -> str:
    return os.path.dirname(os.path.abspath(spath))


def _print_fired(fired: list[dict]) -> None:
    for ev in fired:
        who = ev.get("actor") or "world"
        print(f"fired {ev['id']}: {who} - {ev['text']}")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="playkit")
    sub = p.add_subparsers(dest="cmd", required=True)

    a = sub.add_parser("lint", help="check a scenario declaration")
    a.add_argument("scenario")

    b = sub.add_parser("brief", help="what is live right now")
    b.add_argument("scenario")
    b.add_argument("--state", default=None,
                   help="default: play-state.json beside the scenario")

    c = sub.add_parser("advance", help="move the clock")
    c.add_argument("scenario")
    c.add_argument("--state", default=None)
    c.add_argument("--days", type=int, default=1)

    d = sub.add_parser("visit", help="record a node visited")
    d.add_argument("scenario")
    d.add_argument("node")
    d.add_argument("--at", default=None, help="ISO timestamp to advance engine.json to")
    d.add_argument("--state", default=None)

    args = p.parse_args(argv)

    if args.cmd == "lint":
        scn = load(args.scenario)
        issues = lint(scn)
        for i in issues:
            print(i)
        errs = sum(1 for i in issues if i.severity == ERROR)
        print(f"\n{len(scn.nodes)} nodes, {len(scn.clues)} clues, "
              f"{len(scn.conclusions)} conclusions, {len(scn.ticks)} ticks: "
              f"{errs} error(s), {len(issues) - errs} warning(s)")
        return 1 if errs else 0

    if args.cmd == "brief":
        scn = load(args.scenario)
        spath = state_path(args.scenario, args.state)
        st = State.load(spath)
        if not st.scenario:
            st.scenario = scn.id
            for n in scn.entry_nodes():
                st.visited.add(n.id)
            st.save(spath)
        campaign = Campaign.load(_engine_dir(spath))
        now = campaign.now(scn.start) if campaign is not None else Now()
        print(runtime.brief(scn, st, now))
        return 0

    if args.cmd == "advance":
        spath = state_path(args.scenario, args.state)
        edir = _engine_dir(spath)
        campaign = Campaign.load(edir)
        if campaign is None:
            print(f"clock has one owner and {os.path.join(edir, 'engine.json')} is missing")
            return 1
        report = campaign.advance_by(f"{args.days}d")
        campaign.save()
        print(f"{report['from']} -> {report['to']}")
        _print_fired(report["fired"])
        return 0

    if args.cmd == "visit":
        scn = load(args.scenario)
        node = scn.node(args.node)
        if node is None:
            known = ", ".join(n.id for n in scn.nodes)
            print(f"unknown node {args.node!r}; known: {known}")
            return 1
        spath = state_path(args.scenario, args.state)
        edir = _engine_dir(spath)
        campaign = Campaign.load(edir)
        if args.at:
            if campaign is None:
                print(f"clock has one owner and {os.path.join(edir, 'engine.json')} is missing")
                return 1
            report = campaign.advance_to(args.at, note=f"visited {args.node}")
            campaign.save()
            stamp = campaign.now(scn.start).stamp()
            st = State.load(spath)
            st.visit(node.id, at=stamp)
            # A node declares the facts entering it teaches. Nothing applied
            # them, so a scene played through left the nodes behind it locked.
            st.learn(*node.yields, at=stamp)
            st.save(spath)
            print(report["to"])
            _print_fired(report["fired"])
            return 0
        now = campaign.now(scn.start) if campaign is not None else Now()
        st = State.load(spath)
        st.visit(node.id, at=now.stamp())
        st.learn(*node.yields, at=now.stamp())
        st.save(spath)
        print(now.describe())
        return 0

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
