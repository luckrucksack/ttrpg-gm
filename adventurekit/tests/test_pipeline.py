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

import copy
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(REPO))

from adventurekit import enrich as enrich_stage  # noqa: E402
from adventurekit import extract as extract_stage  # noqa: E402
from adventurekit import ir, llm, render, runner, systems  # noqa: E402
from adventurekit import source as source_stage  # noqa: E402
from adventurekit import cli  # noqa: E402
from adventurekit.inbox import _lock as inbox_lock, load_config  # noqa: E402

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
        cls.foundry = next(r for r in cls.result["results"] if r.backend == "foundry")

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
        self.assertEqual(manifest["relationships"]["systems"][0]["id"], "deltagreen")
        if not self.foundry.complete:
            # No Foundry library on this machine, so no pack. The manifest must not
            # claim one (a declared pack with no directory behind it is a broken
            # pack in Foundry's own list) and the reason has to be recorded rather
            # than inferred from a missing file.
            self.assertNotIn("packs", manifest)
            self.assertTrue(
                any("classic-level" in w for w in self.foundry.warnings), self.foundry.warnings
            )
            self.assertTrue(
                any("compendium pack" in g.what for g in self.foundry.gaps), self.foundry.gaps
            )
            return
        self.assertEqual(manifest["packs"][0]["type"], "Adventure")
        self.assertEqual(manifest["packs"][0]["path"], f"packs/{manifest['id']}")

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
        if not self.foundry.complete:
            self.skipTest(f"no pack was written: {self.foundry.warnings}")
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


EMPTY_EXTRACTION = {
    "title": "",
    "chapters": [],
    "scenes": [],
    "npcs": [],
    "journals": [],
    "items": [],
    "tables": [],
    "handouts": [],
    "gaps": [],
}


