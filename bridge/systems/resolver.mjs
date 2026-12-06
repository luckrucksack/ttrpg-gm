/**
 * resolver.mjs — turn any game system's actor shape into meaning.
 *
 * Why this exists: the bridge used to map D&D 5e's `system.attributes.hp` and
 * then, worse, hardcode Delta Green's `system.health` / `wp` / `sanity`. Both
 * are guesses about one system dressed up as code, and every new system needed
 * another branch. This module replaces the branches with one resolver:
 *
 *   1. Enumerate what the actor's `system` object actually contains.
 *   2. Score each field against the *role* it could play (health, willpower,
 *      sanity, armor), using name evidence, value shape and position together.
 *   3. Accept a field only when the score clears a threshold and beats the
 *      runner-up. Otherwise report the role unresolved and hand back the field
 *      inventory, so the caller decides instead of being lied to.
 *
 * A resolved mapping is cached as a declarative profile (`systems/<id>.json`)
 * keyed by system id, with provenance. Profiles are data: adding a system is a
 * JSON file, not a code change. `cli.mjs` writes them; the MCP bridge and the
 * LevelDB reader both read them.
 *
 * No dependencies. Runs in Node 18+.
 */
import { readFileSync, readdirSync, existsSync } from "node:fs";
import { join } from "node:path";
import { homedir } from "node:os";

export const ROLES = ["health", "willpower", "sanity", "armor", "level"];

/** Name evidence, per role. Primary tokens are near-unambiguous; secondary
 *  ones are corroborating. Nothing here is a system name. */
const PRIMARY = {
  health: ["hp", "health", "hitpoints", "hitpoint", "vitality", "wounds", "wound"],
  willpower: ["wp", "willpower", "will", "resolve", "grit"],
  sanity: ["san", "sanity", "madness", "mental", "psyche"],
  armor: ["ac", "armor", "armour", "defense", "defence", "soak"],
  level: ["level", "lvl", "rank", "tier", "grade"],
};
const SECONDARY = {
  health: ["body", "life", "damage", "injury", "vigor", "endurance", "condition"],
  willpower: ["morale", "spirit", "determination", "composure", "stamina"],
  sanity: ["reason", "stress", "stability", "corruption"],
  armor: ["protection", "guard", "dr", "resist"],
  level: [],
};

/** Segments that mark a field as one entry in a collection, not a stat. */
const COLLECTION_SEGMENTS = new Set([
  "skills", "items", "spells", "actions", "features", "effects", "abilities",
  "conditions", "inventory", "traits", "talents", "moves", "powers",
]);

const RESOLVE_MIN = 3.0; // score needed to claim a role
const RESOLVE_MARGIN = 1.0; // lead over the runner-up
const MAX_DEPTH = 4;

export function defaultProfilesDir() {
  return process.env.TTRPG_SYSTEM_PROFILES || join(homedir(), "ttrpg_gm", "bridge", "systems");
}

function isPlainObject(v) {
  return !!v && typeof v === "object" && !Array.isArray(v);
}

/** Split a dot-path into lowercase word tokens, camelCase aware. */
export function tokens(path) {
  return String(path)
    .split(".")
    .flatMap((seg) => seg.replace(/([a-z0-9])([A-Z])/g, "$1 $2").split(/[^A-Za-z0-9]+/))
    .filter(Boolean)
    .map((t) => t.toLowerCase());
}

/**
 * Walk an actor's `system` object and describe every field that could hold a
 * number: plain numbers, `{value}` objects, and `{value,max}` pools.
 */
export function inventory(system, { maxDepth = MAX_DEPTH } = {}) {
  const out = [];
  const walk = (obj, path) => {
    if (!isPlainObject(obj) || path.length > maxDepth) return;
    for (const [key, val] of Object.entries(obj)) {
      if (key.startsWith("_") || key === "schema" || key === "version") continue;
      const here = [...path, key];
      const dotted = here.join(".");
      if (typeof val === "number" && Number.isFinite(val)) {
        out.push({ path: dotted, kind: "number", depth: here.length, sample: val });
      } else if (isPlainObject(val)) {
        const hasValue = typeof val.value === "number";
        const hasMax = typeof val.max === "number";
        if (hasValue) {
          out.push({
            path: dotted,
            kind: hasMax ? "pool" : "value",
            depth: here.length,
            sample: hasMax ? { value: val.value, max: val.max } : { value: val.value },
          });
        }
        walk(val, here);
      }
    }
  };
  walk(system || {}, []);
  return out;
}

