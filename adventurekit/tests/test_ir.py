"""The IR is a contract, so it gets tested like one.

What is checked here is the part other people depend on: that absence stays
absent through a round trip, that ids are stable, that `validate` catches the
link errors that would otherwise surface as a broken module, and that merging
two chunk extractions collapses the same person into one record.
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from adventurekit import ir  # noqa: E402


def sample() -> ir.Adventure:
    adventure = ir.Adventure(title="Probe Adventure", system="deltagreen", slug="probe-adventure")
    chapter = ir.Chapter(id=ir.new_id("chapter:one"), name="Chapter One", sort=0)
    scene = ir.Scene(
        id=ir.new_id("scene:probe"),
        name="The Probe Room",
        summary="A room.",
        chapter=chapter.id,
        clues=("A note points at the Keeper's Cottage.",),
        provenance=ir.Provenance(pages=(12,), heading="The Probe Room", quote="a room"),
    )
    npc = ir.NPC(
        id=ir.new_id("npc:keeper"),
        name="The Keeper",
        role="lighthouse keeper",
        statblock=ir.StatBlock(
            system="deltagreen",
            text="STR 10 CON 11\nHP 10",
            fields={"STR": 10, "CON": 11, "HP": 10},
            provenance=ir.Provenance(pages=(13,)),
        ),
        scenes=(scene.id,),
        provenance=ir.Provenance(pages=(13,), heading="The Keeper"),
    )
    adventure.chapters.append(chapter)
    adventure.scenes.append(scene)
    adventure.npcs.append(npc)
    adventure.journals.append(
        ir.JournalEntry(
            id=ir.new_id("journal:probe"),
            name="Probe",
            pages=(ir.JournalPage(name="Text", content="Printed words."),),
            chapter=chapter.id,
        )
    )
    adventure.tables.append(
        ir.RollTable(
            id=ir.new_id("table:probe"),
            name="Probe Table",
            formula="1d6",
            entries=(ir.TableEntry(text="One.", min=1, max=1),),
        )
    )
    return adventure


class TestRoundTrip(unittest.TestCase):
    def test_round_trip_keeps_everything(self):
        adventure = sample()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ir.json"
            ir.save(adventure, path)
            again = ir.load(path)
        self.assertEqual(again.title, adventure.title)
        self.assertEqual(again.counts(), adventure.counts())
        self.assertEqual(again.npcs[0].statblock.fields, adventure.npcs[0].statblock.fields)
        self.assertEqual(again.scenes[0].provenance.pages, (12,))

    def test_absent_stays_absent(self):
        """A field the source did not print is missing, not empty."""
        scene = ir.Scene(id="a" * 16, name="No Map Here", summary="")
        data = scene.to_dict()
        self.assertNotIn("map", data)
        self.assertNotIn("read_aloud", data)
        self.assertNotIn("chapter", data)
        self.assertNotIn("npcs", data)
        npc = ir.NPC(id="b" * 16, name="No Block")
        self.assertNotIn("statblock", npc.to_dict())
        self.assertNotIn("role", npc.to_dict())

    def test_ids_are_stable_and_foundry_shaped(self):
        first = ir.new_id("npc:The Keeper")
        second = ir.new_id("npc:The Keeper")
        self.assertEqual(first, second)
        self.assertEqual(len(first), 16)
        self.assertTrue(all(c.isalnum() for c in first))

    def test_validate_clean_on_a_complete_adventure(self):
        self.assertEqual(sample().validate(), [])

    def test_validate_catches_a_dangling_link(self):
        adventure = sample()
        adventure.scenes[0] = ir.Scene(
            id=adventure.scenes[0].id,
            name=adventure.scenes[0].name,
            summary="",
            npcs=("f" * 16,),
        )
        problems = adventure.validate()
        self.assertTrue(any("which does not exist" in p for p in problems), problems)

    def test_validate_catches_a_duplicate_id(self):
        adventure = sample()
        adventure.items.append(ir.Item(id=adventure.npcs[0].id, name="Clash", type="gear"))
        problems = adventure.validate()
        self.assertTrue(any("more than once" in p for p in problems), problems)


class TestMerge(unittest.TestCase):
    def test_same_person_in_two_chunks_becomes_one_record(self):
        first = ir.Adventure(title="Probe", system="deltagreen")
        second = ir.Adventure(title="Probe", system="deltagreen")
        for target, role in ((first, "keeper"), (second, "keeper, again")):
            target.npcs.append(
                ir.NPC(id=ir.new_id("npc:The Keeper"), name="The Keeper", role=role)
            )
        merged = ir.merge(first, second)
        self.assertEqual(len(merged.npcs), 1)
        self.assertEqual(merged.npcs[0].role, "keeper, again", "reading order should win")

    def test_gaps_are_kept_from_both(self):
        first = ir.Adventure(title="Probe")
        first.add_gap("map for the mole", "p.4", "not printed")
        second = ir.Adventure(title="Probe")
        second.add_gap("art for the ferry", "p.2", "shipped as a picture")
        merged = ir.merge(first, second)
        self.assertEqual(len(merged.gaps), 2)


class TestSerialisation(unittest.TestCase):
    def test_json_is_serialisable_and_stable(self):
        adventure = sample()
        first = json.dumps(adventure.to_dict(), sort_keys=True)
        second = json.dumps(ir.Adventure.from_dict(adventure.to_dict()).to_dict(), sort_keys=True)
        self.assertEqual(first, second)


if __name__ == "__main__":
    unittest.main()
