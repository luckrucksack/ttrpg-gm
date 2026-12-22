"""Mutable play state: what has happened, in a file that survives the session.

Legacy day, clock, and date keys are ignored on load and never written back on
save because engine.json owns time.
"""
from __future__ import annotations
from dataclasses import dataclass, field, asdict
import json, os, time


@dataclass
class State:
    scenario: str = ""
    facts: set[str] = field(default_factory=set)
    visited: set[str] = field(default_factory=set)
    resolved: set[str] = field(default_factory=set)
    log: list[str] = field(default_factory=list)

    # ---- mutation ------------------------------------------------------
    def learn(self, *facts: str, at: str = "") -> None:
        prefix = f"{at}: " if at else ""
        for f in facts:
            self.facts.add(f)
            self.log.append(f"{prefix}learned {f}")

    def visit(self, node: str, *, at: str = "") -> None:
        prefix = f"{at}: " if at else ""
        self.visited.add(node)
        self.log.append(f"{prefix}visited {node}")

    def resolve(self, node: str, *, at: str = "") -> None:
        prefix = f"{at}: " if at else ""
        self.resolved.add(node)
        self.log.append(f"{prefix}resolved {node}")

    # ---- persistence ---------------------------------------------------
    def save(self, path: str) -> None:
        d = asdict(self)
        for k in ("facts", "visited", "resolved"):
            d[k] = sorted(d[k])
        d["saved"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "w") as fh:
            json.dump(d, fh, indent=1)

    @classmethod
    def load(cls, path: str) -> "State":
        if not os.path.exists(path):
            return cls()
        with open(path) as fh:
            d = json.load(fh)
        return cls(
            scenario=d.get("scenario", ""),
            facts=set(d.get("facts", [])), visited=set(d.get("visited", [])),
            resolved=set(d.get("resolved", [])), log=list(d.get("log", [])),
        )
