#!/usr/bin/env python3
"""End-to-end tests: the world engine driven the way the GM drives it.

`python3 -m worldengine ...` in a temporary campaign directory. The unit tests in
test_worldengine.py cover the functions; these cover the command surface, the
advance-on-read behaviour, and the two properties that matter at the table:

  - leaving a scoped state drops its reason (a WAITING-ON cause must not be
    carried into ACTIVE),
  - the record never reads live game state. engine.json is the campaign record,
    not a mirror of Foundry.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
LEDGER = """# Offscreen ledger

## Mission clock

- **Dr. Lora Ghent**: still reviewing the samples. Wants a second opinion.

## Day 2, 09:00

- **Sheriff Potter**: has not called back.
- A radio hisses on an open channel: nobody answers.
"""


def run(tmp: Path, *args: str) -> subprocess.CompletedProcess:
    env = dict(os.environ, PYTHONPATH=str(REPO))
    return subprocess.run(
        [sys.executable, "-m", "worldengine", *args],
        cwd=tmp, env=env, capture_output=True, text=True, timeout=60,
    )


class CliCase(unittest.TestCase):
    campaign = "probe"

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.dir = self.tmp / "campaigns" / self.campaign
        self.dir.mkdir(parents=True)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def ok(self, *args: str) -> str:
        r = run(self.tmp, *args)
        self.assertEqual(r.returncode, 0, f"{args} failed:\n{r.stderr}\n{r.stdout}")
        return r.stdout

    def fails(self, *args: str) -> str:
        r = run(self.tmp, *args)
        self.assertNotEqual(r.returncode, 0, f"{args} should have failed: {r.stdout}")
        return r.stderr

    def engine(self) -> dict:
        return json.loads((self.dir / "engine.json").read_text())

    def start(self) -> None:
        self.ok("init", self.campaign, "--clock", "2017-03-07T15:00", "--label", "Day 1, 15:00")


class ClockCommands(CliCase):
    def test_clock_set_and_label(self):
        self.start()
        self.ok("clock", self.campaign, "--set", "2017-03-07T16:30", "--label", "Day 1, 16:30")
        out = self.ok("clock", self.campaign)
        self.assertIn("2017-03-07T16:30", out)
        self.assertIn("Day 1, 16:30", out)

    def test_duration_forms_advance_the_clock(self):
        self.start()
        self.ok("tick", self.campaign, "--by", "2h")
        self.assertIn("2017-03-07T17:00", self.ok("clock", self.campaign))
        self.ok("clock", self.campaign, "--set", "2017-03-07T15:00")
        self.ok("tick", self.campaign, "--by", "1d 4h")
        self.assertIn("2017-03-08T19:00", self.ok("clock", self.campaign))

    def test_bad_duration_fails_loudly(self):
        self.start()
        self.assertIn("bad duration", self.fails("tick", self.campaign, "--by", "soon"))

    def test_tick_without_clock_says_so(self):
        self.ok("init", self.campaign)
        self.assertIn("no date yet", self.fails("tick", self.campaign, "--by", "1h"))


class EventCommands(CliCase):
    def test_scheduled_event_fires_once(self):
        self.start()
        self.ok("actor", "add", self.campaign, "Test Runner", "--kind", "npc")
        self.ok("event", "add", self.campaign, "--actor", "Test Runner",
                "--at", "2017-03-07T16:00", "--text", "knocks twice")
        self.assertIn("knocks twice", self.ok("event", "list", self.campaign))
        self.assertIn("knocks twice", self.ok("tick", self.campaign, "--to", "2017-03-07T18:00"))
        self.assertNotIn("knocks twice", self.ok("tick", self.campaign, "--by", "1h"))

    def test_past_due_event_fires_on_read(self):
        self.start()
        self.ok("actor", "add", self.campaign, "Test Runner")
        self.ok("event", "add", self.campaign, "--actor", "Test Runner",
                "--at", "2017-03-07T14:30", "--text", "leaves a note")
        self.ok("status", self.campaign)  # advance-on-read, no tick
        self.assertEqual([e["status"] for e in self.engine()["events"]], ["fired"])

    def test_semantic_event_waits_for_its_flag(self):
        self.start()
        self.ok("actor", "add", self.campaign, "Test Runner")
        self.ok("event", "add", self.campaign, "--actor", "Test Runner",
                "--when-flag", "door_opened", "--text", "walks in")
        self.assertNotIn("walks in", self.ok("tick", self.campaign, "--by", "1d"))
        self.ok("flag", "set", self.campaign, "door_opened", "--note", "the lab door")
        self.assertIn("walks in", self.ok("tick", self.campaign, "--by", "1h"))

    def test_event_needs_exactly_one_trigger(self):
        self.start()
        self.assertIn("exactly one", self.fails("event", "add", self.campaign, "--text", "x"))
        self.assertIn("exactly one", self.fails(
            "event", "add", self.campaign, "--text", "x",
            "--at", "2017-03-07T16:00", "--when-flag", "f"))

    def test_cancel_unknown_event_fails(self):
        self.start()
        self.assertIn("no event", self.fails("event", "cancel", self.campaign, "ev-9999"))


class ActorCommands(CliCase):
    def test_scoped_states_need_a_cause(self):
        self.start()
        self.ok("actor", "add", self.campaign, "Test Runner")
        self.assertIn("needs --detail", self.fails(
            "actor", "set", self.campaign, "Test Runner", "--state", "STILLED-BY"))
        self.assertIn("needs --detail", self.fails(
            "actor", "add", self.campaign, "Ghost", "--state", "WAITING-ON"))

    def test_leaving_a_scoped_state_drops_its_reason(self):
        self.start()
        self.ok("actor", "add", self.campaign, "Test Runner")
        self.ok("actor", "set", self.campaign, "Test Runner",
                "--state", "WAITING-ON", "--detail", "the samples")
        self.assertEqual(self.engine()["actors"]["Test Runner"]["state_detail"], "the samples")
        self.ok("actor", "set", self.campaign, "Test Runner", "--state", "ACTIVE")
        actor = self.engine()["actors"]["Test Runner"]
        self.assertEqual(actor["state"], "ACTIVE")
        self.assertEqual(actor["state_detail"], "", "a WAITING-ON reason must not survive into ACTIVE")

    def test_fired_state_change_also_drops_the_reason(self):
        self.start()
        self.ok("actor", "add", self.campaign, "Test Runner")
        self.ok("actor", "set", self.campaign, "Test Runner",
                "--state", "WAITING-ON", "--detail", "the door")
        self.ok("event", "add", self.campaign, "--actor", "Test Runner",
                "--at", "2017-03-07T16:00", "--text", "is called in", "--state", "ACTIVE")
        self.ok("tick", self.campaign, "--to", "2017-03-07T17:00")
        actor = self.engine()["actors"]["Test Runner"]
        self.assertEqual(actor["state"], "ACTIVE")
        self.assertEqual(actor["state_detail"], "")

    def test_duplicate_actor_is_refused(self):
        self.start()
        self.ok("actor", "add", self.campaign, "Test Runner")
        self.assertIn("already exists", self.fails("actor", "add", self.campaign, "Test Runner"))


class ConvergenceCommands(CliCase):
    def test_owed_payback_opens_and_settles(self):
        self.start()
        self.ok("converge", "add", self.campaign, "--actor", "Test Runner", "--what", "an answer")
        self.assertIn("an answer", self.ok("converge", "list", self.campaign))
        self.ok("converge", "pay", self.campaign, "cv-0001", "--note", "answered")
        self.assertIn("nothing owed", self.ok("converge", "list", self.campaign).lower())
        self.assertEqual(self.engine()["convergence"][0]["status"], "paid")

    def test_event_can_owe_a_payback(self):
        self.start()
        self.ok("actor", "add", self.campaign, "Test Runner")
        self.ok("event", "add", self.campaign, "--actor", "Test Runner",
                "--at", "2017-03-07T16:00", "--text", "promises a favour",
                "--owed", "--payoff", "a favour owed")
        self.ok("tick", self.campaign, "--to", "2017-03-07T17:00")
        self.assertIn("a favour owed", self.ok("converge", "list", self.campaign))


class WrapupCommands(CliCase):
    def test_open_threads_fail_strict(self):
        self.start()
        self.ok("actor", "add", self.campaign, "Test Runner")
        self.assertIn("Open threads", self.ok("wrapup", self.campaign))
        self.assertEqual(run(self.tmp, "wrapup", self.campaign, "--strict").returncode, 1)

    def test_closed_campaign_passes_strict(self):
        self.start()
        self.ok("actor", "add", self.campaign, "Test Runner", "--state", "DONE")
        r = run(self.tmp, "wrapup", self.campaign, "--strict")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("Nothing owed", r.stdout)


class MigrateCommands(CliCase):
    def write_ledger(self) -> Path:
        path = self.dir / "offscreen-ledger.md"
        path.write_text(LEDGER)
        return path

    def test_migrates_verbatim_and_marks_unreviewed(self):
        ledger = self.write_ledger()
        out = self.ok("migrate", self.campaign, "--from", str(ledger), "--clock", "2017-03-07T15:00")
        self.assertIn("all UNREVIEWED", out)
        data = self.engine()
        self.assertIn("Dr. Lora Ghent", data["actors"])
        self.assertIn("Sheriff Potter", data["actors"])
        self.assertTrue(all(a["state"] == "UNREVIEWED" for a in data["actors"].values()))
        self.assertTrue(all(a["next"] == "" for a in data["actors"].values()),
                        "the engine must not invent a next action the table did not write")

    def test_second_migration_needs_force_and_does_not_duplicate(self):
        ledger = self.write_ledger()
        self.ok("migrate", self.campaign, "--from", str(ledger), "--clock", "2017-03-07T15:00")
        self.assertIn("already exists", self.fails("migrate", self.campaign, "--from", str(ledger)))
        self.ok("migrate", self.campaign, "--from", str(ledger), "--force")
        data = self.engine()
        self.assertEqual(len(data["actors"]), 2, "re-migrating must not duplicate actors")
        self.assertEqual(len(data["log"]), 3, "the three ledger bullets are kept verbatim in the log")
        self.assertEqual(len(data["events"]), 0, "migration never invents a scheduled event")

    def test_missing_ledger_is_an_error(self):
        self.assertIn("no ledger", self.fails(
            "migrate", self.campaign, "--from", str(self.dir / "nope.md")))


class RecordNotMirror(CliCase):
    """engine.json is the campaign record; it must never read live game state."""

    FORBIDDEN = re.compile(
        r"\b(foundry|Foundry|actor\.system|read-actor|read-world|MCP|"
        r"health|hitpoints|sanity|willpower|hp|wp)\b"
    )

    def test_no_live_state_coupling_in_sources(self):
        offenders = []
        for path in sorted((REPO / "worldengine").glob("*.py")):
            for number, line in enumerate(path.read_text().splitlines(), 1):
                if self.FORBIDDEN.search(line):
                    offenders.append(f"{path.name}:{number}: {line.strip()}")
        self.assertEqual(offenders, [],
                         "the record must not couple to live game state:\n" + "\n".join(offenders))

    def test_ledger_append_is_additive_and_idempotent(self):
        self.start()
        ledger = self.dir / "offscreen-ledger.md"
        ledger.write_text("# Offscreen ledger\n\n## Mission clock\n\n- **Ghent**: watching.\n")
        before = ledger.read_text()
        self.ok("tick", self.campaign, "--by", "1h", "--label", "Day 1, 16:00",
                "--note", "the briefing breaks up", "--append-ledger")
        after = ledger.read_text()
        self.assertTrue(after.startswith(before), "existing ledger text must be preserved verbatim")
        self.assertIn("the briefing breaks up", after)
        # the same block appended again is recognised, not duplicated
        sys.path.insert(0, str(REPO))
        from worldengine.engine import append_ledger

        block = "\n## Day 1, 16:00 (2017-03-07T16:00)\n- the briefing breaks up\n"
        self.assertFalse(append_ledger(ledger, block), "the block is already in the ledger")
        self.assertEqual(ledger.read_text().count("the briefing breaks up"), 1)
        # and a tick that would move the clock backwards is refused outright
        self.assertIn("backwards", self.fails(
            "tick", self.campaign, "--to", "2017-03-07T16:00"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
