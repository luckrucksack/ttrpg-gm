"""The campaign clock, read from the record that owns it.

`engine.json` is the campaign's single authority for in-game time, so playkit
reads it and keeps no clock of its own: a node visited here and an event fired
there cannot disagree, because there is only one number. A day number is
derived from that clock against the date the scenario declares as day one.

Everything here delegates to `worldengine`: moving the clock is
`worldengine.engine.tick`, which also fires what came due and counts the scene
break. Nothing in this file reimplements either.
"""
from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from worldengine import engine as world_engine
from worldengine.clock import format_iso, parse_iso
from worldengine.store import Store


@dataclass(frozen=True)
class Now:
    """The in-game time as the engine records it, and the day it falls on."""

    at: datetime | None = None
    label: str = ""
    day: int | None = None

    def stamp(self) -> str:
        """ISO for a log line, or nothing when no clock has been set."""
        return format_iso(self.at) if self.at is not None else ""

    def describe(self) -> str:
        parts: list[str] = []
        if self.day is not None:
            parts.append(f"day {self.day}")
        if self.at is not None:
            parts.append(format_iso(self.at))
        if self.label:
            parts.append(self.label)
        return ", ".join(parts) or "clock unset"


class Campaign:
    """engine.json for one campaign: the only thing that moves the clock."""

    def __init__(self, store: Store) -> None:
        self.store = store

    @classmethod
    def load(cls, directory: str | Path) -> Campaign | None:
        path = Path(directory) / "engine.json"
        if not path.exists():
            return None
        return cls(Store.load(path))

    def now(self, day_one: str | None = None) -> Now:
        clock = self.store.clock
        day: int | None = None
        if clock.at is not None and day_one:
            day = (clock.at.date() - parse_iso(day_one).date()).days + 1
        return Now(at=clock.at, label=clock.label, day=day)

    def advance_to(self, at: str, *, label: str | None = None, note: str = "") -> dict:
        return world_engine.tick(self.store, to=at, label=label, note=note)

    def advance_by(self, duration: str, *, note: str = "") -> dict:
        return world_engine.tick(self.store, by=duration, note=note)

    def save(self) -> None:
        self.store.save()
