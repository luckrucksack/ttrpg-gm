"""Proof that actor vitals resolve by meaning, for any system, with no code change.

Three shapes: the live Delta Green world (LevelDB), a D&D-5e-shaped fixture and
a Call-of-Cthulhu-shaped fixture. The fixtures are plain JSON documents, never
Foundry worlds.

Run:  python3 tests/test_systems.py
"""
import json
import os
import re
import subprocess
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
RESOLVER = REPO / "bridge" / "systems" / "resolver.mjs"
FIXTURES = REPO / "bridge" / "systems" / "fixtures"


def node(script: str) -> dict:
    """Run a small ESM snippet that imports the resolver and prints JSON."""
    proc = subprocess.run(
        ["node", "--input-type=module", "-e", script],
        capture_output=True,
        text=True,
        timeout=120,
    )
    if proc.returncode != 0:
        raise AssertionError(f"node failed:\n{proc.stderr[-2000:]}")
    return json.loads(proc.stdout.strip().splitlines()[-1])


def resolve_fixture(name: str, system_id: str) -> dict:
    return node(
        f"""
        import {{ buildProfile, applyProfile }} from "{RESOLVER.as_uri()}";
        import {{ readFileSync }} from "node:fs";
        const actor = JSON.parse(readFileSync("{FIXTURES / name}", "utf8"));
        const profile = buildProfile([actor], {{ systemId: "{system_id}", title: "{system_id}" }});
        const v = applyProfile(actor.system, profile);
        console.log(JSON.stringify({{ roles: v.roles, unresolved: v.unresolved, profile }}));
        """
    )


class FiveEShape(unittest.TestCase):
    """A 5e-shaped sheet: attributes.hp pool, attributes.ac, no sanity."""

    @classmethod
    def setUpClass(cls):
        cls.out = resolve_fixture("dnd5e-actor.json", "dnd5e")

    def test_health(self):
        self.assertEqual(self.out["roles"]["health"]["value"], 27)
        self.assertEqual(self.out["roles"]["health"]["max"], 27)
        self.assertEqual(self.out["roles"]["health"]["path"], "attributes.hp.value")

    def test_armor(self):
        self.assertEqual(self.out["roles"]["armor"]["value"], 16)

    def test_absent_stats_are_reported_not_invented(self):
        self.assertIn("sanity", self.out["unresolved"])
        self.assertIn("willpower", self.out["unresolved"])
        self.assertNotIn("sanity", self.out["roles"])

    def test_no_skill_is_mistaken_for_a_vital(self):
        for role in self.out["roles"].values():
            self.assertNotIn("skills", role["path"])


class CthulhuShape(unittest.TestCase):
    """A CoC-shaped sheet: attribs.hp, attribs.san, no armor, no willpower."""

    @classmethod
    def setUpClass(cls):
        cls.out = resolve_fixture("coc7e-actor.json", "CoC7")

    def test_health(self):
        self.assertEqual(self.out["roles"]["health"]["value"], 11)
        self.assertEqual(self.out["roles"]["health"]["max"], 11)

    def test_sanity(self):
        self.assertEqual(self.out["roles"]["sanity"]["value"], 65)
        self.assertEqual(self.out["roles"]["sanity"]["max"], 99)

    def test_magic_points_are_not_willpower(self):
        # attribs.mp exists and is a pool, but it is not willpower: guessing
        # here would be exactly the failure this resolver exists to prevent.
        self.assertIn("willpower", self.out["unresolved"])
        self.assertNotEqual(self.out["roles"].get("willpower", {}).get("path"), "attribs.mp.value")

    def test_armor_absent(self):
        self.assertIn("armor", self.out["unresolved"])


