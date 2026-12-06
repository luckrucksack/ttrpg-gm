#!/usr/bin/env node
/**
 * Tests for composing a check from a sheet (bridge/systems/roll.mjs).
 *
 * Pure: no Foundry, no network. The sheets below are shapes, not game systems —
 * that is the point of the module, so the tests hold it to it.
 */
import assert from "node:assert/strict";
import { composeCheck, describeComposition, findCheck, judge } from "../bridge/systems/roll.mjs";

let passed = 0;
const check = (label, fn) => {
  try {
    fn();
    passed += 1;
    console.log(`  ok  ${label}`);
  } catch (err) {
    console.error(`  FAIL ${label}\n       ${err.message}`);
    process.exitCode = 1;
  }
};

const underProfile = { system: "percentile", roll: { die: "1d100", mode: "under" } };
const overProfile = { system: "bonus", roll: { die: "1d20", mode: "over" } };

const percentileSheet = {
  skills: {
    alertness: { proficiency: 30 },
    stealth: { proficiency: null },
    drive: 20,
  },
  statistics: { str: { value: 14, x5: 70 } },
};

const bonusSheet = {
  abilities: { strength: { mod: 3 } },
  proficiency: 2,
};

check("a skill composes from the sheet", () => {
  const c = composeCheck({ system: percentileSheet, profile: underProfile, check: "Alertness" });
  assert.equal(c.ok, true);
  assert.equal(c.formula, "1d100");
  assert.equal(c.target, 30);
  assert.equal(describeComposition(c), "Alertness 30 = 30 — roll 1d100, under 30");
});

check("a situational modifier reaches the target", () => {
  const c = composeCheck({ system: percentileSheet, profile: underProfile, check: "Alertness", modifier: -20 });
  assert.equal(c.target, 10);
  assert.match(describeComposition(c), /-20 situational/);
});

check("a plain number field is a check too", () => {
  const c = composeCheck({ system: percentileSheet, profile: underProfile, check: "Drive" });
  assert.equal(c.ok, true);
  assert.equal(c.target, 20);
});

check("an ambiguous name is refused with candidates", () => {
  const c = composeCheck({ system: percentileSheet, profile: underProfile, check: "STR" });
  assert.equal(c.ok, false);
  assert.ok(c.candidates.length >= 2, "both STR fields should be offered");
  assert.ok(c.candidates.some((x) => x.path === "statistics.str.x5"));
});

check("the exact path resolves the ambiguity", () => {
  const c = composeCheck({ system: percentileSheet, profile: underProfile, check: "statistics.str.x5" });
  assert.equal(c.ok, true);
  assert.equal(c.target, 70);
});

check("a blank field is named, not guessed", () => {
  const c = composeCheck({ system: percentileSheet, profile: underProfile, check: "Stealth" });
  assert.equal(c.ok, false);
  assert.deepEqual(c.blank, ["skills.stealth"]);
  assert.match(c.reason, /holds no number/);
});

check("an unknown name is refused", () => {
  const c = composeCheck({ system: percentileSheet, profile: underProfile, check: "Basketweaving" });
  assert.equal(c.ok, false);
  assert.match(c.reason, /nothing on the sheet/);
});

check("a system with no roll spec is refused, and says what it needs", () => {
  const c = composeCheck({ system: percentileSheet, profile: { system: "mystery" }, check: "Alertness" });
  assert.equal(c.ok, false);
  assert.match(c.reason, /no roll spec/);
  assert.match(c.needs, /roll/);
});

check("roll-over systems put the value in the formula", () => {
  const c = composeCheck({ system: bonusSheet, profile: overProfile, check: "Strength", modifier: 2 });
  assert.equal(c.ok, true);
  assert.equal(c.formula, "1d20+5");
  assert.equal(c.bonus, 5);
});

check("roll-over with a negative total composes a subtraction", () => {
  const c = composeCheck({ system: bonusSheet, profile: overProfile, check: "Strength", modifier: -5 });
  assert.equal(c.formula, "1d20-2");
});

check("judging a roll-under check reports the margin", () => {
  const c = composeCheck({ system: percentileSheet, profile: underProfile, check: "Alertness" });
  assert.deepEqual(judge(c, 12), { success: true, margin: 18, text: "12 is under 30" });
  assert.equal(judge(c, 88).success, false);
  assert.equal(judge(c, 30).success, true, "equal to the target is a success in a roll-under system");
});

check("a three-letter fragment inside a longer word is not a match", () => {
  const sheet = { skills: { humint: 40, intimidate: 20 } };
  const found = findCheck(sheet, "HUMINT");
  assert.equal(found.ok, true);
  assert.equal(found.path, "skills.humint");
});

console.log(`\n${passed} checks passed`);
