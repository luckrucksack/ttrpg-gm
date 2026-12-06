/**
 * Composing a check from the sheet, for any game system.
 *
 * `roll_dice("1d100")` rolls a die and nothing else: no skill value, no
 * modifier, no target. At the table that is the bug the owner keeps hitting —
 * "sometimes the system forgets to add adjustments to the rolls" — because the
 * number the player sees is the die alone and the adjustment lives only in the
 * GM's head, where it can be dropped.
 *
 * So a check is composed, not hand-written:
 *
 *   1. the requested check name ("Alertness", "Stealth", "SAN") is matched
 *      against the actor's own sheet by meaning — token overlap against the
 *      field paths, never a table of game-system names;
 *   2. the value found there is turned into a roll by the system's profile,
 *      which is data: `roll: {die, mode}` says whether this game rolls under a
 *      target or adds a bonus over one;
 *   3. every part of the arithmetic is returned so the caller can print it. A
 *      dropped adjustment then shows on the table instead of silently changing
 *      the odds.
 *
 * Nothing is guessed. A check that cannot be found, or a system with no roll
 * spec, comes back as a refusal naming what was searched and what the sheet
 * actually holds.
 *
 * No dependencies. Runs in Node 18+.
 */
import { inventory, tokens, getPath } from "./resolver.mjs";

/** Score one candidate path against the requested check name. */
function matchScore(wanted, path) {
  const pathTokens = tokens(path);
  let score = 0;
  let matched = 0;
  for (const want of wanted) {
    let best = 0;
    for (const have of pathTokens) {
      if (have === want) best = Math.max(best, 3);
      else if (have.startsWith(want) || want.startsWith(have)) best = Math.max(best, 2);
      // Loose containment only for words long enough to mean something: "int"
      // inside "humint" is a coincidence, not a match.
      else if (have.length >= 4 && want.length >= 4 && (have.includes(want) || want.includes(have))) {
        best = Math.max(best, 1);
      }
    }
    if (best) matched += 1;
    score += best;
  }
  if (!matched) return 0;
  // Every word the caller used should appear somewhere in the path.
  score *= matched / wanted.length;
  // Prefer the shallowest field that fits: `skills.alertness` over
  // `skills.alertness.subfields.value`.
  score -= 0.1 * Math.max(0, pathTokens.length - 1);
  return Math.round(score * 100) / 100;
}

/** Every path on the sheet whose name matches, whatever it holds (null included). */
function namedPaths(system, wanted, depth = 4) {
  const out = [];
  const walk = (obj, path) => {
    if (!obj || typeof obj !== "object" || Array.isArray(obj) || path.length > depth) return;
    for (const [key, val] of Object.entries(obj)) {
      if (key.startsWith("_")) continue;
      const here = [...path, key];
      if (matchScore(wanted, here.join(".")) > 0) out.push(here.join("."));
      if (val && typeof val === "object" && !Array.isArray(val)) walk(val, here);
    }
  };
  walk(system, []);
  return out;
}

function numericValue(system, field) {
  if (field.kind === "number") {
    const v = getPath(system, field.path);
    return typeof v === "number" ? v : null;
  }
  if (field.kind === "value" || field.kind === "pool") {
    const v = getPath(system, field.path);
    return typeof v === "number" ? v : null;
  }
  return null;
}

/**
 * Find the sheet value a named check refers to.
 *
 * @returns {{ok: true, value: number, path: string, label: string, confidence: number}
 *          | {ok: false, reason: string, candidates: Array<{path: string, value: number}>}}
 */