class TestFailuresAreReported(unittest.TestCase):
    """What happens when a stage does less than the whole job.

    The bug these exist for: a chunk whose answer came back unparseable was
    recorded in `problems`, dropped, and the run still reported `done` — an empty
    adventure that the drop folder moved into `done/` as though it were finished.
    Every test here asserts the opposite: the hole is named, the stage is not
    `done`, and the caller is told it may not treat the result as success.
    """

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="adventurekit-fail-")
        self.build = Path(self.tmp) / "build" / "lantern-keepers"

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _convert(self, completer, backends=("cozyvtt",)):
        run = runner.Runner(self.build)
        result = run.convert(
            FIXTURE, system="deltagreen", backends=backends, completer=completer
        )
        return run, result

    def test_a_chunk_that_never_answers_is_a_hole_not_an_empty_adventure(self):
        calls = []

        def always_fails(_system_prompt, _user, **_kwargs):
            calls.append(1)
            raise llm.LlmError("the model returned something that is not JSON at all")

        run, result = self._convert(always_fails)
        self.assertFalse(result["ok"], "a run with no extraction reported success")
        self.assertIn("extract", result["incomplete"])
        self.assertEqual(run.stage_state("extract"), "partial")
        failed = run.state["stages"]["extract"]["detail"]["failed"]
        self.assertEqual(len(failed), 1, f"the failed chunk was not named: {failed}")
        self.assertEqual(len(calls), 3, "the chunk was not retried before being called a hole")

    def test_a_failed_chunk_is_named_in_the_gap_manifest(self):
        def always_fails(_system_prompt, _user, **_kwargs):
            raise llm.LlmError("boom")

        run, _result = self._convert(always_fails)
        gaps = json.loads((self.build / "gaps.json").read_text(encoding="utf-8"))
        self.assertTrue(
            any("everything printed on" in g["what"] for g in gaps),
            f"the hole never reached the gap manifest: {gaps}",
        )
        self.assertIn("everything printed on", (self.build / "GAPS.md").read_text(encoding="utf-8"))

    def test_json_that_describes_nothing_is_a_hole_too(self):
        def says_nothing(_system_prompt, _user, **_kwargs):
            return dict(EMPTY_EXTRACTION)

        run, result = self._convert(says_nothing)
        self.assertFalse(result["ok"], "an empty extraction reported success")
        self.assertEqual(run.stage_state("extract"), "partial")
        self.assertTrue(
            any("no records at all" in p for p in run.state["stages"]["extract"]["detail"]["problems"]),
            run.state["stages"]["extract"]["detail"],
        )

    def test_a_retry_that_succeeds_leaves_no_hole(self):
        attempts = {"n": 0}

        def flaky(system_prompt, user, **kwargs):
            # Only the extraction calls are counted; the card calls go straight
            # through, so the count is extraction attempts and not model calls.
            if "voice cards" not in system_prompt.lower() and "THE FIVE AXES" not in system_prompt:
                attempts["n"] += 1
                if attempts["n"] == 1:
                    raise llm.LlmError("first answer was malformed")
            return stub_completer(system_prompt, user)(system_prompt, user, **kwargs)

        run, result = self._convert(flaky)
        self.assertEqual(attempts["n"], 2, "the retry did not happen")
        self.assertTrue(result["ok"], f"a recovered chunk still counted as a hole: {result['incomplete']}")
        self.assertEqual(run.state["stages"]["extract"]["detail"]["failed"], [])

    def test_a_card_the_checker_refuses_is_not_written_and_is_named(self):
        def flat_cards(system_prompt, user, **_kwargs):
            # deepcopy: the stub's card dicts are shared module state, and this test
            # is about to change them.
            data = copy.deepcopy(stub_completer(system_prompt, user)(system_prompt, user))
            for card in data.get("cards") or []:
                # Every axis 3: the card says nothing about the person, which is the
                # one thing check_cards refuses outright.
                card["scores"] = {axis: 3 for axis in "OCEAN"}
            return data

        cards_path = Path(self.tmp) / "campaigns" / "probe" / "npc-voices.md"
        run = runner.Runner(self.build)
        result = run.convert(
            FIXTURE,
            system="deltagreen",
            backends=("cozyvtt",),
            cards_path=cards_path,
            completer=flat_cards,
        )
        enrichment = result["enrichment"]
        self.assertEqual(enrichment.cards, [], "a card the checker refused was kept")
        self.assertEqual(
            sorted(enrichment.failed_cards), ["Callum Rennie", "Marguerite Aldous"]
        )
        self.assertFalse(result["ok"])
        self.assertIn("enrich", result["incomplete"])
        self.assertFalse(cards_path.exists(), "a refused card was written to the campaign file")
        self.assertTrue(
            any("all five axes are 3" in p for p in enrichment.problems), enrichment.problems
        )

    def test_an_unbuildable_pack_is_recorded_not_raised(self):
        # Point the pack writer at a library that is not there. This is the CI
        # runner's situation reproduced on a machine that has Foundry installed.
        missing = Path(self.tmp) / "no-such-classic-level.js"
        run = runner.Runner(self.build)
        old = os.environ.get("FOUNDRY_CLASSIC_LEVEL")
        os.environ["FOUNDRY_CLASSIC_LEVEL"] = str(missing)
        try:
            result = run.convert(
                FIXTURE,
                system="deltagreen",
                backends=("foundry",),
                completer=stub_completer("deltagreen", ""),
            )
        finally:
            if old is None:
                os.environ.pop("FOUNDRY_CLASSIC_LEVEL", None)
            else:
                os.environ["FOUNDRY_CLASSIC_LEVEL"] = old

        rendered = result["results"][0]
        self.assertFalse(rendered.complete)
        manifest = json.loads(
            (self.build / "render" / "foundry" / "module.json").read_text(encoding="utf-8")
        )
        self.assertNotIn("packs", manifest, "the manifest claims a pack nobody wrote")
        self.assertTrue(
            any("compendium pack" in g.what for g in rendered.gaps), rendered.gaps
        )
        self.assertTrue(
            any("no-such-classic-level" in w for w in rendered.warnings),
            f"the warning does not name the missing library: {rendered.warnings}",
        )
        # The documents survive, so the work is not lost with the pack.
        self.assertTrue((self.build / "render" / "foundry" / "pack-documents.json").exists())
        self.assertIn("render", result["incomplete"])


