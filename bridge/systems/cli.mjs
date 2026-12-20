#!/usr/bin/env node
/**
 * cli.mjs — build and inspect the system profiles the resolver reads.
 *
 *   node bridge/systems/cli.mjs discover --system deltagreen   # write the profile
 *   node bridge/systems/cli.mjs discover --system x --model    # ask a model about unresolved roles
 *   node bridge/systems/cli.mjs show --system deltagreen
 *   node bridge/systems/cli.mjs resolve --actor Ghent
 *
 * `discover` reads the world through bridge/foundry/read-world.cjs (the LevelDB
 * reader), samples every actor, and writes systems/<id>.json with provenance.
 * The model is consulted at most once, only for roles the heuristics could not
 * settle, and only when --model is passed. Everything after that is a file
 * read: deterministic, offline, free.
 */
import { spawnSync } from "node:child_process";
import { readFileSync, writeFileSync, mkdirSync, readdirSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { homedir } from "node:os";
import { buildProfile, inventory, applyProfile, formatVitals, defaultProfilesDir, tokens, applyModelProposal, loadProfile } from "./resolver.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const READER = join(HERE, "..", "foundry", "read-world.cjs");
const argv = process.argv.slice(2);
const cmd = argv[0];

function flag(name, fallback = null) {
  const i = argv.indexOf("--" + name);
  return i >= 0 && argv[i + 1] && !argv[i + 1].startsWith("--") ? argv[i + 1] : fallback;
}
const has = (name) => argv.includes("--" + name);

function reader(args) {
  const r = spawnSync(process.execPath, [READER, ...args], { encoding: "utf8", maxBuffer: 64 * 1024 * 1024 });
  if (r.status !== 0) throw new Error(`read-world.cjs ${args.join(" ")} failed: ${(r.stderr || "").trim()}`);
  return r.stdout;
}

function worldManifest() {
  const base = join(homedir(), "Library/Application Support/FoundryVTT/Data/worlds");
  let world = process.env.FOUNDRY_WORLD || flag("world");
  if (!world) {
    // Never assume a world name: use the only one, or ask.
    const worlds = readdirSync(base, { withFileTypes: true }).filter((d) => d.isDirectory()).map((d) => d.name);
    if (worlds.length !== 1) throw new Error(`several worlds (${worlds.join(", ")}) — pass --world`);
    world = worlds[0];
  }
  const w = JSON.parse(readFileSync(join(base, world, "world.json"), "utf8"));
  return { id: w.system || "unknown", title: w.title || w.id, version: w.systemVersion || null, worldId: w.id };
}

function apiKey() {
  if (process.env.OPENROUTER_API_KEY) return process.env.OPENROUTER_API_KEY;
  try {
    const env = readFileSync(join(homedir(), ".hermes", ".env"), "utf8");
    const m = env.match(/^\s*OPENROUTER_API_KEY\s*=\s*(.+)$/m);
    return m ? m[1].trim().replace(/^["']|["']$/g, "") : null;
  } catch (e) {
    return null;
  }
}

/** Ask a model once, for the roles the heuristics could not settle. */
async function consultModel({ title, roles, fields }) {
  const key = apiKey();
  if (!key) return { error: "no OPENROUTER_API_KEY available" };
  const prompt = [
    `A tabletop RPG system named "${title}" has actor sheets with these numeric fields:`,
    "",
    ...fields.map((f) => `- ${f.path} (${f.shape}) sample: ${JSON.stringify(f.sample)}`),
    "",
    `The roles still unmapped: ${roles.join(", ")}.`,
    "Map each role to the field that carries it in THIS system, by meaning.",
    'Reply with JSON only, no prose: {"health": "path.or.null", "willpower": "path.or.null", "sanity": "path.or.null", "armor": "path.or.null"}',
    "Use null when the system genuinely has no such stat. Never invent a path that is not in the list.",
  ].join("\n");
  const body = JSON.stringify({
    model: process.env.TTRPG_RESOLVE_MODEL || "deepseek/deepseek-chat",
    messages: [{ role: "user", content: prompt }],
    temperature: 0,
    max_tokens: 1500,
    response_format: { type: "json_object" },
  });
  const res = await fetch("https://openrouter.ai/api/v1/chat/completions", {
    method: "POST",
    headers: { "content-type": "application/json", authorization: `Bearer ${key}` },
    body,
  });
  if (!res.ok) return { error: `model call failed: HTTP ${res.status}` };
  const data = await res.json();
  const msg = data?.choices?.[0]?.message || {};
  // Reasoning models can spend the whole budget thinking and leave content
  // null; the answer is still in the message.
  const text = msg.content || "";
  const json = text.match(/\{[\s\S]*\}/);
  if (!json) {
    return {
      error: `model reply had no JSON object (finish=${data?.choices?.[0]?.finish_reason})`,
      raw: (text || msg.reasoning || "").slice(0, 300),
    };
  }
  try {
    return { mapping: JSON.parse(json[0]) };
  } catch (e) {
    return { error: "model reply was not valid JSON", raw: text.slice(0, 200) };
  }
}

async function discover() {
  const manifest = worldManifest();
  const systemId = flag("system", manifest.id);
  const actors = JSON.parse(reader(["dump", "actors"]));
  const profile = buildProfile(actors, { systemId, title: manifest.title, version: manifest.version });
  profile.provenance.world = manifest.worldId;
  profile.provenance.source = "bridge/foundry/read-world.cjs dump actors";

  // A roll spec is authored from the system's own entry points; the heuristics
  // cannot discover one, because "which exported function rolls a check" is not
  // visible in an actor's shape. Rebuilding the profile must carry it over, or
  // every `discover` would silently disable checks for the whole world.
  const prior = loadProfile(systemId);
  if (prior?.roll) {
    profile.roll = prior.roll;
    profile.provenance.roll = "carried over from the previous profile (authored, not discovered)";
  }

  if (has("model") && profile.unresolved.length) {
    const sample = actors.find((a) => a?.system);
    const fields = inventory(sample.system)
      .filter((f) => !tokens(f.path).some((t) => ["skills", "items", "spells", "actions", "features"].includes(t)))
      .filter((f) => f.depth <= 3)
      .slice(0, 40)
      .map((f) => ({
        path: f.path,
        shape: f.kind === "pool" ? "{value, max}" : f.kind === "value" ? "{value}" : "number",
        sample: f.sample,
      }));
    const res = await consultModel({ title: manifest.title, roles: profile.unresolved, fields });
    if (res.mapping) {
      applyModelProposal(profile, res.mapping, fields);
      profile.provenance.model = process.env.TTRPG_RESOLVE_MODEL || "deepseek/deepseek-chat";
    } else {
      profile.provenance.model_error = res.error;
      if (res.raw) profile.provenance.model_raw = res.raw;
    }
  }

  const dir = defaultProfilesDir();
  mkdirSync(dir, { recursive: true });
  const out = join(dir, `${systemId}.json`);
  writeFileSync(out, JSON.stringify(profile, null, 2) + "\n");
  console.log(`wrote ${out}`);
  showProfile(profile);
}

function showProfile(p) {
  console.log(`\nsystem: ${p.system} (${p.title}${p.version ? " " + p.version : ""})  method: ${p.provenance?.method}`);
  for (const [role, spec] of Object.entries(p.roles || {})) {
    console.log(`  ${role.padEnd(10)} ${spec.value_path.padEnd(28)} ${spec.label.padEnd(8)} conf ${spec.confidence}  (${spec.why?.[0] || ""})`);
  }
  if (p.unresolved?.length) console.log(`  unresolved: ${p.unresolved.join(", ")}`);
  if (p.provenance?.model_error) console.log(`  model: ${p.provenance.model_error}`);
}

function show() {
  const id = flag("system");
  if (!id) throw new Error("--system is required");
  const p = JSON.parse(readFileSync(join(defaultProfilesDir(), `${id}.json`), "utf8"));
  showProfile(p);
}

function resolveOne() {
  const who = flag("actor");
  if (!who) throw new Error("--actor is required");
  const manifest = worldManifest();
  const actors = JSON.parse(reader(["dump", "actors"]));
  const target = actors.find((a) => a.name === who || a._id === who);
  if (!target) throw new Error("actor not found: " + who);
  const profile = JSON.parse(readFileSync(join(defaultProfilesDir(), `${manifest.id}.json`), "utf8"));
  const v = applyProfile(target.system, profile);
  console.log(`${target.name} (${target.type}) [${profile.system}]`);
  console.log(formatVitals(v));
  for (const role of v.unresolved) {
    const avail = v.available.slice(0, 5).map((f) => `${f.path} ${f.shape}`).join(", ");
    console.log(`  unresolved ${role} — present: ${avail}`);
  }
}

try {
  if (cmd === "discover") await discover();
  else if (cmd === "show") show();
  else if (cmd === "resolve") resolveOne();
  else {
    console.error("usage: cli.mjs <discover|show|resolve> [--system id] [--actor name] [--model] [--world id]");
    process.exit(2);
  }
} catch (e) {
  console.error(String(e.message || e));
  process.exit(1);
}
