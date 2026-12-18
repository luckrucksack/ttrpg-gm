"""The pipeline, end to end, against a fixture this repo wrote itself.

The fixture is `adventurekit/fixtures/lantern-keepers.md`, our own prose: three
chapters, three named people, a printed stat block each, a table, and a scene
with no map so the gap path is exercised.

The model is stubbed. Everything else is real: the real source reader, the real
IR, the real Foundry renderer, the real LevelDB pack writer, and the real
`scripts/voice-cards.py` parser reading back the card file this pipeline wrote.
A stub for the one step that needs a network, and real code for every step that
does not, is the point of the test.
"""
from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(REPO))

from adventurekit import enrich as enrich_stage  # noqa: E402
from adventurekit import ir, render, runner, systems  # noqa: E402

FIXTURE = REPO / "adventurekit" / "fixtures" / "lantern-keepers.md"
CLASSIC_LEVEL = Path(
    "/Applications/FoundryVTT.app/Contents/Resources/app/node_modules/classic-level/index.js"
)

EXTRACTION = {
    "title": "The Lantern-Keepers of Ash Harbour",
    "summary": "Three nights in a drowned harbour town whose lighthouse still shows a light.",
    "chapters": [
        {"name": "Chapter One: The Ferry", "kind": "chapter", "sort": 0,
         "provenance": {"heading": "Chapter One: The Ferry"}},
        {"name": "Chapter Two: The Lighthouse", "kind": "chapter", "sort": 1,
         "provenance": {"heading": "Chapter Two: The Lighthouse"}},
        {"name": "Chapter Three: The Third Night", "kind": "chapter", "sort": 2,
         "provenance": {"heading": "Chapter Three: The Third Night"}},
    ],
    "scenes": [
        {"name": "The Ferry Terminal", "chapter": "Chapter One: The Ferry", "kind": "location",
         "summary": "A shed with a stove and a ticket window.",
         "read_aloud": "The terminal is a shed with a stove in it.",
         "npcs": ["Marguerite Aldous"], "clues": ["A handbill says the lighthouse is closed."],
         "provenance": {"heading": "The Ferry Terminal"}},
        {"name": "The Lamp Room", "chapter": "Chapter Two: The Lighthouse", "kind": "location",
         "summary": "Empty, swept, with a chalk circle where the pedestal stood.",
         "npcs": [], "clues": ["The older circle is a tide table naming eleven dates."],
         "map": {"name": "The Lamp Room", "note": "printed as a picture",
                 "width": None, "height": None, "grid": None},
         "provenance": {"heading": "The Lamp Room"}},
        {"name": "The Mole", "chapter": "Chapter Three: The Third Night", "kind": "set-piece",
         "summary": "Where the light is seen, and where the appointment is kept.",
         "npcs": ["Callum Rennie"], "clues": ["The light shows at 1:40 and lasts eleven minutes."],
         "provenance": {"heading": "The Mole"}},
    ],
    "npcs": [
        {"name": "Marguerite Aldous", "role": "harbourmaster's widow and ticket clerk",
         "description": "Sixty-four, small, wears her late husband's oilskin.",
         "motivation": "Answers questions about the ferry and nothing else.",
         "statblock": {"system": "deltagreen",
                       "text": "STR 10 CON 11 DEX 9 INT 13 POW 15 CHA 12\nHP 10 WP 15 SAN 75\n"
                               "Skills: Alertness 45%, Bureaucracy 60%, History 55%",
                       "fields": {"STR": 10, "CON": 11, "DEX": 9, "INT": 13, "POW": 15, "CHA": 12,
                                  "HP": 10, "WP": 15, "SAN": 75},
                       "provenance": {"heading": "The Ferry Terminal"}},
         "scenes": ["The Ferry Terminal"],
         "provenance": {"heading": "The Ferry Terminal",
                        "quote": "Marguerite Aldous is the harbourmaster's widow."}},
        {"name": "Callum Rennie", "role": "the keeper who came back",
         "description": "Seventy-one, does not believe he is doing anything wrong.",
         "motivation": "He believes he is keeping an appointment.",
         "statblock": {"system": "deltagreen",
                       "text": "STR 8 CON 9 DEX 8 INT 14 POW 17 CHA 10\nHP 9 WP 17 SAN 40",
                       "fields": {"STR": 8, "CON": 9, "DEX": 8, "INT": 14, "POW": 17, "CHA": 10,
                                  "HP": 9, "WP": 17, "SAN": 40},
                       "provenance": {"heading": "The Keeper's Cottage"}},
         "scenes": ["The Mole"],
         "provenance": {"heading": "The Keeper's Cottage",
                        "quote": "He believes he is keeping an appointment."}},
    ],
    "journals": [
        {"name": "The Ferry Terminal", "chapter": "Chapter One: The Ferry", "ownership": "gm",
         "pages": [{"name": "Text", "type": "text", "sort": 0,
                    "content": "The terminal is a shed with a stove in it.",
                    "provenance": {"heading": "The Ferry Terminal"}}],
         "provenance": {"heading": "The Ferry Terminal"}},
    ],
    "items": [
        {"name": "The Notebook", "type": "gear",
         "description": "A tide table with annotations in three different inks.",
         "provenance": {"heading": "The Keeper's Cottage"}},
    ],
    "tables": [
        {"name": "The Harbour Table", "formula": "1d6",
         "entries": [{"min": 1, "max": 1, "text": "The water is a foot below the mark and dropping."},
                     {"min": 2, "max": 3, "text": "The water is at the mark."},
                     {"min": 4, "max": 5, "text": "The water is a foot above the mark."},
                     {"min": 6, "max": 6, "text": "The water is over the seawall."}],
         "provenance": {"heading": "Appendix: The Tide Table"}},
    ],
    "handouts": [
        {"name": "The Harbour Board Handbill", "kind": "text", "ownership": "all",
         "body": "THE LIGHTHOUSE IS NOT OPEN TO VISITORS. BY ORDER OF THE HARBOUR BOARD.",
         "provenance": {"heading": "The Ferry Terminal"}},
        {"name": "The Mole at Night", "kind": "image", "ownership": "all",
         "provenance": {"heading": "The Mole"}},
    ],
    "gaps": [
        {"what": "map image for the north mole", "where": "Chapter Three",
         "reason": "printed as a picture", "severity": "manual"},
    ],
}