class TestInboxLock(unittest.TestCase):
    """Two runs over one inbox must not overlap.

    launchd fires the watcher on a directory change, and moving a converted file
    into `done/` is a directory change, so a second run starting while the first
    is still working is the normal case rather than a rare one. Observed live: the
    watcher and a hand-run command both converted the same PDF and the second died
    in `shutil.move` with FileNotFoundError because the first had already moved it.

    Two real processes, because that is the situation: a lock held in one process
    proves nothing about another.
    """

    def test_two_runs_do_not_overlap(self):
        tmp = Path(tempfile.mkdtemp(prefix="adventurekit-lock-"))
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        inbox = tmp / "inbox"
        inbox.mkdir()
        trace = tmp / "trace.txt"
        repo = Path(__file__).resolve().parents[2]
        # Built by concatenation rather than dedent: the indentation of a
        # triple-quoted block inside an f-string inside a test method is a
        # guessing game, and a holder that does not run proves nothing.
        holder = (
            "import sys, time\n"
            "from pathlib import Path\n"
            f"sys.path.insert(0, {str(repo)!r})\n"
            "from adventurekit.inbox import _lock\n"
            f"with _lock(Path({str(inbox)!r})):\n"
            f"    with open({str(trace)!r}, 'a') as fh:\n"
            "        fh.write('start\\n')\n"
            "    time.sleep(1.0)\n"
            f"    with open({str(trace)!r}, 'a') as fh:\n"
            "        fh.write('end\\n')\n"
        )
        procs = [
            subprocess.Popen([sys.executable, "-c", holder], stderr=subprocess.PIPE, text=True)
            for _ in range(2)
        ]
        for proc in procs:
            _out, err = proc.communicate(timeout=120)
            self.assertEqual(proc.returncode, 0, f"a lock holder failed: {err}")

        events = trace.read_text(encoding="utf-8").split()
        self.assertEqual(events, ["start", "end", "start", "end"],
                         f"the two runs overlapped: {events}")

    def test_the_lock_file_is_not_in_the_watched_directory(self):
        # A lock file inside `inbox/` would change the watched directory and start
        # another run, which would take the lock, which would change the directory.
        tmp = Path(tempfile.mkdtemp(prefix="adventurekit-lock-"))
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        inbox = tmp / "inbox"
        inbox.mkdir()
        with inbox_lock(inbox):
            self.assertEqual([p.name for p in inbox.iterdir()], [])
        self.assertTrue((tmp / ".inbox.lock").exists())



class InboxConfig(unittest.TestCase):
    """The config files lose only to a flag the operator actually typed.

    The inbox subcommand's `--system` carried an argparse default of "generic",
    and `load_config` lets the command line beat the config files, so every
    unattended run extracted as generic no matter what `adventures/inbox.json`
    or `adventures/inbox.local.json` said. The default is None now; this is the
    check that keeps it that way.
    """

    def test_the_inbox_system_flag_has_no_default(self):
        args = cli.build_parser().parse_args(["inbox"])
        self.assertIsNone(
            args.system,
            "a default on inbox --system is read as the operator choosing it, "
            "which silently overrides both config files",
        )

    def test_the_local_config_overrides_the_repo_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            inbox = Path(tmp) / "adventures" / "inbox"
            inbox.mkdir(parents=True)
            (inbox.parent / "inbox.json").write_text(json.dumps({"system": "generic"}))
            (inbox.parent / "inbox.local.json").write_text(
                json.dumps({"system": "dnd5e", "campaign": "eberron"})
            )
            config = load_config(inbox, {"system": None, "backends": None, "campaign": None})
            self.assertEqual(config["system"], "dnd5e")
            self.assertEqual(config["campaign"], "eberron")

    def test_a_flag_the_operator_typed_still_wins(self):
        with tempfile.TemporaryDirectory() as tmp:
            inbox = Path(tmp) / "adventures" / "inbox"
            inbox.mkdir(parents=True)
            (inbox.parent / "inbox.json").write_text(json.dumps({"system": "generic"}))
            self.assertEqual(load_config(inbox, {"system": "dnd5e"})["system"], "dnd5e")




