"""NPC experience log with surprise-based encoding, memory evolution, and retrieval.

Each experience is a GM-authored record attached to an NPC at the moment an
event fires or a flag is set. Experiences are scored for surprise (novelty
relative to the NPC's expectation model), and high-surprise experiences are
retained durably. The system supports trigger-based retrieval and periodic
reflection to evolve NPC beliefs and relationships.

Files per campaign:
- experiences.jsonl: append-only experience records
- location_cards.jsonl: aggregated memories by location
- npc_profiles.jsonl: expectation models and evolved beliefs per NPC
"""

from __future__ import annotations

import json
from dataclasses import dataclass, asdict, field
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

    # surprise scoring (0-100, higher = more surprising/novel for this NPC)
    surprise_score: int = 50

    # where it happened (for location cards)
    location: str | None = None

    # witnesses / provenance
    witnesses: list[str] | None = None  # other NPCs who also saw it
    source: str = "gm"  # gm | reaction | convergence | reflection

    def __post_init__(self):
        if self.type not in EXPERIENCE_TYPES:
            raise ValueError(f"type must be one of {EXPERIENCE_TYPES}, got {self.type!r}")
        if self.consequence not in ("low", "medium", "high"):
            raise ValueError(f"consequence must be low/medium/high, got {self.consequence!r}")
        if not 0 <= self.surprise_score <= 100:
            raise ValueError(f"surprise_score must be 0-100, got {self.surprise_score}")
        if self.witnesses is None:
            self.witnesses = []

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False)