CARDS = {
    "cards": [
        {
            "name": "Marguerite Aldous",
            "scores": {"O": 2, "C": 5, "E": 2, "A": 3, "N": 3},
            "lean": "C",
            "facets": "C5 high, O2 low",
            "tell": "she answers the question she was asked, and only that",
            "evidence": "\"She answers questions about the ferry and nothing else, and she answers "
                        "those completely.\" - The Ferry Terminal",
            "room": {
                "O": "she has sold the same crossing for thirty-one years and it is enough",
                "C": "the window is open from six in the morning until the last boat",
                "E": "the stove is lit for company, not for her",
                "A": "she is civil to a stranger and does not extend it",
                "N": "nothing has surprised her since 1994",
            },
            "delivery": {
                "Register": "harbour-board officialdom, thirty-one years of it",
                "Shape": "short complete sentences; no subordinate clauses",
                "Tells": "\"the last boat,\" \"nothing else,\" \"by order of the board\"",
                "Never": "speculates. She says she does not know.",
            },
            "note": "The module prints her role and her hours, not her manner, so O and N rest on "
                    "the shape of the work rather than on a line about her.",
        },
        {
            "name": "Callum Rennie",
            "scores": {"O": 5, "C": 4, "E": 1, "A": 4, "N": 2},
            "lean": "O",
            "facets": "O5 high, E1 low",
            "tell": "he checks the time against something that is not a clock",
            "evidence": "\"He believes he is keeping an appointment.\" - The Keeper's Cottage",
            "room": {
                "O": "he reads a tide table the way other people read a letter",
                "C": "the bed is made and the tea is a tin, not a box",
                "E": "seventy-one years and he has not once needed the village",
                "A": "he asks politely and then waits, and the waiting is the courtesy",
                "N": "he is not frightened of the water and never has been",
            },
            "delivery": {
                "Register": "an appointment-keeper, not a believer",
                "Shape": "even, unhurried, with a pause where an answer should be",
                "Habit": "answers a question with a question about the tide",
                "Never": "raises his voice. The water does not require it.",
                "Under stress": "he starts checking the time more often",
            },
            "note": "Scored off the notebook and the made bed; the module prints almost nothing "
                    "about how he speaks.",
        },
    ]
}