class ModelTrust(unittest.TestCase):
    """A run that cannot verify a certificate still reports success.

    Every chunk fails, the failure is recorded as a gap, and the extraction comes
    back empty with no error anywhere. The trust store is therefore part of the
    pipeline's correctness rather than a deployment detail, and these are the cheap
    half of that check: trust resolves to something, and the module names what it
    resolved to so the doctor can answer the question the hollow run raises.
    """

    def test_a_trust_store_is_resolved(self):
        context = llm._ssl_context()
        self.assertGreater(
            context.cert_store_stats().get("x509_ca", 0),
            0,
            "no trust store resolved: every model call would fail with "
            "CERTIFICATE_VERIFY_FAILED and be recorded as an extraction gap",
        )

    def test_the_doctor_says_which_store_it_resolved(self):
        self.assertNotEqual(llm.ca_source(), "unknown")
        self.assertEqual(llm.describe()["ca_source"], llm.ca_source())




class ModelBudget(unittest.TestCase):
    """The budget has to hold the thinking and the answer together.

    This model bills its reasoning against `max_tokens` on the route the package
    uses, and the route ignores a cap on that reasoning. At 8,000 the whole budget
    went on thought, the answer arrived empty, every retry hit the same wall, and a
    423-page book extracted as nothing while the run reported success. These are the
    envelope shapes that produced that, asserted without a network.
    """

    @staticmethod
    def envelope(finish, content=None, reasoning=None, reasoning_tokens=None):
        message = {"role": "assistant"}
        if content is not None:
            message["content"] = content
        if reasoning is not None:
            message["reasoning"] = reasoning
        envelope = {"choices": [{"finish_reason": finish, "message": message}]}
        if reasoning_tokens is not None:
            envelope["usage"] = {"completion_tokens_details": {"reasoning_tokens": reasoning_tokens}}
        return envelope

    def test_a_budget_spent_on_reasoning_is_reported_as_the_budget(self):
        with self.assertRaises(llm.LlmError) as caught:
            llm.read_completion(self.envelope("length", content="", reasoning="x", reasoning_tokens=8000), 8000)
        message = str(caught.exception)
        self.assertIn("max_tokens=8000", message)
        self.assertIn("reasoning", message)

    def test_an_answer_cut_off_mid_json_is_reported_as_the_budget(self):
        with self.assertRaises(llm.LlmError) as caught:
            llm.read_completion(self.envelope("length", content='{"a": "unterminated'), 8000)
        self.assertIn("max_tokens=8000", str(caught.exception))

    def test_a_complete_answer_at_the_limit_is_still_accepted(self):
        self.assertEqual(
            llm.read_completion(self.envelope("length", content='{"ok": true}'), 8000),
            {"ok": True},
        )

    def test_an_empty_answer_without_truncation_names_what_it_saw(self):
        with self.assertRaises(llm.LlmError) as caught:
            llm.read_completion(self.envelope("stop", content="", reasoning="thought"), 8000)
        self.assertIn("finish_reason='stop'", str(caught.exception))

    def test_the_default_budget_clears_the_measured_need(self):
        # Measured on a 23,000-character chunk: 8,000 came back empty, 16,000
        # answered in full. A default at or below 8,000 is the old fault returning.
        self.assertGreater(llm.DEFAULT_MAX_TOKENS, 16_000)




class CountingCompleter:
    """Counts calls and answers with the least that passes as an extraction."""

    def __init__(self):
        self.calls = 0

    def __call__(self, system: str, user: str, **kwargs) -> dict:
        self.calls += 1
        return {
            "chapters": [{"name": "One", "summary": "a chapter"}],
            "scenes": [],
            "npcs": [],
            "items": [],
            "tables": [],
        }