class ModelProposal(unittest.TestCase):
    """A model may propose paths; only paths that exist and are numeric land."""

    def test_valid_proposal_is_applied(self):
        out = node(
            f"""
            import {{ buildProfile, applyProfile, inventory, applyModelProposal }} from "{RESOLVER.as_uri()}";
            const system = {{ body: {{ cur: 20, cap: 20 }}, mind: {{ cur: 9, cap: 9 }} }};
            const profile = buildProfile([{{ name: "opaque", system }}], {{ systemId: "opaque" }});
            const before = profile.unresolved.slice();
            const fields = inventory(system).map((f) => ({{ path: f.path, shape: f.kind === "pool" ? "{{value, max}}" : "number" }}));
            applyModelProposal(profile, {{ health: "body.cur", sanity: "made.up.path" }}, fields);
            const v = applyProfile(system, profile);
            console.log(JSON.stringify({{ before, roles: v.roles, unresolved: v.unresolved, method: profile.provenance.method }}));
            """
        )
        self.assertIn("health", out["before"])
        self.assertEqual(out["roles"]["health"]["value"], 20)
        self.assertEqual(out["method"], "heuristic+model")
        # the hallucinated path is dropped, and sanity stays unresolved
        self.assertNotIn("sanity", out["roles"])
        self.assertIn("sanity", out["unresolved"])


# This class is about one named world, so it says so rather than taking
# whichever world Foundry happens to have active.
DELTA_GREEN_WORLD = "deltagreen"


class LiveDeltaGreen(unittest.TestCase):
    """The real world, read through the real reader."""

    @classmethod
    def setUpClass(cls):
        manifest = (
            Path.home()
            / "Library/Application Support/FoundryVTT/Data/worlds/deltagreen/world.json"
        )
        if not manifest.exists():
            raise unittest.SkipTest("no live deltagreen world on this machine")
        cls.world = json.loads(manifest.read_text())

    def _actor(self, name):
        proc = subprocess.run(
            ["node", str(REPO / "bridge/foundry/read-world.cjs"), "actor", name, "--json"],
            capture_output=True,
            text=True,
            timeout=180,
            cwd=REPO,
            env={**os.environ, "FOUNDRY_WORLD": DELTA_GREEN_WORLD},
        )
        if proc.returncode != 0:
            raise AssertionError(proc.stderr[-2000:])
        return json.loads(proc.stdout)

    def test_system_id_comes_from_the_world_manifest(self):
        self.assertEqual(self.world["system"], "deltagreen")

    def test_ghent_reads_real_numbers(self):
        a = self._actor("Ghent")
        self.assertEqual(a["system"], "deltagreen")
        self.assertEqual(a["vitals"]["health"]["value"], 15)
        self.assertEqual(a["vitals"]["health"]["max"], 15)
        self.assertEqual(a["vitals"]["willpower"]["value"], 14)
        self.assertEqual(a["vitals"]["sanity"]["value"], 50)

    def test_armor_is_not_faked(self):
        a = self._actor("Ghent")
        # Delta Green carries armor as gear, not a sheet stat.
        self.assertIn("armor", a["unresolved"])

    def test_every_actor_resolves_health(self):
        proc = subprocess.run(
            ["node", str(REPO / "bridge/foundry/read-world.cjs"), "dump", "actors"],
            capture_output=True,
            text=True,
            timeout=180,
            cwd=REPO,
            env={**os.environ, "FOUNDRY_WORLD": DELTA_GREEN_WORLD},
        )
        actors = json.loads(proc.stdout)
        self.assertEqual(len(actors), 11)
        for actor in actors:
            self.assertIn("health", actor["system"])


class NoSystemBranches(unittest.TestCase):
    """The rule the user set: system knowledge is data, never a code branch."""

    FORBIDDEN = re.compile(r"""["'](deltagreen|dnd5e|coc7|CoC7|pf2e|gurps)["']""")

    def test_resolver_has_no_system_ids(self):
        text = RESOLVER.read_text()
        hits = [ln for ln in text.splitlines() if self.FORBIDDEN.search(ln)]
        self.assertEqual(hits, [], f"system id in core code: {hits}")

    def test_cli_has_no_system_ids(self):
        text = (REPO / "bridge" / "systems" / "cli.mjs").read_text()
        hits = [ln for ln in text.splitlines() if self.FORBIDDEN.search(ln)]
        self.assertEqual(hits, [], f"system id in core code: {hits}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
