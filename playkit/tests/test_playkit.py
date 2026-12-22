"""Tests. Stdlib unittest so it runs anywhere, no plugins."""
import contextlib, io, json, os, sys, tempfile, unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from playkit.model import Scenario, Node, Clue, Conclusion, Tick, Actor, Improv
from playkit.lint import lint, ERROR
from playkit.state import State
from playkit.engine import Now
from playkit import cli, runtime
from worldengine.store import Store, new_event


def fixture(**over: object) -> Scenario:
    base: dict[str, object] = dict(
        id="t", title="T",
        nodes=(Node(id="a", title="A", entry=True, yields=("f",)),
               Node(id="b", title="B", yields=("g",))),
        clues=(Clue(id="c1", text="", leads_to="b", found_at="a"),
               Clue(id="c2", text="", leads_to="b", found_at="a"),
               Clue(id="c3", text="", leads_to="b", found_at="a")),
        conclusions=(Conclusion(id="k", statement="s",
                                clues=("c1", "c2", "c3")),),
        ticks=(Tick(id="t1", day=2, actor="x", event="e"),),
        actors=(Actor(id="x", name="X"),),
        improv=(),
    )
    base.update(over)
    return Scenario(**base)  # type: ignore[arg-type]


class TestLint(unittest.TestCase):
    def test_clean_fixture_has_no_errors(self):
        errs = [i for i in lint(fixture()) if i.severity == ERROR]
        self.assertEqual([str(e) for e in errs], [])
    def test_dangling_clue(self):
        scn = fixture(clues=(Clue(id="c1", text="", leads_to="nowhere", found_at="a"),))
        self.assertIn("DANGLING_CLUE", {i.code for i in lint(scn)})
    def test_three_clue_rule(self):
        scn = fixture(conclusions=(Conclusion(id="k", statement="s", clues=("c1",)),))
        self.assertIn("THREE_CLUE", {i.code for i in lint(scn)})
    def test_orphan_node(self):
        scn = fixture(nodes=(Node(id="a", title="A", entry=True),
                             Node(id="z", title="Z")))
        self.assertIn("ORPHAN_NODE", {i.code for i in lint(scn)})
    def test_unreachable_node(self):
        # c and d point at each other, so neither is an orphan but neither is
        # reachable from the entry point either.
        scn = fixture(nodes=(Node(id="a", title="A", entry=True),
                             Node(id="b", title="B", yields=("g",)),
                             Node(id="c", title="C", yields=("h",)),
                             Node(id="d", title="D", yields=("i",))),
                      clues=(Clue(id="c1", text="", leads_to="b", found_at="a"),
                             Clue(id="c2", text="", leads_to="d", found_at="c"),
                             Clue(id="c3", text="", leads_to="c", found_at="d")))
        codes = {i.code for i in lint(scn)}
        self.assertIn("UNREACHABLE", codes)
        self.assertNotIn("ORPHAN_NODE", codes)
    def test_unanchored_improv(self):
        scn = fixture(improv=(Improv(id="i1", anchor="nope", why="w", text="t"),))
        self.assertIn("IMPROV_UNANCHORED", {i.code for i in lint(scn)})
    def test_unanchored_improvised_clue(self):
        scn = fixture(clues=(Clue(id="c1", text="", leads_to="b", source="improvised"),))
        self.assertIn("UNANCHORED", {i.code for i in lint(scn)})


class TestRuntime(unittest.TestCase):
    def test_available_respects_requires(self):
        scn = fixture(nodes=(Node(id="a", title="A", entry=True, yields=("f",)),
                             Node(id="b", title="B", requires=("f",))))
        st = State()
        self.assertEqual([n.id for n in runtime.available(scn, st)], ["a"])
        st.learn("f")
        self.assertEqual([n.id for n in runtime.available(scn, st)], ["a", "b"])
    def test_a_visited_node_is_not_open(self):
        scn = fixture()
        st = State()
        self.assertEqual([n.id for n in runtime.available(scn, st)], ["a", "b"])
        st.visit("a")
        self.assertEqual([n.id for n in runtime.available(scn, st)], ["b"])
    def test_thin_conclusions_names_anchors(self):
        scn = fixture()
        st = State(); st.visit("a")
        thin = runtime.thin_conclusions(scn, st)
        self.assertEqual(thin[0]["conclusion"], "k")
        self.assertIn("a", thin[0]["anchors"])
    def test_the_brief_reports_no_schedule_of_its_own(self):
        # The declared ticks are canon, and the engine's event table is what
        # fires. A second "due now" list in the brief is how a campaign came to
        # show five day-2 ticks as due with no command able to clear them.
        scn = fixture()          # declares tick t1 on day 2
        st = State(); st.visit("a")
        text = runtime.brief(scn, st, Now(day=9))
        self.assertNotIn("t1", text)
        self.assertNotIn("due now", text)
        self.assertIn("open nodes:", text)
    def test_state_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "s.json")
            st = State(facts={"a"}, visited={"b"}); st.save(p)
            again = State.load(p)
            self.assertEqual((again.facts, again.visited), ({"a"}, {"b"}))


