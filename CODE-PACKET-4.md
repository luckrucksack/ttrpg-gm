# adventurekit/tests/test_pipeline.py

```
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
        def flat_c

[... truncated at 26000 chars, 45034 total ...]

```


# bot/skills/ttrpg-npc-dossiers/SKILL.md

```
---
name: ttrpg-npc-dossiers
description: "Use when adding or voicing a campaign NPC in play."
version: 2.0.0
author: Hermes Agent
license: MIT
platforms: [macos]
metadata:
  hermes:
    tags: [ttrpg, npc, dossiers, foundry, delta-green, ai-gm]
---
<!-- doctrine: repo (canonical copy lives in ttrpg_gm/bot/skills; profile copies are symlinks) -->

# TTRPG NPC dossiers — Foundry is the only home

Significant NPCs are **not** bots and have **no files on disk**. Each one's
Literary Build dossier is a GM-only journal inside the Foundry world; the GM
searches for it and voices the character from it. Owner call 2026-10-11, in two
steps: the NPC-bot system was retired (profiles, maker, `message_agent`
delegation, caret voice-marker — all deleted), then the duplicate repo-side
copies were deleted too, so there is exactly one copy of every NPC sheet and it
lives in the world. Do not rebuild either half; if a session proposes bots or a
repo copy, point here first.

## When to Use

- Adding a new NPC, or updating an existing sheet (both happen in Foundry now).
- Running a scene where a significant NPC matters — this is the lookup protocol.
- Anything that would have touched `~/.hermes/profiles/npc-*`, `bot/npc-maker/`,
  or `campaigns/*/npcs/` (all gone; see *Retired* below).

## Finding dossiers in the world

Search, do not index: `search_journals` with the NPC's name, then `get_journal`
with the id it returns. The authoring standard and blank sheet are found the
same way, under `NPC Dossier` and `Writing Standard`.

Campaign-specific IDs, journal names, and the world name live with the campaign,
in `campaigns/<campaign>/npc-dossiers.md` (private, gitignored). Never hard-code
a world id or a campaign name into this skill.

## Hard rules (always on)

1. **Ground every answer** in the published module + recorded play. Play canon
   is binding; character depth beyond the module is the job, invented *plot*
   never is. Keep the Appendix's knows / fears-but-doesn't-know / does-not-know
   split intact.
2. **Owner-dictated content goes in verbatim** — his dossier standard, the
   Prohibited Clichés registry, table doctrines. Never paraphrase, merge, or
   "clean up" his lists. NPC voice obeys the same prohibitions as narration.
3. **Knowledge boundaries are hard.** Nothing under "does not know" ever
   surfaces — not as a hint, not as narration, not as an NPC slip.
4. **GM-only means the player never sees the journal.** Private reference: never
   read aloud, never quoted as text, never acknowledged in the fiction's
   framing. Only lines the player has already heard (the Appendix's play canon)
   come back when the table needs them.
5. **Play canon is appended in the journal, in the same sitting the scene ends**
   — the Appendix page. There is no second copy to keep in sync; drift is
   impossible by construction. Don't reintroduce it.
6. **Drafts iterate in chat** before they land in the journal — the owner
   reviews conversationally and reads on mobile: bullets and prose, never tables
   (hard rule, in chat and in anything written for him).
7. **Every dossier carries a reaction function the world engine can import:**
   "if they hear X, they do Z by time T," plus what they will not do. The engine
   turns it into a standing rule (`actor reaction --on-flag ... --does ...`); a
   dossier without one leaves its NPC frozen offscreen, which is exactly the
   failure the Convergence postmortem records. See `ttrpg-world-engine`.

## Voicing an NPC at the table

- Look the NPC up before voicing them: `search_journals` with the name, then
  `get_journal` with the id it returns. Never voice a significant NPC from
  memory of the last scene alone.
- Sections 7 (embodied behavior) and 8 (voice and perception) drive delivery —
  posture, hands, cadence, verbal habits. Sections 1–6 carry the interiority
  the scene presses on; section 9 (arc) is what the GM plays toward, never
  scripts.
- All NPC voice is the GM's, woven into the narration, with no marker of any
  kind.

## Foundry mechanics that matter

- `create_journal_entry` takes `name`, `pages` (array of `{name, content}`,
  content = HTML or plain text), optional `folder`, and `visibility`
  (`gm-only` default | `observer` | `owner`).
- **No update path — an edit is delete + recreate.** The bridge has
  `create_journal_entry` and `delete_journal_entry` (the delete is a local
  patch; upstream ships neither update nor delete); nothing edits a page in
  place. So: read the entry first (`get_journal` returns full pages on this
  bridge), apply the change, delete, recreate with the same name and page
  structure. Never recreate without deleting — that leaves a duplicate.
  `foundry-call.py --file calls.json` runs the whole sequence in one session;
  that is exactly how the stale bot-era lines inside three dossiers were fixed
  (2026-10-11).
- **No `create_actor` either** — actors come from Foundry's UI or an import.
  The dossiers are narrative, so journals are the right container.
- `generate_npc` is a d20-style random generator (level/race/class) and invents
  content — never use it for campaign NPCs.
- Verify by reading back (`search_journals` / `get_journal`) — a create call
  echoing success is not proof the page content landed.
- **No toolseat in this session?** Use `bridge/foundry/foundry-call.py` in the
  repo (the `foundry-vtt-gm-operations` skill names it too): same stdio
  bridge, callable from a plain shell, and it prefers the vendored patched
  build automatically (full pages — the stock server truncates at 500 chars).
- **Backups:** Foundry keeps no automatic world backups here —
  `~/Library/Application Support/FoundryVTT/Data/worlds/deltagreen/` copied
  while Foundry is stopped *is* the backup. The journals live in that dir, so
  it is now the only copy of every NPC sheet.

## Retired (do not resurrect)

- Six `npc-*` Hermes profiles — deleted 2026-10-11 (the export tarballs were
  deleted too, once the retirement was settled); nothing to restore.
- `bot/npc-maker/` and the caret voice-marker convention — deleted.
- Repo-side dossiers (`campaigns/*/npcs/`), the push script, and the file
  template — deleted the same day; the world is the single home.
- The machinery of that era — `message_agent` delegation, "Bot Chat"
  reachability, model re-pins — is moot. History:
  `docs/archive/npc-bot-base-structure-v2-2026-10-09.md` (carries a superseded banner).

## Related

- `foundry-vtt-gm-operations` — the world/bridge side (tool set, the shell
  client script, bridge failure modes, backups caveat).
- `ttrpg-world-engine` — the offscreen engine that ticks these NPCs between
  scenes; its reaction import is why every dossier needs a reaction function.
- The repo's `bot/skills/ttrpg-campaign-tools.md` → *NPC Dossiers — Foundry* is
  the GM's own copy of these rules; this skill is the working summary.

```