@dataclass
class LocationCard:
    """A memory card left at a location. Aggregates experiences that happened there."""

    location: str
    entries: list[dict] | None = None
    last_scene_break: int = 0
    last_clock_at: str | None = None

    def __post_init__(self):
        if self.entries is None:
            self.entries = []
        if not isinstance(self.entries, list):
            self.entries = []

    def add_entry(self, exp: Experience) -> None:
        self.entries.append({
            "npc": exp.npc,
            "summary": exp.summary,
            "type": exp.type,
            "consequence": exp.consequence,
            "surprise_score": exp.surprise_score,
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


@dataclass
class NPCProfile:
    """Expectation model and evolved beliefs for one NPC."""

    npc: str
    # What this NPC considers normal (free text, GM-authored)
    baseline: str = ""
    # Key relationships: {target_npc: {sentiment: -100..100, trust: -100..100, notes: str}}
    relationships: dict[str, dict] = field(default_factory=dict)
    # Beliefs about the world: {topic: {belief: str, confidence: 0-100, source_experience_ids: [...]}}
    beliefs: dict[str, dict] = field(default_factory=dict)
    # Grudges/obligations: list of {target, type, intensity, since_scene_break, note}
    grudges: list[dict] = field(default_factory=list)
    # Forgotten peripheral details (low-surprise experiences that faded)
    forgotten_count: int = 0
    # Last reflection scene break
    last_reflection_break: int = 0

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False)

    @classmethod
    def from_json(cls, data: dict) -> "NPCProfile":
        return cls(
            npc=data["npc"],
            baseline=data.get("baseline", ""),
            relationships=data.get("relationships", {}),
            beliefs=data.get("beliefs", {}),
            grudges=data.get("grudges", []),
            forgotten_count=data.get("forgotten_count", 0),
            last_reflection_break=data.get("last_reflection_break", 0),
        )


class ExperienceStore:
    """Append-only experience log per campaign, plus location cards and NPC profiles."""

    def __init__(self, path: Path):
        self.path = path
        self.location_path = path.parent / "location_cards.jsonl"
        self.profile_path = path.parent / "npc_profiles.jsonl"

    def append(self, exp: Experience) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as f:
            f.write(exp.to_json() + "\n")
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
        location = exp.location.strip()
        if not location:
            return
        cards = self.load_location_cards()
        if location not in cards:
            cards[location] = LocationCard(location=location)
        cards[location].add_entry(exp)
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
        cards = self.load_location_cards()
        return cards.get(location.strip()) if location else None

    def load_npc_profiles(self) -> dict[str, NPCProfile]:
        profiles: dict[str, NPCProfile] = {}
        if not self.profile_path.exists():
            return profiles
        with self.profile_path.open("r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    data = json.loads(line)
                    profile = NPCProfile.from_json(data)
                    profiles[profile.npc] = profile
                except json.JSONDecodeError:
                    continue
        return profiles

    def save_npc_profile(self, profile: NPCProfile) -> None:
        profiles = self.load_npc_profiles()
        profiles[profile.npc] = profile
        self.profile_path.parent.mkdir(parents=True, exist_ok=True)
        with self.profile_path.open("w", encoding="utf-8") as f:
            for p in profiles.values():
                f.write(p.to_json() + "\n")

    def get_npc_profile(self, npc: str) -> NPCProfile:
        profiles = self.load_npc_profiles()
        if npc not in profiles:
            profiles[npc] = NPCProfile(npc=npc)
            self.save_npc_profile(profiles[npc])
        return profiles[npc]

    def load_for_npc(self, npc: str, limit: int | None = None) -> list[Experience]:
        all_exps = self.load_all()
        npc_exps = [e for e in all_exps if e.npc == npc]
        npc_exps.sort(key=lambda e: (e.scene_break, e.session or 0), reverse=True)
        if limit:
            npc_exps = npc_exps[:limit]
        return npc_exps

    def load_recent_for_actors(
        self, actor_names: list[str], limit_per_npc: int = 3
    ) -> dict[str, list[Experience]]:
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

    # Surprise scoring: compare new experience to NPC's existing experiences
    def compute_surprise_score(self, npc: str, summary: str, type: str) -> int:
        """Heuristic surprise score based on novelty for this NPC."""
        profile = self.get_npc_profile(npc)
        existing = self.load_for_npc(npc)

        # Base score by type
        type_base = {
            "direct": 60,
            "hearsay": 40,
            "inference": 50,
            "emotional": 70,
            "action_consequence": 80,
        }.get(type, 50)

        # If NPC has no baseline, everything is surprising
        if not profile.baseline and not existing:
            return min(100, type_base + 20)

        # Check for similar summaries (simple keyword overlap)
        summary_words = set(summary.lower().split())
        max_overlap = 0
        for exp in existing[:20]:  # Check recent 20
            exp_words = set(exp.summary.lower().split())
            overlap = len(summary_words & exp_words) / max(1, len(summary_words | exp_words))
            max_overlap = max(max_overlap, overlap)

        # High overlap = low surprise
        surprise = int(type_base * (1 - max_overlap * 0.7))

        # Emotional/consequential experiences are more surprising
        if type in ("emotional", "action_consequence"):
            surprise = min(100, surprise + 15)

        return max(10, surprise)  # Floor at 10

    # Retrieval: trigger-based, returns experiences relevant to a scene
    def retrieve_for_scene(
        self,
        location: str | None,
        present_actors: list[str],
        active_flags: list[str],
        limit_per_npc: int = 3,
        min_surprise: int = 0,
    ) -> dict[str, list[Experience]]:
        """Retrieve experiences relevant to the current scene."""
        all_exps = self.load_all()
        relevant: dict[str, list[Experience]] = {}

        # 1. Location-based: experiences at this location
        if location:
            card = self.get_location_card(location)
            if card:
                for entry in card.entries:
                    npc = entry["npc"]
                    if npc not in relevant:
                        relevant[npc] = []
                    # Find full experience
                    for exp in all_exps:
                        if exp.npc == npc and exp.event_id == entry.get("event_id"):
                            if exp.surprise_score >= min_surprise:
                                relevant[npc].append(exp)
                            break

        # 2. Actor-based: experiences of actors present
        for npc in present_actors:
            if npc not in relevant:
                relevant[npc] = []
            npc_exps = [e for e in all_exps if e.npc == npc and e.surprise_score >= min_surprise]
            npc_exps.sort(key=lambda e: (e.scene_break, e.session or 0), reverse=True)
            relevant[npc].extend(npc_exps[:limit_per_npc])

        # 3. Flag-based: experiences linked to active flags
        for exp in all_exps:
            if exp.flag_name in active_flags and exp.surprise_score >= min_surprise:
                if exp.npc not in relevant:
                    relevant[exp.npc] = []
                relevant[exp.npc].append(exp)

        # Deduplicate and limit
        for npc, exps in relevant.items():
            seen = set()
            unique = []
            for exp in exps:
                key = (exp.event_id, exp.flag_name, exp.summary)
                if key not in seen:
                    seen.add(key)
                    unique.append(exp)
            unique.sort(key=lambda e: (e.scene_break, e.session or 0), reverse=True)
            relevant[npc] = unique[:limit_per_npc]

        return relevant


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
    surprise_score: int | None = None,
) -> Experience:
    """Create and append an experience, computing surprise if not provided."""
    if surprise_score is None:
        surprise_score = store.compute_surprise_score(npc, summary, type)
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
        surprise_score=surprise_score,
        witnesses=witnesses,
        source=source,
        location=location,
    )
    store.append(exp)
    return exp