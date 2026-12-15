"""NPC experience log: append-only records of what each NPC witnessed.

Each experience is a GM-authored record attached to an NPC at the moment an
event fires or a flag is set. The log lives alongside engine.json as
experiences.jsonl (one JSON line per record) so it's human-readable and
streaming-friendly. The world engine stores it; the GM queries it at scene
start via `status --npc-memory`.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, asdict
from datetime import datetime
from pathlib import Path
from typing import Any


EXPERIENCE_TYPES = ("direct", "hearsay", "inference", "emotional", "action_consequence")


@dataclass
class Experience:
    """A single experience record for one NPC."""

    # who and when
    npc: str
    scene_break: int
    session: int | None = None
    clock_at: str | None = None
    clock_label: str | None = None

    # what happened
    type: str = "direct"  # one of EXPERIENCE_TYPES
    summary: str = ""  # one-line GM description
    event_id: str | None = None  # link to the world-engine event that caused this
    flag_name: str | None = None  # or the flag that triggered it
    consequence: str = "low"  # low | medium | high

    # where it happened (for location cards)
    location: str | None = None

    # witnesses / provenance
    witnesses: list[str] | None = None  # other NPCs who also saw it
    source: str = "gm"  # gm | reaction | convergence

    def __post_init__(self):
        if self.type not in EXPERIENCE_TYPES:
            raise ValueError(f"type must be one of {EXPERIENCE_TYPES}, got {self.type!r}")
        if self.consequence not in ("low", "medium", "high"):
            raise ValueError(f"consequence must be low/medium/high, got {self.consequence!r}")
        if self.witnesses is None:
            self.witnesses = []

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False)


@dataclass
class LocationCard:
    """A memory card left at a location. Aggregates experiences that happened there."""

    location: str
    # One line per NPC who had an experience here: {npc}: {summary}
    entries: list[dict] | None = None  # list of {npc, summary, type, consequence, scene_break, clock_at, event_id}
    last_scene_break: int = 0
    last_clock_at: str | None = None

    def __post_init__(self):
        if self.entries is None:
            self.entries = []
        # Ensure entries is a list (handle loading from JSON where it might be null)
        if not isinstance(self.entries, list):
            self.entries = []

    def add_entry(self, exp: Experience) -> None:
        """Add an experience to this location's card."""
        self.entries.append({
            "npc": exp.npc,
            "summary": exp.summary,
            "type": exp.type,
            "consequence": exp.consequence,
            "scene_break": exp.scene_break,
            "clock_at": exp.clock_at,
            "event_id": exp.event_id,
        })
        self.last_scene_break = max(self.last_scene_break, exp.scene_break)
        if exp.clock_at:
            self.last_clock_at = exp.clock_at

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False)

    @classmethod
    def from_json(cls, data: dict) -> "LocationCard":
        return cls(
            location=data["location"],
            entries=data.get("entries"),
            last_scene_break=data.get("last_scene_break", 0),
            last_clock_at=data.get("last_clock_at"),
        )


class ExperienceStore:
    """Append-only experience log per campaign, plus location cards."""

    def __init__(self, path: Path):
        self.path = path
        self.location_path = path.parent / "location_cards.jsonl"

    def append(self, exp: Experience) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as f:
            f.write(exp.to_json() + "\n")
        # Also update the location card if this experience has a location
        if exp.location:
            self._update_location_card(exp)

    def append_many(self, exps: list[Experience]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as f:
            for exp in exps:
                f.write(exp.to_json() + "\n")
                if exp.location:
                    self._update_location_card(exp)

    def _update_location_card(self, exp: Experience) -> None:
        """Update or create a location card for this experience's location."""
        location = exp.location.strip()
        if not location:
            return
        # Load existing cards
        cards = self.load_location_cards()
        if location not in cards:
            cards[location] = LocationCard(location=location)
        cards[location].add_entry(exp)
        # Write all cards back (small file, rewrite is fine)
        self.location_path.parent.mkdir(parents=True, exist_ok=True)
        with self.location_path.open("w", encoding="utf-8") as f:
            for card in cards.values():
                f.write(card.to_json() + "\n")

    def load_all(self) -> list[Experience]:
        if not self.path.exists():
            return []
        out: list[Experience] = []
        with self.path.open("r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    data = json.loads(line)
                    out.append(Experience(**data))
                except json.JSONDecodeError:
                    continue
        return out

    def load_location_cards(self) -> dict[str, LocationCard]:
        """Load all location cards for this campaign."""
        cards: dict[str, LocationCard] = {}
        if not self.location_path.exists():
            return cards
        with self.location_path.open("r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    data = json.loads(line)
                    card = LocationCard.from_json(data)
                    cards[card.location] = card
                except json.JSONDecodeError:
                    continue
        return cards

    def get_location_card(self, location: str) -> LocationCard | None:
        """Get the card for a specific location."""
        cards = self.load_location_cards()
        return cards.get(location.strip()) if location else None

    def load_for_npc(self, npc: str, limit: int | None = None) -> list[Experience]:
        """Most recent first, filtered to one NPC."""
        all_exps = self.load_all()
        npc_exps = [e for e in all_exps if e.npc == npc]
        npc_exps.sort(key=lambda e: (e.scene_break, e.session or 0), reverse=True)
        if limit:
            npc_exps = npc_exps[:limit]
        return npc_exps

    def load_recent_for_actors(
        self, actor_names: list[str], limit_per_npc: int = 3
    ) -> dict[str, list[Experience]]:
        """Load recent experiences for a set of actors (used by status)."""
        all_exps = self.load_all()
        by_npc: dict[str, list[Experience]] = {}
        for exp in all_exps:
            if exp.npc in actor_names:
                by_npc.setdefault(exp.npc, []).append(exp)
        result: dict[str, list[Experience]] = {}
        for npc, exps in by_npc.items():
            exps.sort(key=lambda e: (e.scene_break, e.session or 0), reverse=True)
            result[npc] = exps[:limit_per_npc]
        return result


def record_experience(
    store: ExperienceStore,
    *,
    npc: str,
    scene_break: int,
    session: int | None,
    clock_at: str | None,
    clock_label: str | None,
    type: str = "direct",
    summary: str,
    event_id: str | None = None,
    flag_name: str | None = None,
    consequence: str = "low",
    witnesses: list[str] | None = None,
    source: str = "gm",
    location: str | None = None,
) -> Experience:
    """Convenience function to create and append an experience."""
    exp = Experience(
        npc=npc,
        scene_break=scene_break,
        session=session,
        clock_at=clock_at,
        clock_label=clock_label,
        type=type,
        summary=summary,
        event_id=event_id,
        flag_name=flag_name,
        consequence=consequence,
        witnesses=witnesses,
        source=source,
        location=location,
    )
    store.append(exp)
    return exp