class ChunkReuse(unittest.TestCase):
    """An artifact is reused for the text it read, not for the file it came from.

    The artifacts have always claimed to record the text behind them. Keying the
    reuse on the source file instead left two bad roads: re-send the whole book to
    the model after any repair, or reuse an extraction of text that is no longer
    there. A repaired page is exactly the case that tells them apart.
    """

    def test_an_unchanged_chunk_is_not_sent_to_the_model_again(self):
        pages = [source_stage.Page(number=1, text="A" * 3000)]
        with tempfile.TemporaryDirectory() as tmp:
            counter = CountingCompleter()
            extract_stage.run(pages, Path(tmp), "generic", counter, source_sha="sha-one")
            self.assertEqual(counter.calls, 1)
            extract_stage.run(pages, Path(tmp), "generic", counter, source_sha="sha-one")
            self.assertEqual(counter.calls, 1, "the same text must not be extracted twice")

    def test_a_repaired_chunk_is_extracted_again_from_the_same_file(self):
        pages = [source_stage.Page(number=1, text="A" * 3000)]
        with tempfile.TemporaryDirectory() as tmp:
            counter = CountingCompleter()
            extract_stage.run(pages, Path(tmp), "generic", counter, source_sha="sha-one")
            self.assertEqual(counter.calls, 1)
            # the same file, one page repaired: an image page that OCR could read
            repaired = [source_stage.Page(number=1, text="B" * 3000)]
            extract_stage.run(repaired, Path(tmp), "generic", counter, source_sha="sha-one")
            self.assertEqual(
                counter.calls, 2, "text that changed has to be read again, whatever the file hash says"
            )


class TitleInputs(unittest.TestCase):
    """The title is an input, so a late one has to reach the artifacts.

    An absent title stays empty rather than using a placeholder, so a title that
    arrives on a later run fills it in without re-extracting the chunks.
    """

    def test_the_stamp_records_the_title_so_a_renamed_source_is_noticed(self):
        pages = [source_stage.Page(number=1, text="A" * 3000)]
        with tempfile.TemporaryDirectory() as tmp:
            counter = CountingCompleter()
            extract_stage.run(pages, Path(tmp), "generic", counter, title_hint="Old Name", source_sha="s")
            stamp = Path(tmp) / "chunks.json"
            self.assertEqual(json.loads(stamp.read_text())["title_hint"], "Old Name")
            extract_stage.run(pages, Path(tmp), "generic", counter, title_hint="New Name", source_sha="s")
            self.assertEqual(json.loads(stamp.read_text())["title_hint"], "New Name")
            self.assertEqual(counter.calls, 1, "the chunks themselves were still reused")

    def test_a_title_arriving_late_lands_on_the_adventure(self):
        pages = [source_stage.Page(number=1, text="A" * 3000)]
        with tempfile.TemporaryDirectory() as tmp:
            counter = CountingCompleter()
            first = extract_stage.run(pages, Path(tmp), "generic", counter, source_sha="s")
            self.assertEqual(first.adventure.title, "")
            second = extract_stage.run(
                pages, Path(tmp), "generic", counter,
                title_hint="Eberron Campaign Setting", source_sha="s",
            )
            self.assertEqual(second.adventure.title, "Eberron Campaign Setting")
            self.assertEqual(counter.calls, 1, "a title is not a reason to call the model again")


class ImagePages(unittest.TestCase):
    """A page that is a picture gets read from the picture, or says it could not be.

    The failures this guards against are the quiet ones: a scanned book whose pages
    are never read at all, and a run that keeps OCR noise as though it were text.
    """

    class FakePage:
        def __init__(self, text):
            self.text = text

        def get_pixmap(self, dpi=300):
            outer = self

            class Pix:
                def save(self, path):
                    Path(path).write_text(outer.text)

            return Pix()

    def test_the_ocr_record_says_which_of_three_cases_it_is_in(self):
        absent = source_stage.OcrRepair(available=False, tried=0, repaired=()).summary()
        nothing = source_stage.OcrRepair(available=True, tried=0, repaired=()).summary()
        some = source_stage.OcrRepair(available=True, tried=9, repaired=(1, 2, 3)).summary()
        self.assertIn("no reader", absent)
        self.assertIn("every page had text", nothing)
        self.assertIn("read text from 3 of 9", some)

    def test_a_page_with_no_text_layer_is_read_from_its_picture(self):
        with tempfile.TemporaryDirectory() as tmp:
            reader = Path(tmp) / "reader"
            reader.write_text("#!/bin/sh\necho 'Gnome Lands: the homeland is Zilargo.'\n")
            reader.chmod(0o755)
            text = source_stage._ocr_page(self.FakePage(""), str(reader), 300)
            self.assertIn("Zilargo", text or "")

    def test_a_failing_reader_leaves_the_page_alone_rather_than_raising(self):
        self.assertIsNone(source_stage._ocr_page(self.FakePage(""), "/usr/bin/false", 300))

    def test_the_ocr_record_survives_being_written_and_read_back(self):
        original = source_stage.OcrRepair(available=True, tried=9, repaired=(2, 5, 7))
        self.assertEqual(source_stage.OcrRepair.from_dict(original.to_dict()), original)
        self.assertIsNone(source_stage.OcrRepair.from_dict(None))