function nameScore(role, toks) {
  const last = toks[toks.length - 1];
  let best = 0;
  for (const t of toks) {
    if (PRIMARY[role].includes(t)) best = Math.max(best, t === last ? 3 : 2);
    else if (SECONDARY[role].includes(t)) best = Math.max(best, t === last ? 2 : 1);
  }
  if (best) return best;
  // concatenated spellings ("hitpoints", "sanityloss")
  for (const t of toks) {
    for (const p of PRIMARY[role]) {
      if (p.length >= 3 && t.length > p.length && t.includes(p)) return 1.5;
    }
  }
  return 0;
}

/** Score one field as a candidate for one role. Returns null if no name evidence. */
export function score(role, field) {
  const toks = tokens(field.path);
  const n = nameScore(role, toks);
  if (!n) return null;
  let s = n;
  if (field.kind === "pool") s += 2;
  else if (field.kind === "value") s += 1;
  else s += 0.5;
  s -= 0.25 * Math.max(0, field.depth - 1);
  const collectionAt = toks.findIndex((t) => COLLECTION_SEGMENTS.has(t));
  if (collectionAt >= 0 && collectionAt < toks.length - 1) s -= 2;
  return Math.round(s * 100) / 100;
}

function shapeOf(field) {
  if (field.kind === "pool") return `{value, max}`;
  if (field.kind === "value") return `{value}`;
  return "number";
}

/**
 * Build a profile from a sample of actors. Every actor of the system is
 * consulted for presence (a real vital appears on all of them); the first
 * actor supplies the shape.
 */
export function buildProfile(actors, { systemId, title, version, method = "heuristic" } = {}) {
  const docs = (actors || []).filter((a) => isPlainObject(a?.system));
  const sample = docs[0];
  const roles = {};
  const unresolved = [];
  const claimed = new Set();

  if (!sample) {
    return { system: systemId || "unknown", title: title || "Unknown", roles: {}, unresolved: ROLES.slice(), provenance: { method: "none", reason: "no actor sample" } };
  }

  // Union of every actor's fields, with presence counts. A stat that is blank
  // on one sheet still belongs to the system; one that appears on a single
  // sheet out of eleven is probably not a system stat at all.
  const union = new Map();
  for (const a of docs) {
    for (const f of inventory(a.system)) {
      if (!union.has(f.path)) union.set(f.path, { ...f, present: 0 });
      union.get(f.path).present += 1;
    }
  }
  const inv = [...union.values()];
  const quorum = Math.max(1, Math.ceil(docs.length * 0.5));

  for (const role of ROLES) {
    const scored = inv
      .filter((f) => f.present >= quorum)
      .map((f) => ({ field: f, s: score(role, f) }))
      .filter((x) => x.s !== null)
      .sort((a, b) => b.s - a.s);
    const top = scored[0];
    // A child of the winner (attributes.hp.value) is the same stat, not a rival.
    const runnerUp = top && scored.find((x) => x.field.path !== top.field.path && !x.field.path.startsWith(top.field.path + "."));
    if (!top || top.s < RESOLVE_MIN || (runnerUp && top.s - runnerUp.s < RESOLVE_MARGIN)) {
      unresolved.push(role);
      continue;
    }
    const f = top.field;
    const why = [
      `name evidence on "${tokens(f.path).slice(-1)[0]}"`,
      `shape ${shapeOf(f)}`,
      `present on ${f.present}/${docs.length} actors`,
    ];
    if (runnerUp) why.push(`beat ${runnerUp.field.path} (${runnerUp.s})`);
    const entry = {
      path: f.path,
      value_path: f.kind === "pool" || f.kind === "value" ? `${f.path}.value` : f.path,
      max_path: f.kind === "pool" ? `${f.path}.max` : null,
      label: defaultLabel(role, f),
      confidence: Math.min(1, Math.round((top.s / 6) * 100) / 100),
      why,
    };
    roles[role] = entry;
    claimed.add(f.path);
  }

  const stats = inv
    .filter((f) => f.kind !== "number" && !claimed.has(f.path))
    .filter((f) => !tokens(f.path).some((t) => COLLECTION_SEGMENTS.has(t)))
    .filter((f) => f.depth <= 2)
    .slice(0, 12)
    .map((f) => ({ path: f.path, label: humanLabel(f.path), shape: shapeOf(f) }));

  return {
    system: systemId || "unknown",
    title: title || systemId || "Unknown",
    version: version || null,
    roles,
    unresolved,
    stats,
    provenance: {
      method,
      sample_actor: sample.name || sample._id || null,
      actors_sampled: docs.length,
      resolved_at: new Date().toISOString().slice(0, 10),
    },
  };
}

