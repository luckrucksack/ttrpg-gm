"""adventurekit.systems — what makes one game system different from another.

Everything that varies between game systems lives in this one file. The IR, the
stages and the backends are system-agnostic; a system profile supplies the
vocabulary the extraction prompt needs and the document types a backend has to
emit.

Adding a system means adding an entry to `PROFILES`. It does not mean touching
extraction, enrichment, or a renderer.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class SystemProfile:
    """One game system's shape."""

    id: str
    name: str
    #: Foundry's system id, when the system has one. Absent when it does not.
    foundry_system: str | None = None
    #: The character-sheet document type a stat block becomes.
    actor_type: str | None = None
    #: Types an extracted item may take, in the system's own vocabulary.
    item_types: tuple[str, ...] = ()
    #: The percentile or die-scale the printed numbers are on, for the prompt.
    scale: str = ""
    #: Stat-block guidance handed to the extraction prompt.
    statblock: str = ""
    #: Named stats a stat block is expected to print, when the system prints them.
    key_stats: tuple[str, ...] = ()
    aliases: tuple[str, ...] = field(default=())

    def prompt_block(self) -> str:
        lines = [f"Game system: {self.name} (id `{self.id}`)."]
        if self.scale:
            lines.append(f"Printed number scale: {self.scale}")
        if self.statblock:
            lines.append(self.statblock.strip())
        if self.key_stats:
            lines.append(
                "Stats a block usually prints, to look for and copy exactly: "
                + ", ".join(self.key_stats)
            )
        if self.item_types:
            lines.append("Item types this system uses: " + ", ".join(self.item_types))
        return "\n".join(lines)


DELTA_GREEN = SystemProfile(
    id="deltagreen",
    name="Delta Green",
    foundry_system="deltagreen",
    actor_type="npc",
    item_types=("weapon", "armor", "gear", "tome", "ritual", "bond", "motivation", "profession"),
    scale=(
        "attributes and skills are percentiles 1-100; attributes are sometimes printed on a "
        "3-18 scale in older material, so copy what is printed and do not convert"
    ),
    statblock=(
        "A Delta Green stat block prints attributes (STR, CON, DEX, INT, POW, CHA), derived "
        "values (HP, WP, SAN), and a skill list of name-and-percentile pairs. An NPC also often "
        "prints attacks with a percentile and a damage expression, armour as a number or a "
        "named material, and a short list of special abilities. Some published scenarios print "
        "NPCs as prose with only the skills that matter; in that case the block is prose and the "
        "fields are only the numbers the prose actually gives."
    ),
    key_stats=("STR", "CON", "DEX", "INT", "POW", "CHA", "HP", "WP", "SAN", "Bond"),
    aliases=("delta green", "dg", "deltagreen"),
)

DND5E = SystemProfile(
    id="dnd5e",
    name="Dungeons & Dragons 5th Edition",
    foundry_system="dnd5e",
    actor_type="npc",
    item_types=("weapon", "equipment", "consumable", "spell", "feat", "loot", "tool"),
    scale="attributes are 1-20 with a signed modifier; hit points are a die expression plus a flat value",
    statblock=(
        "A 5e stat block prints an Armour Class, Hit Points with its dice expression, a speed, "
        "six ability scores with modifiers and saving throws, a list of skills, senses, "
        "languages, a challenge rating, and a set of named actions. Copy every number and every "
        "dice expression exactly as printed."
    ),
    key_stats=("AC", "HP", "STR", "DEX", "CON", "INT", "WIS", "CHA", "CR"),
    aliases=("dnd5e", "5e", "d&d 5e"),
)

GENERIC = SystemProfile(
    id="generic",
    name="Generic",
    scale="unknown; copy printed numbers exactly and do not convert them",
    statblock=(
        "No system shape is known for this adventure. Record each stat block as the printed text, "
        "verbatim, with no fields lifted out of it. Do not guess at a schema."
    ),
    aliases=("generic", "system-agnostic", "agnostic"),
)

PROFILES: tuple[SystemProfile, ...] = (DELTA_GREEN, DND5E, GENERIC)


def resolve(name: str | None) -> SystemProfile:
    """Find a profile by id, alias, or Foundry system id. Unknown names fail loud."""
    if not name:
        return GENERIC
    wanted = name.strip().lower()
    for profile in PROFILES:
        if wanted == profile.id or wanted in profile.aliases:
            return profile
        if profile.foundry_system and wanted == profile.foundry_system:
            return profile
    known = ", ".join(p.id for p in PROFILES)
    raise KeyError(f"unknown game system {name!r}; known systems: {known}")


def listing() -> list[dict[str, str | None]]:
    return [
        {"id": p.id, "name": p.name, "foundry_system": p.foundry_system}
        for p in PROFILES
    ]
