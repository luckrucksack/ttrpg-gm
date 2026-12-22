"""Tests ensuring renderers read system data from `adventurekit.systems`."""
from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(REPO))

from adventurekit import ir, systems  # noqa: E402
from adventurekit.render import foundry  # noqa: E402


def _probe_adventure(system: str) -> ir.Adventure:
    provenance = ir.Provenance(pages=(1,), heading="Probe")
    npc = ir.NPC(
        id=ir.new_id("npc:probe"),
        name="Probe NPC",
        role="field clerk",
        description="Keeps the ledger.",
        statblock=ir.StatBlock(
            system=system,
            text="STR 12 CON 10 HP 11\nFirearms 45%",
            fields={"STR": 12, "CON": 10, "HP": 11},
            provenance=provenance,
        ),
        provenance=provenance,
    )
    scene = ir.Scene(
        id=ir.new_id("scene:probe"),
        name="Probe Room",
        summary="An empty room.",
        provenance=provenance,
    )
    return ir.Adventure(
        title="Probe",
        system=system,
        slug="probe",
        npcs=[npc],
        scenes=[scene],
    )


class TestRenderSystems(unittest.TestCase):
    def test_no_system_name_appears_under_render(self) -> None:
        render_dir = REPO / "adventurekit" / "render"
        names = set()
        for profile in systems.PROFILES:
            names.add(profile.id)
            names.add(profile.name)
            names.update(profile.aliases)
        normalised = sorted({re.sub(r"[-_]", " ", name.lower()) for name in names if name})

        hits: list[str] = []
        for path in sorted(render_dir.rglob("*.py")):
            text = re.sub(r"[-_]", " ", path.read_text(encoding="utf-8").lower())
            for name in normalised:
                if re.search(rf"\b{re.escape(name)}\b", text):
                    hits.append(f"{path.relative_to(REPO)}: {name!r}")
        self.assertEqual(hits, [], f"system names found under render/: {hits}")

    def test_the_profile_places_the_printed_numbers(self) -> None:
        profile = systems.resolve("deltagreen")
        adventure = _probe_adventure("deltagreen")
        built = foundry.build_documents(adventure, None, module_id="probe")
        actor_system = built.document["actors"][0]["system"]

        self.assertEqual(actor_system["statistics"]["str"]["value"], 12)
        self.assertEqual(actor_system["statistics"]["con"]["value"], 10)
        self.assertEqual(actor_system["health"]["max"], 11)
        self.assertEqual(actor_system["health"]["value"], 11)
        self.assertEqual(actor_system["skills"]["firearms"]["proficiency"], 45)
        self.assertEqual(actor_system[profile.role_field], "field clerk")
        self.assertIn("Keeps the ledger.", actor_system[profile.notes_field])
        self.assertIn("STR 12 CON 10 HP 11", actor_system[profile.notes_field])

    def test_a_system_with_no_stat_paths_places_nothing(self) -> None:
        adventure = _probe_adventure("generic")
        built = foundry.build_documents(adventure, None, module_id="probe")
        actor_system = built.document["actors"][0]["system"]

        self.assertEqual(actor_system, {})
        gap_reasons = " ".join(g.reason for g in built.gaps)
        self.assertIn("STR=12", gap_reasons)
        self.assertIn("CON=10", gap_reasons)
        self.assertIn("HP=11", gap_reasons)
        self.assertTrue(any("not placed" in g.what for g in built.gaps))

    def test_the_grid_comes_from_the_profile(self) -> None:
        dg_profile = systems.resolve("deltagreen")
        dg_built = foundry.build_documents(_probe_adventure("deltagreen"), None, module_id="probe")
        dg_grid = dg_built.document["scenes"][0]["grid"]
        self.assertEqual(dg_grid, dg_profile.grid)

        dnd_built = foundry.build_documents(_probe_adventure("dnd5e"), None, module_id="probe")
        dnd_grid = dnd_built.document["scenes"][0]["grid"]
        self.assertEqual(dnd_grid, systems.DEFAULT_GRID)
        self.assertNotEqual(dnd_grid, dg_profile.grid)


if __name__ == "__main__":
    unittest.main()