function defaultLabel(role, field) {
  const toks = tokens(field.path);
  const last = toks[toks.length - 1];
  if (last === "hp") return "HP";
  if (last === "wp") return "WP";
  if (last === "san") return "SAN";
  if (last === "ac") return "AC";
  return role.charAt(0).toUpperCase() + role.slice(1);
}

function humanLabel(path) {
  const last = String(path).split(".").slice(-1)[0];
  return last.replace(/([a-z0-9])([A-Z])/g, "$1 $2").replace(/[_-]+/g, " ").replace(/^./, (c) => c.toUpperCase());
}

/** Read a dot-path out of a nested object. */
export function getPath(obj, path) {
  if (!path) return undefined;
  let cur = obj;
  for (const seg of String(path).split(".")) {
    if (!isPlainObject(cur)) return undefined;
    cur = cur[seg];
  }
  return cur;
}

/**
 * Apply a profile (or a heuristic one) to an actor's system object.
 * Returns roles with value/max/label, plus everything that could not be
 * resolved so the caller can decide rather than be told a confident lie.
 */
export function applyProfile(system, profile) {
  const out = { profile: profile?.system || "unknown", method: profile?.provenance?.method || "none", roles: {}, unresolved: [], stats: [] };
  for (const role of ROLES) {
    const spec = profile?.roles?.[role];
    if (!spec) {
      out.unresolved.push(role);
      continue;
    }
    const value = getPath(system, spec.value_path);
    if (typeof value !== "number") {
      out.unresolved.push(role);
      continue;
    }
    const max = spec.max_path ? getPath(system, spec.max_path) : undefined;
    out.roles[role] = {
      value,
      max: typeof max === "number" ? max : null,
      label: spec.label || role,
      path: spec.value_path,
      root: spec.path,
    };
  }
  // What else is here: every other pool on the sheet, with its value, so a
  // caller has something to reason with when a role did not resolve.
  const inv = inventory(system);
  const claimed = [...Object.values(out.roles).flatMap((r) => [r.path, r.root].filter(Boolean))];
  const isClaimed = (p) => claimed.some((c) => p === c || p.startsWith(c + "."));
  out.stats = inv
    .filter((f) => f.kind !== "number")
    .filter((f) => !isClaimed(f.path))
    .filter((f) => !tokens(f.path).some((t) => COLLECTION_SEGMENTS.has(t)))
    .filter((f) => f.depth <= 2)
    .slice(0, 12)
    .map((f) => ({
      path: f.path,
      label: humanLabel(f.path),
      shape: shapeOf(f),
      value: typeof f.sample === "number" ? f.sample : f.sample.value,
    }));
  if (out.unresolved.length) {
    out.available = out.stats.map((f) => ({ path: f.path, shape: f.shape, sample: f.value }));
  }
  return out;
}

