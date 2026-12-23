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

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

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

    def test_same_id_in_two_collections_keeps_both_records(self):
        """A record is not dropped because another collection reused its id."""
        shared = ir.new_id("clash")
        first = ir.Adventure(title="Probe")
        first.npcs.append(ir.NPC(id=shared, name="The Keeper", role="keeper"))
        second = ir.Adventure(title="Probe")
        second.items.append(ir.Item(id=shared, name="Lamp", type="gear"))

        merged = ir.merge(first, second)

        self.assertEqual(len(merged.npcs), 1)
        self.assertEqual(len(merged.items), 1)
        self.assertEqual(merged.npcs[0].name, "The Keeper")
        self.assertEqual(merged.items[0].name, "Lamp")
        self.assertIn("more than once", " ".join(merged.validate()))

    def test_a_stat_block_survives_a_later_bare_mention(self):
        nid = ir.new_id("npc:The Keeper")
        block = ir.StatBlock(
            system="deltagreen",
            text="STR 10 HP 10",
            fields={"STR": 10, "HP": 10},
            provenance=ir.Provenance(pages=(2,), kind=ir.PRINTED),
        )
        first = ir.Adventure(title="Probe", system="deltagreen")
        first.npcs.append(
            ir.NPC(
                id=nid,
                name="The Keeper",
                role="lighthouse keeper",
                description="Weathered and quiet.",
                motivation="Keep the light burning.",
                statblock=block,
                provenance=ir.Provenance(pages=(2,), kind=ir.PRINTED),
            )
        )
        second = ir.Adventure(title="Probe", system="deltagreen")
        second.npcs.append(ir.NPC(id=nid, name="The Keeper"))

        merged = ir.merge(first, second)
        self.assertEqual(len(merged.npcs), 1)
        npc = merged.npcs[0]
        self.assertEqual(npc.role, "lighthouse keeper")
        self.assertEqual(npc.description, "Weathered and quiet.")
        self.assertEqual(npc.motivation, "Keep the light burning.")
        self.assertEqual(npc.statblock, block)
        self.assertEqual(npc.statblock.fields, {"STR": 10, "HP": 10})

    def test_a_later_bare_mention_does_not_clear_the_scene_list(self):
        nid = ir.new_id("npc:The Keeper")
        sid = ir.new_id("scene:Lighthouse")
        first = ir.Adventure(title="Probe", system="deltagreen")
        first.npcs.append(ir.NPC(id=nid, name="The Keeper", scenes=()))
        second = ir.Adventure(title="Probe", system="deltagreen")
        second.scenes.append(
            ir.Scene(
                id=sid,
                name="Lighthouse",
                summary="A stone tower.",
                npcs=(nid, nid, ir.new_id("npc:ghost")),
            )
        )
        second.npcs.append(ir.NPC(id=nid, name="The Keeper"))

        merged = ir.merge(first, second)
        self.assertEqual(len(merged.npcs), 1)
        self.assertEqual(merged.npcs[0].scenes, (sid,))

    def test_a_later_detail_refines_an_earlier_one(self):
        nid = ir.new_id("npc:The Keeper")
        first = ir.Adventure(title="Probe", system="deltagreen")
        first.npcs.append(
            ir.NPC(
                id=nid,
                name="The Keeper",
                role="lighthouse keeper",
                description="First pass.",
                motivation="Guard the lens.",
            )
        )
        second = ir.Adventure(title="Probe", system="deltagreen")
        second.npcs.append(
            ir.NPC(
                id=nid,
                name="The Keeper",
                description="Second pass, more detail.",
                motivation="   ",
            )
        )

        merged = ir.merge(first, second)
        npc = merged.npcs[0]
        self.assertEqual(npc.description, "Second pass, more detail.")
        self.assertEqual(npc.role, "lighthouse keeper")
        self.assertEqual(npc.motivation, "Guard the lens.")

    def test_a_printed_stat_block_is_not_replaced_by_an_empty_one(self):
        nid = ir.new_id("npc:The Keeper")
        printed = ir.StatBlock(
            system="deltagreen",
            text="STR 10 HP 10",
            fields={"STR": 10, "HP": 10},
            provenance=ir.Provenance(pages=(3,), kind=ir.PRINTED),
        )
        empty = ir.StatBlock(
            system="generic",
            text="   ",
            fields={},
            provenance=ir.Provenance(pages=(9,), kind=ir.PRINTED),
        )
        first = ir.Adventure(title="Probe", system="deltagreen")
        first.npcs.append(ir.NPC(id=nid, name="The Keeper", statblock=printed))
        second = ir.Adventure(title="Probe", system="deltagreen")
        second.npcs.append(ir.NPC(id=nid, name="The Keeper", statblock=empty))

        merged = ir.merge(first, second)
        self.assertEqual(merged.npcs[0].statblock, printed)

    def test_both_stat_blocks_merge_text_and_fields(self):
        nid = ir.new_id("npc:The Keeper")
        first = ir.Adventure(title="Probe", system="deltagreen")
        first.npcs.append(
            ir.NPC(
                id=nid,
                name="The Keeper",
                statblock=ir.StatBlock(
                    system="deltagreen",
                    text="STR 10 HP 10",
                    fields={"STR": 10, "HP": 10, "SAN": 0},
                    provenance=ir.Provenance(pages=(3,), kind=ir.PRINTED),
                ),
            )
        )
        second = ir.Adventure(title="Probe", system="deltagreen")
        second.npcs.append(
            ir.NPC(
                id=nid,
                name="The Keeper",
                statblock=ir.StatBlock(
                    system="deltagreen",
                    text="STR 12 DEX 9",
                    fields={"STR": 12, "DEX": 9, "SAN": None},
                    provenance=ir.Provenance(pages=(14,), kind=ir.PRINTED),
                ),
            )
        )

        merged = ir.merge(first, second)
        sb = merged.npcs[0].statblock
        self.assertEqual(sb.text, "STR 12 DEX 9")
        self.assertEqual(sb.fields, {"STR": 12, "HP": 10, "SAN": 0, "DEX": 9})
        self.assertEqual(sb.provenance, ir.Provenance(pages=(3,), kind=ir.PRINTED))

    def test_sequence_fields_and_nested_map_merge(self):
        sid = ir.new_id("scene:Dock")
        jid = ir.new_id("journal:Log")
        tid = ir.new_id("table:Weather")
        first = ir.Adventure(title="Probe", system="deltagreen")
        first.scenes.append(
            ir.Scene(
                id=sid,
                name="Dock",
                summary="Wet wood.",
                npcs=("n1", "n2"),
                clues=("c1",),
                map=ir.MapRef(name="Dock Map", image="maps/dock.webp", width=800),
            )
        )
        first.journals.append(
            ir.JournalEntry(
                id=jid,
                name="Log",
                pages=(
                    ir.JournalPage(name="Day 1", content="Calm."),
                    ir.JournalPage(name="Day 2", content="Fog."),
                ),
            )
        )
        first.tables.append(
            ir.RollTable(
                id=tid,
                name="Weather",
                entries=(
                    ir.TableEntry(text="Rain", min=1, max=2),
                    ir.TableEntry(text="Clear", min=3, max=4),
                ),
            )
        )
        second = ir.Adventure(title="Probe", system="deltagreen")
        second.scenes.append(
            ir.Scene(
                id=sid,
                name="Dock",
                summary="",
                npcs=("n2", "n3"),
                clues=("c2", "c1"),
                map=ir.MapRef(name="Dock Map", height=600),
            )
        )
        second.journals.append(
            ir.JournalEntry(
                id=jid,
                name="Log",
                pages=(
                    ir.JournalPage(name="Day 1", content="Storm."),
                    ir.JournalPage(name="Day 3", content="Snow."),
                ),
            )
        )
        second.tables.append(
            ir.RollTable(
                id=tid,
                name="Weather",
                entries=(
                    ir.TableEntry(text="Rain", min=1, max=3),
                    ir.TableEntry(text="Gale", min=5, max=6),
                ),
            )
        )

        merged = ir.merge(first, second)
        scene = merged.scenes[0]
        self.assertEqual(scene.summary, "Wet wood.")
        self.assertEqual(scene.npcs, ("n1", "n2", "n3"))
        self.assertEqual(scene.clues, ("c1", "c2"))
        self.assertEqual(scene.map.image, "maps/dock.webp")
        self.assertEqual(scene.map.width, 800)
        self.assertEqual(scene.map.height, 600)

        pages = merged.journals[0].pages
        self.assertEqual([(p.name, p.content) for p in pages], [("Day 1", "Storm."), ("Day 2", "Fog."), ("Day 3", "Snow.")])

        entries = merged.tables[0].entries
        self.assertEqual([(e.text, e.min, e.max) for e in entries], [("Rain", 1, 3), ("Clear", 3, 4), ("Gale", 5, 6)])

    def test_two_rows_that_share_text_are_still_two_rows(self):
        tid = ir.new_id("table:Weather")
        first = ir.Adventure(title="Probe")
        first.tables.append(
            ir.RollTable(id=tid, name="Weather",
                         entries=(ir.TableEntry(text="Nothing happens.", min=1, max=5),))
        )
        second = ir.Adventure(title="Probe")
        second.tables.append(
            ir.RollTable(id=tid, name="Weather",
                         entries=(ir.TableEntry(text="Nothing happens.", min=16, max=20),))
        )
        entries = ir.merge(first, second).tables[0].entries
        self.assertEqual([(e.text, e.min, e.max) for e in entries],
                         [("Nothing happens.", 1, 5), ("Nothing happens.", 16, 20)])

    def test_provenance_fills_gaps_and_prefers_printed(self):
        nid = ir.new_id("npc:Keeper")
        first = ir.Adventure(title="Probe")
        first.npcs.append(ir.NPC(
            id=nid, name="Keeper",
            provenance=ir.Provenance(pages=(4,), heading="The Keeper", kind=ir.INFERRED)))
        second = ir.Adventure(title="Probe")
        second.npcs.append(ir.NPC(
            id=nid, name="Keeper",
            provenance=ir.Provenance(pages=(9,), quote="a printed line", kind=ir.PRINTED)))
        merged = ir.merge(first, second).npcs[0].provenance
        self.assertEqual(merged.pages, (4,), "the earlier page stands")
        self.assertEqual(merged.heading, "The Keeper", "the heading is not dropped")
        self.assertEqual(merged.quote, "a printed line", "the later quote fills the gap")
        self.assertEqual(merged.kind, ir.PRINTED, "printed outranks inferred")

    def test_authors_from_both_chunks_are_kept(self):
        first = ir.Adventure(title="Probe", authors=("Ann Author",))
        second = ir.Adventure(title="Probe", authors=("Bo Writer", "Ann Author"))
        self.assertEqual(ir.merge(first, second).authors, ("Ann Author", "Bo Writer"))

    def test_provenance_keeps_earlier_unless_later_is_more_specific(self):
        nid1 = ir.new_id("npc:one")
        nid2 = ir.new_id("npc:two")
        nid3 = ir.new_id("npc:three")
        first = ir.Adventure(title="Probe")
        first.npcs.extend([
            ir.NPC(id=nid1, name="One", provenance=ir.Provenance(kind=ir.INFERRED)),
            ir.NPC(id=nid2, name="Two", provenance=ir.Provenance(kind=ir.INFERRED)),
            ir.NPC(id=nid3, name="Three", provenance=ir.Provenance(pages=(2,), kind=ir.PRINTED)),
        ])
        second = ir.Adventure(title="Probe")
        second.npcs.extend([
            ir.NPC(id=nid1, name="One", provenance=ir.Provenance(pages=(5,), kind=ir.INFERRED)),
            ir.NPC(id=nid2, name="Two", provenance=ir.Provenance(kind=ir.PRINTED)),
            ir.NPC(id=nid3, name="Three", provenance=ir.Provenance(pages=(9,), kind=ir.PRINTED)),
        ])

        merged = ir.merge(first, second)
        by_id = {n.id: n for n in merged.npcs}
        # The pages come from whichever record has them and the kind from the more
        # specific one, so the merged location is the union of both.
        self.assertEqual(by_id[nid1].provenance.pages, (5,))
        self.assertEqual(by_id[nid1].provenance.kind, ir.INFERRED)
        self.assertEqual(by_id[nid2].provenance.kind, ir.PRINTED)
        self.assertEqual(by_id[nid3].provenance.pages, (2,))
        self.assertEqual(by_id[nid3].provenance.kind, ir.PRINTED)

    def test_existing_npc_scenes_survive_and_empty_map_does_not_clear(self):
        nid = ir.new_id("npc:The Keeper")
        s1 = ir.new_id("scene:Cottage")
        s2 = ir.new_id("scene:Pier")
        first = ir.Adventure(title="Probe", system="deltagreen")
        first.npcs.append(ir.NPC(id=nid, name="The Keeper", scenes=(s1,)))
        first.scenes.append(ir.Scene(id=s1, name="Cottage", summary="Small.", map=ir.MapRef(name="Cottage", image="c.webp")))
        second = ir.Adventure(title="Probe", system="deltagreen")
        second.npcs.append(ir.NPC(id=nid, name="The Keeper", scenes=()))
        second.scenes.append(ir.Scene(id=s1, name="Cottage", summary="", map=ir.MapRef(name="   ")))
        second.scenes.append(ir.Scene(id=s2, name="Pier", summary="Long.", npcs=(nid,)))

        merged = ir.merge(first, second)
        self.assertEqual(merged.npcs[0].scenes, (s1, s2))
        self.assertEqual(merged.find_scene(s1).map.image, "c.webp")


class TestSerialisation(unittest.TestCase):
    def test_json_is_serialisable_and_stable(self):
        adventure = sample()
        first = json.dumps(adventure.to_dict(), sort_keys=True)
        second = json.dumps(ir.Adventure.from_dict(adventure.to_dict()).to_dict(), sort_keys=True)
        self.assertEqual(first, second)


if __name__ == "__main__":
    unittest.main()
