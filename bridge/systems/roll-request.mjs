/**
 * roll-request.mjs — what the bridge is allowed to ask a Foundry client to roll,
 * and how it is allowed to describe the answer.
 *
 * The dice handler in the vendored MCP package is generated from a patch, so it
 * is not in git and not in CI. The rules that matter live here instead, where
 * they can be read, reviewed and tested without a Foundry world: this file
 * decides visibility, builds the request, and renders the card. The handler
 * does the fetch and nothing else.
 *
 * Three rules, all of them the owner's:
 *
 * 1. Public is the default. A secret roll is the exception, and the exception
 *    carries the reason it is secret — refused outright if it does not.
 * 2. Nothing is evaluated here. The request names a formula or a system roll
 *    entry point; Foundry produces the number. There is no evaluator in this
 *    file, and no path that invents a total.
 * 3. The card says what actually happened. If a number came back, the card says
 *    Foundry rolled it; if nothing came back, the card says no roll was made
 *    and no number is shown.
 */

export const PUBLIC = "public";
export const GM_ONLY = "gm";

/** How a roll is shown, or why it cannot be. */
export function visibility({ secret = false, reason = null } = {}) {
  if (!secret) return { ok: true, messageMode: PUBLIC, secretReason: null };
  const why = String(reason ?? "").trim();
  if (!why) {
    return {
      ok: false,
      messageMode: null,
      secretReason: null,
      refusal:
        "No roll made: a secret roll must say why it is secret. Pass `reason` with the sentence " +
        'a player could read later ("does the agent notice the tail?"), or roll it publicly.',
    };
  }
  return { ok: true, messageMode: GM_ONLY, secretReason: why };
}

/**
 * The key a system's roll factory wants is the entry's own name inside its
 * container, not the leaf value: `skills.alertness.proficiency` rolls
 * `alertness`, and `statistics.str.value` rolls `str`.
 */
export function keyFromPath(path) {
  const parts = String(path).split(".");
  return parts.length > 1 ? parts[1] : parts[0];
}

/** The container a sheet path lives in, which is what a roll type is keyed by. */
export function containerOf(path) {
  return String(path).split(".")[0];
}

/** A bare formula: Foundry evaluates it with its own Roll class. */
export function bareRollRequest({ formula, reason = null, secret = false, post = true, count = 1 }) {
  const shown = visibility({ secret, reason });
  if (!shown.ok) return { ok: false, refusal: shown.refusal };
  if (!formula || typeof formula !== "string") {
    return { ok: false, refusal: "No roll made: give an `actor` and `check` for a check, or a bare `formula` for damage and tables." };
  }
  const times = Math.max(1, Math.min(1000, Number(count) || 1));
  return {
    ok: true,
    request: {
      formula,
      count: times,
      messageMode: shown.messageMode,
      reason: reason ?? null,
      secretReason: shown.secretReason,
      post: post !== false,
    },
  };
}

/**
 * A named check: the game system's own factory builds the roll, so the system
 * computes the target and the system evaluates the dice.
 */
export function checkRollRequest({ actorId, path, spec, modifier = 0, reason = null, secret = false }) {
  const shown = visibility({ secret, reason });
  if (!shown.ok) return { ok: false, refusal: shown.refusal };
  const rolltypes = spec?.rolltypes ?? {};
  const container = containerOf(path);
  const rolltype = rolltypes[container];
  if (!rolltype) {
    return {
      ok: false,
      refusal:
        `No roll made: the system profile names no roll type for "${container}". ` +
        "Add it to roll.module.rolltypes in the system profile, or roll it as a bare formula.",
    };
  }
  return {
    ok: true,
    request: {
      actorId,
      modifier: Number(modifier) || 0,
      messageMode: shown.messageMode,
      secretReason: shown.secretReason,
      reason: reason ?? null,
      check: { name: path, path },
      module: {
        import: spec.import,
        factory: spec.factory,
        process: spec.process,
        dataset: { rolltype, key: keyFromPath(path) },
      },
    },
  };
}

/** Where a roll ended up, said plainly. */
function postedLine(payload) {
  if (payload.chatMessageId) {
    const where = payload.messageMode === PUBLIC ? "public chat" : `messageMode "${payload.messageMode}"`;
    return `**Posted:** ${where} (${payload.chatMessageId})`;
  }
  return "**Posted:** not in chat (post=false)";
}

/** The card for a bare formula, from what Foundry returned. */
export function renderBareRoll(payload, { reason = null } = {}) {
  const lines = ["🎲 **Dice Roll**", `**Formula:** ${payload.formula}`];
  if (payload.count > 1) {
    lines.push(`**Rolls:** ${payload.count}`);
    lines.push(`**Totals:** ${(payload.totals ?? []).join(",")}`);
  } else {
    lines.push(`**Total:** ${payload.total}`);
    const faces = (payload.terms ?? []).flatMap((t) => t.results ?? []);
    if (faces.length) lines.push(`**Dice:** ${faces.join(", ")}`);
  }
  if (reason) lines.push(`**Reason:** ${reason}`);
  lines.push("**Engine:** Foundry Roll engine, evaluated in Foundry");
  lines.push(postedLine(payload));
  return lines.join("\n");
}

/** The card for a named check, from what the game system returned. */
export function renderCheckRoll({ payload, actorName, label, mode, reason = null }) {
  const lines = [`🎲 **${actorName} — ${label}**`];
  const modifier = Number(payload.modifier ?? 0);
  const hasTarget = payload.target !== null && payload.target !== undefined;
  if (hasTarget) {
    const base = payload.baseTarget ?? payload.target;
    const adjusted = modifier ? ` (base ${base}, ${modifier > 0 ? "+" : "−"}${Math.abs(modifier)} situational)` : "";
    lines.push(`**Target:** ${payload.target}${adjusted}`);
  }
  lines.push(`**Roll:** ${payload.total}`);
  if (payload.formula) lines.push(`**Formula:** ${payload.formula}`);
  if (hasTarget) {
    const success = mode === "under" ? payload.total <= payload.target : payload.total >= payload.target;
    lines.push(`**Outcome:** ${success ? "success" : "failure"}`);
  }
  if (reason) lines.push(`**Reason:** ${reason}`);
  lines.push(`**Engine:** ${payload.systemLabel ?? "the game system"}, rolled in Foundry`);
  lines.push(postedLine(payload));
  return lines.join("\n");
}