export function loadProfile(systemId, dir = defaultProfilesDir()) {
  if (!systemId) return null;
  const p = join(dir, `${systemId}.json`);
  if (!existsSync(p)) return null;
  try {
    return JSON.parse(readFileSync(p, "utf8"));
  } catch (e) {
    return null;
  }
}

export function listProfiles(dir = defaultProfilesDir()) {
  if (!existsSync(dir)) return [];
  return readdirSync(dir).filter((f) => f.endsWith(".json") && !f.startsWith("_")).map((f) => f.replace(/\.json$/, ""));
}

/**
 * Fold a model's proposal into a profile, for the roles the heuristics left
 * open. Every proposed path must already exist in the inventory and be
 * numeric; anything else is dropped, so a hallucinated path can never reach a
 * caller. Pure and offline — the network call happens in cli.mjs.
 */
export function applyModelProposal(profile, mapping, fields) {
  const byPath = new Map(fields.map((f) => [f.path, f]));
  const still = [];
  const applied = [];
  for (const role of profile.unresolved || []) {
    let path = String(mapping?.[role] ?? "")
      .replace(/\s*\((?:number|\{value(?:,\s*max)?\})\)\s*$/i, "")
      .replace(/\s+number$/i, "")
      .trim();
    // "health.value" when the list also has "health" as a pool means the pool.
    if (path.endsWith(".value") && byPath.get(path.slice(0, -6))?.shape === "{value, max}") {
      path = path.slice(0, -6);
    }
    const f = byPath.get(path);
    if (!f) {
      still.push(role);
      continue;
    }
    const pool = f.shape === "{value, max}";
    profile.roles[role] = {
      path,
      value_path: pool ? `${path}.value` : path,
      max_path: pool ? `${path}.max` : null,
      label: role === "health" ? "Health" : role.charAt(0).toUpperCase() + role.slice(1),
      confidence: 0.6,
      why: ["model proposal, validated against the field inventory"],
    };
    applied.push(role);
  }
  profile.unresolved = still;
  profile.provenance = { ...(profile.provenance || {}), method: "heuristic+model", model_roles: applied, model_proposal: mapping };
  return profile;
}

const _profileCache = new Map();

/**
 * Profile for a system: the cached file if there is one, else a heuristic
 * profile built once from every actor sampled and kept for this process.
 * Building from the whole sample matters: a field that is missing on one actor
 * is not a missing stat, it is a blank on that sheet.
 */
export function profileFor(systemId, sampleActors, { profilesDir } = {}) {
  const cached = loadProfile(systemId, profilesDir);
  if (cached) return cached;
  const key = systemId || "unknown";
  if (_profileCache.has(key)) return _profileCache.get(key);
  const p = buildProfile(sampleActors || [], { systemId: key, method: "heuristic" });
  if ((sampleActors || []).length) _profileCache.set(key, p);
  return p;
}

/**
 * The one entry point everything routes through: given an actor's `system`
 * object and the world's system id, return the vitals by meaning.
 * Pass `sampleActors` (the world's actors) so the heuristic can be built from
 * the whole set rather than one sheet.
 */
export function resolveActorVitals(system, { systemId, profilesDir, sampleActors } = {}) {
  const profile = profileFor(systemId, sampleActors, { profilesDir });
  const applied = applyProfile(system, profile);
  applied.profile = systemId || "unknown";
  applied.method = profile?.provenance?.method || "none";
  if (applied.method === "heuristic" && applied.unresolved.length) {
    applied.hint = systemId
      ? `no cached profile for "${systemId}" — run: node bridge/systems/cli.mjs discover --system ${systemId}`
      : "world did not report a system id";
  }
  return applied;
}

/** Render one actor's vitals as a compact line, for CLIs and tests. */
export function formatVitals(v) {
  const parts = [];
  for (const role of ROLES) {
    const r = v.roles[role];
    if (!r) continue;
    parts.push(`${r.label} ${r.value}${r.max !== null ? "/" + r.max : ""}`);
  }
  let line = parts.join("  ");
  if (v.unresolved.length) line += `  [unresolved: ${v.unresolved.join(", ")}]`;
  return line.trim();
}