export function findCheck(system, name) {
  const wanted = tokens(String(name || "")).filter(Boolean);
  if (!wanted.length) {
    return { ok: false, reason: "no check name given", candidates: [] };
  }
  const fields = inventory(system);
  const scored = [];
  for (const field of fields) {
    const value = numericValue(system, field);
    if (value === null) continue;
    const score = matchScore(wanted, field.path);
    if (score <= 0) continue;
    scored.push({ path: field.path, value, score });
  }
  scored.sort((a, b) => b.score - a.score || a.path.length - b.path.length);
  if (!scored.length) {
    // A named field that holds no number is not a missing field: say which one
    // it is, so the caller knows the sheet has the skill and it is blank.
    const named = namedPaths(system, wanted);
    const blank = named
      .filter((path) => !named.some((other) => other !== path && path.startsWith(`${other}.`)))
      .slice(0, 6);
    return {
      ok: false,
      reason: blank.length
        ? `"${name}" is on the sheet but holds no number`
        : `nothing on the sheet is named like "${name}"`,
      blank,
      candidates: [],
    };
  }
  const best = scored[0];
  const runnerUp = scored[1];
  // A single weak word ("value", "current") must not become a confident answer:
  // require either a strong match or a clear margin over the runner-up.
  if (best.score < 2 || (runnerUp && best.score - runnerUp.score < 0.5)) {
    return {
      ok: false,
      reason: `"${name}" does not single out one field on this sheet; name it as a path`,
      candidates: scored.slice(0, 6).map(({ path, value }) => ({ path, value })),
    };
  }
  return {
    ok: true,
    value: best.value,
    path: best.path,
    label: String(name).trim(),
    confidence: best.score,
  };
}

/**
 * Turn a named check into a roll, using the system's profile.
 *
 * @param system   the actor's raw `system` object
 * @param profile  the system profile (bridge/systems/<system>.json); `roll` is
 *                 `{die, mode, multiplier?, multiplier_paths?}`
 * @param check    what the caller asked for, e.g. "Alertness"
 * @param modifier any situational adjustment the GM intends (+20, -10)
 */
export function composeCheck({ system, profile, check, modifier = 0 }) {
  const spec = profile?.roll;
  if (!spec || !spec.die || !spec.mode) {
    return {
      ok: false,
      reason: profile?.system
        ? `no roll spec for system "${profile.system}"`
        : "no system profile, so no roll spec",
      needs:
        'add "roll": {"die": "1d100", "mode": "under"|"over"} to the system profile',
      candidates: [],
    };
  }
  if (spec.mode !== "under" && spec.mode !== "over") {
    return {
      ok: false,
      reason: `roll.mode must be "under" or "over", not "${spec.mode}"`,
      candidates: [],
    };
  }
  const found = findCheck(system, check);
  if (!found.ok) return { ...found, needs: "name the check as the sheet spells it" };

  const parts = [];
  let value = found.value;
  let note = "";
  const multiplier = Number(spec.multiplier);
  const multiplierPaths = spec.multiplier_paths || [];
  const underMultiplier = multiplierPaths.some((p) => found.path === p || found.path.startsWith(`${p}.`));
  if (multiplier > 1 && underMultiplier) {
    parts.push(`${found.label} ${found.value} x ${multiplier}`);
    value = found.value * multiplier;
    note = `x${multiplier} comes from the system profile (${profile.system}), not from the sheet; the sheet holds ${found.value}.`;
  } else {
    parts.push(`${found.label} ${found.value}`);
  }
  if (modifier) {
    parts.push(`${modifier > 0 ? "+" : "-"}${Math.abs(modifier)} situational`);
  }
  const total = value + modifier;
  const formula =
    spec.mode === "under"
      ? spec.die
      : `${spec.die}${total < 0 ? "-" : "+"}${Math.abs(total)}`;
  return {
    ok: true,
    formula,
    mode: spec.mode,
    die: spec.die,
    value: found.value,
    path: found.path,
    modifier,
    target: spec.mode === "under" ? total : null,
    bonus: spec.mode === "over" ? total : null,
    parts,
    note,
    confidence: found.confidence,
  };
}

/** One line a GM can read at the table: the arithmetic and what to roll. */
export function describeComposition(c) {
  if (!c?.ok) return "";
  const arithmetic = c.parts.join(" ");
  return c.mode === "under"
    ? `${arithmetic} = ${c.target} — roll ${c.formula}, under ${c.target}`
    : `${arithmetic} = ${c.bonus >= 0 ? "+" : ""}${c.bonus} — roll ${c.formula}`;
}

/** Read the outcome of a roll against a composed check. */
export function judge(composition, total) {
  if (!composition?.ok) return null;
  if (composition.mode === "under") {
    return total <= composition.target
      ? { success: true, margin: composition.target - total, text: `${total} is under ${composition.target}` }
      : { success: false, margin: total - composition.target, text: `${total} is over ${composition.target}` };
  }
  return { success: null, margin: null, text: `${total} total` };
}