class OneClock(unittest.TestCase):
    def _setup_campaign(self, root: Path, *, with_engine: bool = True) -> tuple[Path, Path, Path]:
        scenario = root / "scenario.yaml"
        scenario.write_text(
            "id: probe\n"
            "title: Probe\n"
            "start: 2026-12-15\n"
            "nodes:\n"
            "  - id: a\n"
            "    title: A\n"
            "    entry: true\n"
            "  - id: b\n"
            "    title: B\n"
            "    yields:\n"
            "      - seen_b\n"
        )
        engine_path = root / "engine.json"
        if with_engine:
            store = Store.create(engine_path, "probe", "2026-12-16T08:45", "day 2")
            ev = new_event(
                actor="x",
                kind="scheduled",
                text="noon event",
                at="2026-12-16T12:00",
            )
            ev["id"] = store.next_id("ev", store.events)
            store.events.append(ev)
            store.save()
        state_path = root / "play-state.json"
        return scenario, engine_path, state_path

    def _run(self, argv: list[str]) -> tuple[int, str]:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = cli.main(argv)
        return code, buf.getvalue()

    def test_visit_at_moves_the_engine_clock_and_fires_what_came_due(self):
        with tempfile.TemporaryDirectory() as d:
            scenario, engine_path, state_path = self._setup_campaign(Path(d))
            code, out = self._run(["visit", str(scenario), "b", "--at", "2026-12-16T15:20"])
            self.assertEqual(code, 0)
            self.assertIn("2026-12-16T15:20", out)
            engine_data = json.loads(engine_path.read_text())
            self.assertEqual(engine_data["clock"]["at"], "2026-12-16T15:20")
            self.assertEqual(engine_data["events"][0]["status"], "fired")
            state_data = json.loads(state_path.read_text())
            self.assertIn("b", state_data["visited"])

    def test_a_visit_learns_what_the_node_yields(self):
        with tempfile.TemporaryDirectory() as d:
            scenario, _, state_path = self._setup_campaign(Path(d))
            code, _ = self._run(["visit", str(scenario), "b", "--at", "2026-12-16T15:20"])
            self.assertEqual(code, 0)
            state_data = json.loads(state_path.read_text())
            self.assertIn("seen_b", state_data["facts"])
    def test_play_state_carries_no_clock(self):
        with tempfile.TemporaryDirectory() as d:
            scenario, _, state_path = self._setup_campaign(Path(d))
            code, _ = self._run(["visit", str(scenario), "b", "--at", "2026-12-16T15:20"])
            self.assertEqual(code, 0)
            state_data = json.loads(state_path.read_text())
            for key in ("clock", "date", "day"):
                self.assertNotIn(key, state_data)

    def test_a_stale_clock_in_play_state_is_ignored(self):
        with tempfile.TemporaryDirectory() as d:
            scenario, _, state_path = self._setup_campaign(Path(d))
            state_path.write_text(json.dumps({
                "scenario": "probe",
                "day": 2,
                "clock": "15:20",
                "date": "2026-12-16",
                "facts": [],
                "visited": ["a"],
                "resolved": [],
                "log": [],
            }))
            code, out = self._run(["brief", str(scenario)])
            self.assertEqual(code, 0)
            self.assertIn("08:45", out)
            self.assertNotIn("15:20", out)

    def test_the_day_number_comes_from_the_engine_and_the_declared_start(self):
        with tempfile.TemporaryDirectory() as d:
            scenario, engine_path, _ = self._setup_campaign(Path(d))
            store = Store.load(engine_path)
            clock = store.clock
            clock.at = clock.at.replace(hour=15, minute=20)
            clock.label = ""
            store.set_clock(clock)
            store.save()
            code, out = self._run(["brief", str(scenario)])
            self.assertEqual(code, 0)
            self.assertIn("day 2", out)

    def test_visit_without_an_engine_refuses_to_invent_a_clock(self):
        with tempfile.TemporaryDirectory() as d:
            scenario, _, state_path = self._setup_campaign(Path(d), with_engine=False)
            code, out = self._run(["visit", str(scenario), "b", "--at", "2026-12-16T15:20"])
            self.assertEqual(code, 1)
            self.assertFalse(state_path.exists())
            self.assertTrue(out.strip())

    def test_advance_moves_the_engine_clock(self):
        with tempfile.TemporaryDirectory() as d:
            scenario, engine_path, _ = self._setup_campaign(Path(d))
            before = json.loads(engine_path.read_text())["scene_breaks"]
            code, out = self._run(["advance", str(scenario), "--days", "1"])
            self.assertEqual(code, 0)
            after_data = json.loads(engine_path.read_text())
            self.assertEqual(after_data["clock"]["at"], "2026-12-17T08:45")
            self.assertEqual(after_data["scene_breaks"], before + 1)
            self.assertIn("2026-12-16T08:45", out)
            self.assertIn("2026-12-17T08:45", out)


if __name__ == "__main__":
    unittest.main(verbosity=1)