try:  # the PDF reader is optional on the host, so the PDF tests say when they skip
    import pymupdf  # noqa: F401

    HAVE_PYMUPDF = True
except ImportError:  # pragma: no cover - depends on the host
    HAVE_PYMUPDF = False


class SourceTitle(unittest.TestCase):
    """A source with no title of its own is named after the file, not "Untitled".

    The book that produced "Untitled adventure" had no title in its metadata, and the
    file name was the only name it had. A build that reads a book and calls it
    Untitled is a build whose output cannot be told from any other book's.
    """

    def test_a_source_with_no_text_at_all_is_named_after_its_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "Eberron Campaign Setting.md"
            path.write_text("   \n\n")
            self.assertEqual(source_stage.read(path).title, "Eberron Campaign Setting")

    @unittest.skipUnless(HAVE_PYMUPDF, "pymupdf is not installed on this host")
    def test_a_pdf_with_no_title_metadata_is_named_after_its_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "Eberron Campaign Setting.pdf"
            document = pymupdf.open()
            page = document.new_page()
            page.insert_text((72, 72), "The city of Sharn rises above the Dagger River.")
            document.set_metadata({})
            document.save(path)
            document.close()
            read = source_stage.read(path)
            self.assertEqual(read.title, "Eberron Campaign Setting")
            self.assertTrue(read.pages and read.pages[0].text)
            self.assertIsNotNone(read.ocr)
            self.assertTrue(read.ocr.available, "this host has the OCR reader")


class ForwardReferences(unittest.TestCase):
    """A scene's reference to an NPC must resolve to that NPC's id across chunks."""

    def _scene_chunk(self, npc_name: str, index: int = 0, page: int = 1) -> ir.Adventure:
        chunk = extract_stage.Chunk(index=index, pages=(page,), text="A cottage by the shore.")
        data = {
            "title": "Probe",
            "scenes": [
                {
                    "name": "The Cottage",
                    "npcs": [npc_name],
                    "provenance": {"pages": [page], "heading": "The Cottage"},
                }
            ]
        }
        return extract_stage.to_adventure(data, chunk, "deltagreen")

    def _npc_chunk(self, npc_name: str, index: int = 1, page: int = 5) -> ir.Adventure:
        chunk = extract_stage.Chunk(index=index, pages=(page,), text="The Keeper watches the door.")
        data = {
            "title": "Probe",
            "npcs": [
                {
                    "name": npc_name,
                    "role": "lighthouse keeper",
                    "provenance": {"pages": [page], "heading": npc_name},
                }
            ]
        }
        return extract_stage.to_adventure(data, chunk, "deltagreen")

    def test_a_reference_before_the_definition_gets_the_definition_s_id(self):
        first = self._scene_chunk("The Keeper", index=0, page=1)
        second = self._npc_chunk("The Keeper", index=1, page=5)
        merged = ir.merge(first, second)
        self.assertEqual(len(merged.npcs), 1)
        npc = merged.npcs[0]
        self.assertEqual(merged.scenes[0].npcs, (npc.id,))
        self.assertEqual(merged.validate(), [])

    def test_a_reference_after_the_definition_gets_the_same_id(self):
        first = self._npc_chunk("The Keeper", index=0, page=1)
        second = self._scene_chunk("The Keeper", index=1, page=5)
        merged = ir.merge(first, second)
        self.assertEqual(len(merged.npcs), 1)
        npc = merged.npcs[0]
        self.assertEqual(merged.scenes[0].npcs, (npc.id,))
        self.assertEqual(merged.validate(), [])

        forward = ir.merge(
            self._scene_chunk("The Keeper", index=0, page=1),
            self._npc_chunk("The Keeper", index=1, page=5),
        )
        self.assertEqual(npc.id, forward.npcs[0].id)

    def test_an_unprinted_reference_still_gets_a_stable_id(self):
        first = self._scene_chunk("The Absent Stranger", index=0, page=1)
        second = self._scene_chunk("The Absent Stranger", index=0, page=1)
        first_ref = first.scenes[0].npcs[0]
        second_ref = second.scenes[0].npcs[0]
        self.assertEqual(first_ref, second_ref)
        self.assertNotEqual(first_ref, "the-absent-stranger")
        self.assertEqual(first_ref, ir.new_id("npc:the-absent-stranger"))
        problems = first.validate()
        self.assertTrue(any(first_ref in p for p in problems), problems)
        self.assertFalse(any("the-absent-stranger" in p for p in problems), problems)