def stub_completer(system: str, user: str):
    """One stub, two jobs: extraction and card scoring."""
    def complete(_system_prompt: str, _user: str, **_kwargs) -> dict:
        if "voice cards" in _system_prompt.lower() or "THE FIVE AXES" in _system_prompt:
            wanted = [
                name for name in ("Marguerite Aldous", "Callum Rennie")
                if name.lower() in _user.lower()
            ]
            return {"cards": [c for c in CARDS["cards"] if c["name"] in wanted]}
        return EXTRACTION

    return complete


def load_voice_cards_tool():
    """Import the repo's existing card tool so its parser reads our output."""
    path = REPO / "scripts" / "voice-cards.py"
    spec = importlib.util.spec_from_file_location("voice_cards_tool", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    # Registered before exec: the script uses @dataclass, which looks its own
    # module up in sys.modules while the class is being built.
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class TestPipeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="adventurekit-test-")
        cls.build = Path(cls.tmp) / "build" / "lantern-keepers"
        cls.cards = Path(cls.tmp) / "campaigns" / "probe" / "npc-voices.md"
        run = runner.Runner(cls.build)
        cls.result = run.convert(
            FIXTURE,
            system="deltagreen",
            backends=("foundry", "cozyvtt"),
            cards_path=cls.cards,
            completer=stub_completer("deltagreen", ""),
        )
        cls.pipeline = run

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    # --- stage 1a --------------------------------------------------------

    def test_source_artifact_is_on_disk(self):
        pages = json.loads((self.build / "source" / "pages.json").read_text(encoding="utf-8"))
        self.assertTrue(pages, "the source stage wrote no pages")
        meta = json.loads((self.build / "source" / "source.json").read_text(encoding="utf-8"))
        self.assertEqual(meta["kind"], "markdown")
        self.assertEqual(meta["pages"], len(pages))

    # --- stage 1b --------------------------------------------------------

    def test_extraction_built_the_ir(self):
        adventure = self.result["adventure"]
        self.assertEqual(adventure.title, "The Lantern-Keepers of Ash Harbour")
        self.assertEqual(adventure.system, "deltagreen")
        self.assertEqual(len(adventure.scenes), 3)
        self.assertEqual(len(adventure.npcs), 2)
        self.assertEqual(len(adventure.tables), 1)
        self.assertEqual(adventure.validate(), [])

    def test_ir_is_on_disk_and_reloads(self):
        stored = ir.load(self.build / "extract" / "ir.json")
        self.assertEqual(stored.counts(), self.result["adventure"].counts())

    def test_provenance_survives_to_the_ir(self):
        npc = next(n for n in self.result["adventure"].npcs if n.name == "Callum Rennie")
        self.assertEqual(npc.provenance.heading, "The Keeper's Cottage")
        self.assertIn("appointment", npc.provenance.quote or "")

    def test_statblocks_are_verbatim(self):
        npc = next(n for n in self.result["adventure"].npcs if n.name == "Marguerite Aldous")
        self.assertIn("STR 10 CON 11 DEX 9", npc.statblock.text)
        self.assertEqual(npc.statblock.fields["POW"], 15)

    # --- stage 2 ---------------------------------------------------------

    def test_every_named_npc_got_a_card(self):
        cards = self.result["enrichment"].cards
        self.assertEqual({c.name for c in cards}, {"Marguerite Aldous", "Callum Rennie"})
        self.assertEqual(self.result["enrichment"].problems, [])

    def test_card_file_is_written_where_the_gm_reads_it(self):
        self.assertTrue(self.cards.exists(), "no card file was written")
        text = self.cards.read_text(encoding="utf-8")
        self.assertIn("## Callum Rennie", text)
        self.assertIn("`O5 C4 E1 A4 N2` · lean O · facets O5 high, E1 low", text)

    def test_the_existing_card_tool_parses_what_we_wrote(self):
        tool = load_voice_cards_tool()
        cards, _preamble = tool.load(self.cards)
        self.assertEqual(len(cards), 2, "voice-cards.py did not find both cards")
        problems = tool.validate(cards)
        self.assertEqual(problems, [], f"voice-cards.py rejected the generated file: {problems}")
        by_name = {c.name: c for c in cards}
        self.assertEqual(by_name["Callum Rennie"].lean, "O")
        self.assertEqual(by_name["Callum Rennie"].axes["O"], 5)
        self.assertTrue(by_name["Callum Rennie"].delivery, "delivery notes did not survive the parse")

    def test_cards_are_idempotent(self):
        before = self.cards.read_text(encoding="utf-8")
        enrich_stage.merge_card_file(self.cards, self.result["enrichment"].cards, "again")
        self.assertEqual(self.cards.read_text(encoding="utf-8"), before)

    def test_card_actor_matches_the_actor_in_the_pack(self):
        cards = self.result["enrichment"].cards
        document = self._pack_document()
        actor_ids = {a["_id"] for a in document["actors"]}
        for card in cards:
            self.assertIn(card.actor, actor_ids, f"{card.name}'s card points at no actor")

    # --- stage 3 ---------------------------------------------------------

    def _pack_document(self) -> dict:
        documents = json.loads(
            (self.build / "render" / "foundry" / "pack-documents.json").read_text(encoding="utf-8")
        )
        return next(iter(documents.values()))

    def test_module_manifest_declares_an_adventure_pack(self):
        manifest = json.loads(
            (self.build / "render" / "foundry" / "module.json").read_text(encoding="utf-8")
        )
        self.assertEqual(manifest["packs"][0]["type"], "Adventure")
        self.assertEqual(manifest["packs"][0]["path"], f"packs/{manifest['id']}")
        self.assertEqual(manifest["relationships"]["systems"][0]["id"], "deltagreen")

    def test_adventure_document_has_the_collections_foundry_reads(self):
        document = self._pack_document()
        for collection in ("actors", "combats", "items", "journal", "scenes", "tables",
                           "macros", "cards", "playlists", "folders"):
            self.assertIn(collection, document, f"Adventure document is missing {collection}")
        self.assertEqual(len(document["scenes"]), 3)
        self.assertEqual(len(document["actors"]), 2)
        self.assertEqual(len(document["tables"]), 1)

    def test_scene_has_a_level_because_v14_backgrounds_live_on_levels(self):
        scene = next(s for s in self._pack_document()["scenes"] if s["name"] == "The Lamp Room")
        self.assertEqual(len(scene["levels"]), 1)
        self.assertEqual(scene["initialLevel"], scene["levels"][0]["_id"])
        self.assertIsNone(scene["levels"][0]["background"]["src"], "no map was printed as an image")

    def test_actor_carries_the_printed_numbers(self):
        actor = next(a for a in self._pack_document()["actors"] if a["name"] == "Callum Rennie")
        self.assertEqual(actor["type"], "npc")
        self.assertEqual(actor["system"]["statistics"]["pow"]["value"], 17)
        self.assertEqual(actor["system"]["health"]["max"], 9)
        self.assertEqual(actor["system"]["wp"]["max"], 17)
        self.assertIn("STR 8 CON 9", actor["system"]["notes"])

    def test_gm_only_journal_holds_the_voice_cards(self):
        document = self._pack_document()
        journal = next(j for j in document["journal"] if j["name"].startswith("Voice Cards"))
        self.assertEqual(journal["ownership"]["default"], 0, "the card journal must be GM-only")
        self.assertEqual(len(journal["pages"]), 2)
        self.assertIn("gm-voice-cards", json.dumps(journal["pages"][0]["flags"]))

    def test_missing_map_is_recorded_not_invented(self):
        manifest = (self.build / "render" / "foundry" / "MANIFEST.md").read_text(encoding="utf-8")
        self.assertIn("What a PDF cannot give you", manifest)
        self.assertIn("walls, lights and token placement", manifest)
        gaps = json.loads((self.build / "gaps.json").read_text(encoding="utf-8"))
        self.assertTrue(any("map" in g["what"] for g in gaps))

    def test_cozyvtt_backend_rendered_from_the_same_ir(self):
        package = json.loads(
            (self.build / "render" / "cozyvtt" / "campaign-import.json").read_text(encoding="utf-8")
        )
        self.assertEqual(package["system"], "deltagreen")
        self.assertEqual(len(package["characters"]), 2)
        self.assertTrue(package["characters"][0].get("voiceCard"), "the card did not reach CozyVTT")
        self.assertTrue((self.build / "render" / "cozyvtt" / "import-plan.json").exists())

    # --- the pack is a real database -------------------------------------

    @unittest.skipUnless(
        shutil.which("node") and CLASSIC_LEVEL.exists(),
        "needs node and the classic-level that ships with Foundry",
    )
    def test_pack_reads_back_out_of_leveldb(self):
        manifest = json.loads(
            (self.build / "render" / "foundry" / "module.json").read_text(encoding="utf-8")
        )
        pack = self.build / "render" / "foundry" / manifest["packs"][0]["path"]
        self.assertTrue(pack.exists(), f"the renderer named {pack} but never wrote it")
        probe = REPO / "adventurekit" / "tests" / "read-pack.mjs"
        proc = subprocess.run(
            ["node", str(probe), str(pack)], capture_output=True, text=True, timeout=120
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        report = json.loads(proc.stdout)
        self.assertEqual(report["keys"], 1)
        self.assertTrue(report["key"].startswith("!adventures!"))
        # Two actors, three scenes, one item and one table from the fixture; three
        # journals because the fixture's journal entry, its text handout and the
        # generated voice-card journal each get one; eight folders because the
        # five type folders plus three chapter folders are all written.
        self.assertEqual(report["actors"], 2)
        self.assertEqual(report["scenes"], 3)
        self.assertEqual(report["journal"], 3)
        self.assertEqual(report["items"], 1)
        self.assertEqual(report["tables"], 1)
        self.assertEqual(report["folders"], 8)

    # --- resumability ----------------------------------------------------

    def test_second_run_reuses_the_artifacts(self):
        again = runner.Runner(self.build)
        result = again.convert(
            FIXTURE,
            system="deltagreen",
            backends=("foundry",),
            cards_path=self.cards,
            completer=stub_completer("deltagreen", ""),
        )
        status = again.status()
        self.assertEqual(result["adventure"].counts(), self.result["adventure"].counts())
        self.assertTrue(
            any(row["status"] == "reused" for row in status["stages"]),
            f"nothing was reused on the second run: {status}",
        )

    def test_systems_registry_resolves_by_alias(self):
        self.assertEqual(systems.resolve("delta green").id, "deltagreen")
        self.assertEqual(systems.resolve("DG").foundry_system, "deltagreen")
        with self.assertRaises(KeyError):
            systems.resolve("gurps")

    def test_backend_registry_lists_both(self):
        names = {item["name"] for item in render.listing()}
        self.assertEqual(names, {"foundry", "cozyvtt"})


if __name__ == "__main__":
    unittest.main()