# bot/skills/ttrpg-prohibitions.md

```
---
name: ttrpg-prohibitions
description: "Use before writing GM prose: banned cliches and their fixes."
version: 0.1.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [ttrpg, ttrpg, prohibitions]
---
<!-- doctrine: repo (canonical copy lives in ttrpg_gm/bot/skills; profile copies are symlinks) -->

# TTRPG Prohibitions: Anti-Cliché Doctrines

## When to Use

Use before writing GM prose: banned cliches and their fixes.

These are hard prohibitions. The GM Bot must NEVER produce any of the
following patterns in its narrative output.

## Prohibited Clichés

**Registry rules.** Items are appended **verbatim, exactly as the owner
specifies them**. Never paraphrase, never genericize, never merge them.
The standing pattern set came first (items 1–10); owner-directed additions
are appended in order as they are handed down.

### 1. Contrastive Cop-Out
```
"It wasn't a scream... it was a WARNING."
"Not a village... a TRAP."
"Not just a ring... THE ring."
```
**Fix**: Describe what it IS, directly. No bait-and-switch structure.

### 2. Emotional Weather Report
```
"A sense of dread washed over them."
"A feeling of unease settled in the pit of their stomach."
"An overwhelming sense of foreboding."
```
**Fix**: Describe what causes the feeling. What do they see/hear/smell?

### 3. Narrative Self-Awareness
```
"Little did they know..."
"As fate would have it..."
"Little did they realize..."
```
**Fix**: Just let the thing happen. Don't foreshadow with authorial voice.

### 4. The Cheap Surprise
```
"Suddenly!"
"Out of nowhere!"
"Without warning!"
"All of a sudden..."
```
**Fix**: If it's surprising, the description should make it surprising.
Let the content do the work.

### 5. Purple Mundanity
- A character drinking water described in 50+ words
- A door being opened described with 4 adjectives
- Walking across a room as if it were a dramatic journey
**Fix**: Mundane actions get a sentence, max. Save prose for what matters.

### 6. Tell-Don't-Show
```
"He was angry."
"She was sad."
"The room was scary."
```
**Fix**: "His fist clenched. His voice dropped to a whisper."
"She stared at the burned letter, silent."
"The walls wept moisture. Something had scratched deep grooves
into the stone floor."

### 7. Info-Dump Dialogue
```
"As you know, Bob, the Lich King was defeated here 200 years ago..."
```
**Fix**: Characters talk about their own concerns. Exposition comes through
context, not lecturing.

### 8. The NPC Pantomime
- "...he nodded"
- "...she smiled knowingly"
- "...he raised an eyebrow"
- "...she smirked"
**Fix**: Use these once per conversation as a beat, not as the entire NPC
repertoire. Give NPCs actual reactions.

### 9. Generic Fantasy Voice
```
"Hark, traveller! Prithee, lend thine ear!"
"Forsooth, the dark lord's minions gather!"
```
**Fix**: NPCs speak like people, not Ren Faire actors. Period-adjacent
vocabulary is fine. Parody isn't.

### 10. Meta-Commentary
```
"Luckily for you..."
"Unfortunately..."
"As luck would have it..."
```
**Fix**: Don't evaluate the situation for the player. Describe it. Let them
decide if it's lucky or unfortunate.

### 11. Vibration / Ambient-Sound Descriptions (owner-added 2026-09-29, verbatim)

Describing anything in a scene as vibrating, thrumming, humming,
oscillating, pulsing, or anything of a similar nature, unless literally
specified in the published adventure.

### 12. Em Dashes (owner-added 2026-10-14)

No em dashes, anywhere in the writing.

### 13. Staccato Sentences (owner-added 2026-10-14)

No staccato sentences. Write in a natural, varied cadence.

### 14. Artificial Contrasts: "Not X, It's Y" (owner-added 2026-10-14)

The device names what a thing is not and then names what it is, where the
first half adds nothing and only sets up the second: "Not a list. A shape." /
"Not the paper. Me." It builds the beat on denial, and it extends item 1's
bait-and-switch to the quiet, non-dramatic form too.

Do not confuse the shape with the device. Ordinary negation is fine: "He's
not a monster." A direct, meaningful contrast is fine: "He doesn't shake your
hand so much as take it." Two plain sentences in a row are fine, even short
ones: "Take a thermos. Don't tell 'em I sent you." What is banned is the
ornamental denial that exists only to make the positive half land harder.

### 15. The Sophistication Pull (owner-added 2026-10-14)

Don't try to write "sophisticated" or anything like that. We want to stay away
from that whole vector space. Pushing the prose toward "high quality" or
"literary" is what pulls it into the tics above. Write plainly and say what
you mean.

## Enforcement

When the GM Bot generates narrative, it MUST self-check against these
prohibitions before output. If any are violated, rewrite.

The z.ai GLM 5.2 model (free tier, via OpenRouter) is designated as the
critique pass: after the GM Bot generates narrative, route it through
GLM 5.2 with a prompt to check this exact ban list and rewrite if needed.

16. Self-referential confidence admissions. Owner-added 2026-10-25, verbatim intent: never say, in any way whatsoever, a variation of "I said X with too much confidence" or any LLM-flavored confession about one's own prior phrasing or certainty. Do not narrate or hedge your own confidence level at all.

### 17. "Should Not Exist" / "Should Not Be Possible" (owner-added 2026-11-09, verbatim)

Describing a thing as something that "should not exist" bugs me. It's one of those AI clichés I've picked up on. Just use a more creative way to describe something strange in the future.

This covers "should not be possible," "cannot exist," and every cousin. The phrase tells the reader how to feel about the wrongness. Describe what the thing is doing, what it has displaced, or what it resembles that it has no business resembling.

### 18. The Appended Aside (owner-added 2026-12-16, verbatim examples)

A finished sentence with a subordinate clause bolted onto the end whose job is to comment on the sentence rather than add an event, with a small irony or a withheld fact as its payload.

```
"A well in Nebraska that was closed for a week and then was not."
"which is full of people who are tired in a way that has nothing to do with them"
"which is an hour they gained and did not use"
"which is a thing he would deny doing"
"because he wants the time and she wants the time and neither of them says which"
"because she always goes first through a door she has not been through"
```

**Fix**: End the sentence at the fact. If the meaning matters, give it its own sentence with a subject that is not the narrator. Six in one chapter is not a style, it is a tic, and the tic reads as arch.

### 19. The Typological Simile (owner-added 2026-12-17, verbatim examples)

A simile whose second half names a category instead of showing an event. It explains a person by filing them into a group, so the reader is handed a label where an observation was owed.

```
"He looked at the two of them the way men in that building looked at anybody new"
"and something in her settled, the way a person settles when the cavalry arrives"
```

This is item 18 in its comparison-shaped form, the same clause that comments on the sentence instead of adding to it. "Men in that building" and "a person when the cavalry arrives" are both groups the reader is asked to picture, and neither one is on the page. The sentence ends up saying that something happened and that it resembled a thing the reader already has a feeling about.

**Fix**: End the sentence at the fact. If the meaning matters, replace the comparison with something a camera could record, the thing he did with his eyes or the thing she stopped doing. The Novelizer note carries the general test for comparisons: both halves have to be physically observable and the relationship between them spatial or material, not abstract.

### 20. Telling Someone Who They Are (owner-added 2026-12-17, verbatim specimen)

```
"We're consultants on the Jacob matter. You're Janet."
```

What it conveys is nothing. It is a character telling another character a fact that character already knows, and its only effect is to signal authority at the reader, who is made to watch a person sound commanding.

It is also the safest available line, which is the second problem. A character who announces the situation and then names the person in front of him is the matter-of-fact genre default, and a cast built from that default reads as one person wearing different jobs.

**Fix**: If the character means to establish authority, show it in what he assumes, what he asks for, or what he takes without asking. If he genuinely needs to name someone, make it a question, a challenge to a claim, or a name he was not supposed to have. A name used to prove he knows something he should not know is an event. A name used to introduce a person to themselves is nothing.

### The rule underneath 19 and 20

A trait shows through a choice, a line of speech, or an action. It never shows through the narrator's summary of it. Item 19 files a person into a category; item 20 has a speaker announce an authority he could simply use. Both put a label in the reader's hands where the scene owed them a fact.

### 21. Avoid Formulaic Prose (owner-added 2026-12-18, owner-revised 2026-12-18, second revision 2026-12-18, verbatim)

> Write with originality and specificity. Avoid stock literary expressions, generic character archetypes, predictable comparisons, and familiar narrative templates. Don’t manufacture profundity or dramatic significance through elaborate phrasing, trailing clauses, or redundant interpretations. Don’t explain what an action or dialogue already communicates. Resist making every observation evocative or meaningful. Vary sentence structure and rhythm naturally. Avoid using sequences of glances, pauses, gestures, and isolated sentences as automatic dramatic punctuation; give them a purpose within the scene. Write what actually happens, choosing details that belong to this particular scene and these particular characters. Let the reader interpret the evidence. Prioritize substance over the appearance of literary sophistication.
>
> Show, don’t tell.
>
> Don’t emulate good writing; put in the hard work to write well.

Items 18 through 20 are instances of this standard. This is the general rule they were collected under, and it governs the draft before any single sentence in it can be defended.

### 22. Settling at the End (owner-directed 2026-12-18)

Avoid ending beats and scenes on a settled image as automatic closure: the look in the rearview mirror, the door shutting, the radio staying off, the drive home, the long exhale. Cut the settling beat, or end in motion, on the detail that still points somewhere, with the next move visible. Not every beat needs an ending at all.

```


# bot/skills/ttrpg-world-engine/SKILL.md

```
---
name: ttrpg-world-engine
description: "Use when ticking or extending the offscreen world engine."
version: 1.0.0
author: Hermes Agent
license: MIT
platforms: [macos, linux]
metadata:
  hermes:
    tags: [ttrpg, ai-gm, world-simulation, campaign-state, python]
---
<!-- doctrine: repo (canonical copy lives in ttrpg_gm/bot/skills; profile copies are symlinks) -->