class Titles(unittest.TestCase):
    """An absent title stays empty so a real printed title found later wins."""

    def test_a_real_title_wins_over_an_absent_one_in_either_order(self):
        titled = extract_stage.to_adventure(
            {"title": "The Lantern-Keepers"},
            extract_stage.Chunk(index=0, pages=(1,), text="Title page."),
            "generic",
        )
        untitled = extract_stage.to_adventure(
            {},
            extract_stage.Chunk(index=1, pages=(2,), text="Body text."),
            "generic",
        )
        self.assertEqual(untitled.title, "")
        self.assertEqual(ir.merge(titled, untitled).title, "The Lantern-Keepers")
        self.assertEqual(ir.merge(untitled, titled).title, "The Lantern-Keepers")

    def test_a_titleless_adventure_does_not_claim_a_title(self):
        chunk = extract_stage.Chunk(index=0, pages=(1,), text="Body text.")
        adventure = extract_stage.to_adventure({}, chunk, "generic")
        serialised = adventure.to_dict()
        self.assertNotIn("title", serialised)
        self.assertEqual(ir.Adventure.from_dict(serialised).title, "")


class ClockMentions(unittest.TestCase):
    """The clock scan names clues that contain time words and claims nothing more."""

    def test_a_clue_that_names_a_time_is_listed(self):
        adventure = ir.Adventure(
            title="Probe",
            scenes=[
                ir.Scene(
                    id="s1",
                    name="The Ferry Terminal",
                    summary="A shed by the water.",
                    clues=(
                        "He answers by midnight",
                        "A tide table names eleven dates",
                    ),
                ),
            ],
        )
        self.assertEqual(
            enrich_stage.clock_mentions(adventure),
            [{"when": "He answers by midnight", "where": "The Ferry Terminal"}],
        )

    def test_a_module_with_no_clues_lists_nothing(self):
        adventure = ir.Adventure(
            title="Probe",
            scenes=[
                ir.Scene(id="s1", name="The Ferry Terminal", summary="A shed by the water."),
                ir.Scene(id="s2", name="The Mole", summary="Stone extending into the bay."),
            ],
        )
        self.assertEqual(enrich_stage.clock_mentions(adventure), [])

    def test_the_enrichment_file_calls_it_what_it_is(self):
        items = [{"when": "He answers by midnight", "where": "The Ferry Terminal"}]
        serialised = enrich_stage.Enrichment(clock_mentions=items).to_dict()
        self.assertIn("clock_mentions", serialised)
        self.assertNotIn("timetable", serialised)
        self.assertEqual(enrich_stage.Enrichment.from_dict(serialised).clock_mentions, items)

    def test_the_words_match_the_work(self):
        doc = (enrich_stage.clock_mentions.__doc__ or "").lower()
        self.assertIn("keyword scan", doc)
        self.assertIn("clue", doc)


if __name__ == "__main__":
    unittest.main()
