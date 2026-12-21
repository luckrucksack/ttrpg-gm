#!/usr/bin/env node
/*
 * read-world.cjs — ground truth for the whole Foundry world, read from the
 * world's own LevelDB instead of the MCP bridge cache.
 *
 * Collections covered: actors (with embedded items), world items, journals
 * (with pages), scenes (with tokens), chat messages, combats.
 *
 * Safe while Foundry runs: each collection is copied to a temp dir first.
 *
 * Usage:
 *   node bridge/foundry/read-world.cjs list actors|items|journals|scenes|messages|combats
 *   node bridge/foundry/read-world.cjs actor <id|name>
 *   node bridge/foundry/read-world.cjs item <id|name>
 *   node bridge/foundry/read-world.cjs journal <id|name>
 *   node bridge/foundry/read-world.cjs scene <id|name>
 *   node bridge/foundry/read-world.cjs messages [--limit N]
 *   node bridge/foundry/read-world.cjs combat
 *   node bridge/foundry/read-world.cjs dump <collection>   # raw documents, for the resolver
 * Add --json for machine output.
 *
 * Actor vitals are resolved by meaning (bridge/systems/resolver.mjs), not by
 * this world's system name: the world's system id picks a cached profile, and
 * an unknown system falls back to a heuristic mapping that reports what it
 * could not resolve instead of guessing.
 *
 * Env: FOUNDRY_WORLD (explicit world; else the only world there is,
 *      else the one Foundry has active)
 *      CLASSIC_LEVEL (default Foundry's bundled module)
 */
const fs = require("fs");
const os = require("os");
const path = require("path");

const args = process.argv.slice(2);
const asJson = args.includes("--json");
const argv = args.filter((a) => a !== "--json");
const limitIdx = argv.indexOf("--limit");
const limit = limitIdx >= 0 ? Number(argv[limitIdx + 1]) || 20 : 20;
if (limitIdx >= 0) argv.splice(limitIdx, 2);

const WORLDS_ROOT = path.join(os.homedir(), "Library/Application Support/FoundryVTT/Data/worlds");
const FOUNDRY_CONFIG =
  process.env.FOUNDRY_CONFIG ||
  path.join(os.homedir(), "Library/Application Support/FoundryVTT/Config/options.json");

// The world Foundry itself has active, read from Foundry's own config. That is
// the only authoritative answer to which world is live, and the launchd job
// sets the same value, so it is the right tie-breaker once several worlds
// exist on disk.
function activeWorld() {
  try {
    const cfg = JSON.parse(fs.readFileSync(FOUNDRY_CONFIG, "utf8"));
    return typeof cfg.world === "string" && cfg.world ? cfg.world : null;
  } catch (e) {
    return null;
  }
}

// Never infer a world name. Order: an explicit FOUNDRY_WORLD, then the only
// world there is, then the world Foundry has active; otherwise refuse and name
// the candidates. A second world must not break every reader, and the wrong
// world must never be read silently.
function pickWorld() {
  if (process.env.FOUNDRY_WORLD) return process.env.FOUNDRY_WORLD;
  let dirs = [];
  try {
    dirs = fs.readdirSync(WORLDS_ROOT, { withFileTypes: true }).filter((d) => d.isDirectory()).map((d) => d.name);
  } catch (e) {
    throw new Error("no Foundry data directory at " + WORLDS_ROOT);
  }
  if (dirs.length === 1) return dirs[0];
  const active = activeWorld();
  if (active && dirs.includes(active)) return active;
  throw new Error(
    `several worlds (${dirs.join(", ")}) and none is named in ${FOUNDRY_CONFIG} — set FOUNDRY_WORLD`
  );
}
const world = pickWorld();
const dataRoot = path.join(WORLDS_ROOT, world, "data");
const classicPath =
  process.env.CLASSIC_LEVEL ||
  "/Applications/FoundryVTT.app/Contents/Resources/app/node_modules/classic-level";

// The world's own manifest names its game system. Never infer it from the
// world folder name, and never hardcode a system id.
function worldSystem() {
  const manifest = path.join(path.dirname(dataRoot), "world.json");
  try {
    const w = JSON.parse(fs.readFileSync(manifest, "utf8"));
    return { id: w.system || "unknown", title: w.title || w.id || "unknown", version: w.systemVersion || null };
  } catch (e) {
    return { id: "unknown", title: "unknown", version: null };
  }
}

let ClassicLevel;
// loaded in main(): the resolver is ESM, this file is CommonJS
let resolveActorVitals, formatVitals;
try {
  ({ ClassicLevel } = require(classicPath));
} catch (e) {
  console.error("cannot load classic-level at " + classicPath);
  process.exit(1);
}

const COLLECTIONS = {
  actors: "actors",
  items: "items",
  journals: "journal",
  scenes: "scenes",
  messages: "messages",
  combats: "combats",
  users: "users",
};

function stripHtml(html) {
  if (!html) return "";
  return String(html)
    .replace(/<li[^>]*>/gi, "\n- ")
    .replace(/<\/(li|p|h[1-6]|div|tr)>|<br\s*\/?>/gi, "\n")
    .replace(/<[^>]+>/g, "")
    .replace(/&nbsp;/g, " ")
    .replace(/&amp;/g, "&")
    .replace(/&lt;/g, "<")
    .replace(/&gt;/g, ">")
    .replace(/&quot;/g, '"')
    .replace(/&#39;/g, "'")
    .split("\n")
    .map((l) => l.trimEnd())
    .join("\n")
    .replace(/\n{3,}/g, "\n\n")
    .trim();
}

async function withCollection(name, fn) {
  const dir = COLLECTIONS[name] || name;
  const src = path.join(dataRoot, dir);
  if (!fs.existsSync(src)) throw new Error("no collection at " + src);
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "world-read-"));
  fs.cpSync(src, tmp, { recursive: true });
  const db = new ClassicLevel(tmp, { keyEncoding: "utf8", valueEncoding: "utf8" });
  try {
    return await fn(db);
  } finally {
    await db.close();
    fs.rmSync(tmp, { recursive: true, force: true });
  }
}

function topKeys(db, prefix) {
  const out = [];
  return (async () => {
    for await (const [k] of db.iterator()) {
      const key = String(k);
      if (key.startsWith("!" + prefix + "!")) out.push(key);
    }
    return out;
  })();
}

function embeddedKeys(db, prefix) {
  const out = [];
  return (async () => {
    for await (const [k] of db.iterator()) {
      const key = String(k);
      if (key.startsWith("!" + prefix + ".") && key.includes("!")) out.push(key);
    }
    return out;
  })();
}

async function loadAll(name) {
  return withCollection(name, async (db) => {
    const keys = await topKeys(db, COLLECTIONS[name]);
    const docs = [];
    for (const key of keys) {
      try {
        docs.push(JSON.parse(await db.get(key)));
      } catch (e) {
        /* skip */
      }
    }
    return docs;
  });
}

function findByName(docs, query) {
  const q = String(query || "").toLowerCase();
  return (
    docs.find((d) => d._id === query) ||
    docs.find((d) => String(d.name || d.title || "").toLowerCase() === q) ||
    docs.find((d) => String(d.name || d.title || "").toLowerCase().includes(q))
  );
}

async function readActor(id) {
  return withCollection("actors", async (db) => {
    let raw;
    try {
      raw = await db.get("!actors!" + id);
    } catch (e) {
      return null;
    }
    const a = JSON.parse(raw);
    const embedded = [];
    const prefix = "!actors.items!" + id + ".";
    for await (const [key] of db.iterator()) {
      if (!String(key).startsWith(prefix)) continue;
      try {
        const it = JSON.parse(await db.get(key));
        embedded.push({ id: it._id, name: it.name, type: it.type });
      } catch (e) {}
    }
    return { doc: a, items: embedded };
  });
}

function actorSummary(a, embedded, system, samples) {
  const sys = a.system || {};
  const v = resolveActorVitals(sys, { systemId: system.id, sampleActors: samples });
  return {
    id: a._id,
    name: a.name,
    type: a.type,
    system: system.id,
    profile: v.method,
    vitals: v.roles,
    unresolved: v.unresolved,
    available: v.available,
    skills: Object.fromEntries(
      Object.entries(sys.skills || {}).map(([k, v2]) => [
        k,
        v2 && typeof v2 === "object" ? v2.proficiency ?? v2.value ?? null : v2,
      ])
    ),
    items: embedded,
  };
}

function printActor(s) {
  console.log(`${s.name} (${s.type}) [system: ${s.system}, profile: ${s.profile}]`);
  console.log(formatVitals({ roles: s.vitals, unresolved: s.unresolved }) || "(no vitals resolved)");
  if (s.unresolved.length) {
    const avail = s.available.slice(0, 8).map((f) => `${f.path} ${f.shape}`).join(", ");
    if (avail) console.log(`unresolved ${s.unresolved.join(", ")} — fields present: ${avail}`);
  }
  const skills = Object.entries(s.skills || {})
    .sort((x, y) => String(x[0]).localeCompare(String(y[0])))
    .map(([k, v]) => `${k} ${v}`)
    .join(", ");
  if (skills) console.log("skills: " + skills);
  if (s.items.length) console.log("items: " + s.items.map((i) => i.name).join(", "));
}

async function main() {
  ({ resolveActorVitals, formatVitals } = await import(path.join(__dirname, "..", "systems", "resolver.mjs")));
  const cmd = argv[0];
  if (!cmd) {
    console.error("usage: read-world.cjs <list|actor|item|journal|scene|messages|combat|dump> ...");
    process.exit(2);
  }
  // One actor set for the whole run: the heuristic profile is built from all of
  // them, so a blank field on one sheet does not look like a missing stat.
  let allActors = null;
  const actorSamples = async () => (allActors ??= await loadAll("actors"));

  if (cmd === "list") {
    const name = argv[1];
    if (!COLLECTIONS[name]) {
      console.error("unknown collection: " + name);
      process.exit(2);
    }
    const docs = await loadAll(name);
    const rows = docs.map((d) => ({
      id: d._id,
      name: d.name || d.title || d.label || "",
    }));
    if (asJson) return console.log(JSON.stringify(rows, null, 1));
    for (const r of rows) console.log(`${r.id}  ${r.name}`);
    console.log(`\n${rows.length} ${name}`);
    return;
  }

  if (cmd === "dump") {
    const name = argv[1];
    if (!COLLECTIONS[name]) {
      console.error("unknown collection: " + name);
      process.exit(2);
    }
    return console.log(JSON.stringify(await loadAll(name)));
  }

  if (cmd === "actor") {
    const docs = await loadAll("actors");
    const hit = findByName(docs, argv[1]);
    if (!hit) throw new Error("actor not found: " + argv[1]);
    const full = await readActor(hit._id);
    const s = actorSummary(full.doc, full.items, worldSystem(), await actorSamples());
    if (asJson) return console.log(JSON.stringify(s, null, 1));
    return printActor(s);
  }

  if (cmd === "item") {
    const docs = await loadAll("items");
    const hit = findByName(docs, argv[1]);
    if (!hit) throw new Error("item not found: " + argv[1]);
    const out = {
      id: hit._id,
      name: hit.name,
      type: hit.type,
      description: stripHtml(hit.system?.description?.value || hit.system?.description || ""),
    };
    if (asJson) return console.log(JSON.stringify(out, null, 1));
    console.log(`${out.name} (${out.type}) ${out.id}`);
    if (out.description) console.log(out.description);
    return;
  }

  if (cmd === "journal") {
    const docs = await loadAll("journals");
    const hit = findByName(docs, argv[1]);
    if (!hit) throw new Error("journal not found: " + argv[1]);
    const pages = await withCollection("journals", async (db) => {
      const out = [];
      const prefix = "!journal.pages!" + hit._id + ".";
      for await (const [key] of db.iterator()) {
        if (!String(key).startsWith(prefix)) continue;
        try {
          const p = JSON.parse(await db.get(key));
          out.push(p);
        } catch (e) {}
      }
      return out.sort((a, b) => (a.sort || 0) - (b.sort || 0));
    });
    const doc = {
      id: hit._id,
      name: hit.name,
      pages: pages.map((p) => ({
        id: p._id,
        name: p.name,
        sort: p.sort,
        text: stripHtml(p.text?.content || ""),
      })),
    };
    if (asJson) return console.log(JSON.stringify(doc, null, 1));
    console.log(`# ${doc.name} (${doc.id}) — ${doc.pages.length} pages`);
    for (const p of doc.pages) {
      console.log(`\n## ${p.name}`);
      console.log(p.text || "(empty)");
    }
    return;
  }

  if (cmd === "scene") {
    const docs = await loadAll("scenes");
    const hit = findByName(docs, argv[1]);
    if (!hit) throw new Error("scene not found: " + argv[1]);
    const tokens = await withCollection("scenes", async (db) => {
      const out = [];
      const prefix = "!scenes.tokens!" + hit._id + ".";
      for await (const [key] of db.iterator()) {
        if (!String(key).startsWith(prefix)) continue;
        try {
          out.push(JSON.parse(await db.get(key)));
        } catch (e) {}
      }
      return out;
    });
    const doc = {
      id: hit._id,
      name: hit.name,
      active: !!hit.active,
      width: hit.width,
      height: hit.height,
      tokens: tokens.map((t) => ({
        id: t._id,
        name: t.name,
        x: t.x,
        y: t.y,
        hidden: !!t.hidden,
        actorId: t.actorId || null,
      })),
    };
    if (asJson) return console.log(JSON.stringify(doc, null, 1));
    console.log(`# ${doc.name} (${doc.id}) ${doc.width}x${doc.height}${doc.active ? " ACTIVE" : ""}`);
    for (const t of doc.tokens) {
      console.log(
        `${t.hidden ? "[hidden] " : ""}${t.name} @ ${Math.round(t.x)},${Math.round(t.y)}` +
          (t.actorId ? ` actor ${t.actorId}` : "")
      );
    }
    if (!doc.tokens.length) console.log("(no tokens)");
    return;
  }

  if (cmd === "messages") {
    const docs = await loadAll("messages");
    const sorted = docs.sort((a, b) => (a.timestamp || 0) - (b.timestamp || 0)).slice(-limit);
    const out = sorted.map((m) => ({
      id: m._id,
      at: m.timestamp ? new Date(m.timestamp).toISOString() : null,
      speaker: m.speaker?.alias || m.author || "",
      whisper: Array.isArray(m.whisper) ? m.whisper : [],
      text: stripHtml(m.content || ""),
    }));
    if (asJson) return console.log(JSON.stringify(out, null, 1));
    for (const m of out) console.log(`${m.at} ${m.speaker}: ${m.text.replace(/\n/g, " ")}`);
    if (!out.length) console.log("(no messages)");
    return;
  }

  if (cmd === "combat") {
    const docs = await loadAll("combats");
    if (!docs.length) return console.log("(no combat)");
    const out = [];
    for (const c of docs) {
      const combatants = await withCollection("combats", async (db) => {
        const rows = [];
        for await (const [key] of db.iterator()) {
          const k = String(key);
          if (!k.startsWith("!combats.combatants!" + c._id + ".")) continue;
          try {
            rows.push(JSON.parse(await db.get(key)));
          } catch (e) {}
        }
        return rows.sort((a, b) => (a.initiative ?? 0) - (b.initiative ?? 0)).reverse();
      });
      out.push({
        id: c._id,
        round: c.round,
        turn: c.turn,
        active: c.active,
        combatants: combatants.map((x) => ({
          name: x.name,
          initiative: x.initiative,
          defeated: !!x.defeated,
          hidden: !!x.hidden,
          actorId: x.actorId || null,
        })),
      });
    }
    if (asJson) return console.log(JSON.stringify(out, null, 1));
    for (const c of out) {
      console.log(`combat ${c.id} round ${c.round} turn ${c.turn}${c.active ? " ACTIVE" : ""}`);
      for (const x of c.combatants) {
        console.log(`  ${x.initiative ?? "-"} ${x.name}${x.defeated ? " [defeated]" : ""}${x.hidden ? " [hidden]" : ""}`);
      }
    }
    return;
  }

  console.error("unknown command: " + cmd);
  process.exit(2);
}

main().catch((e) => {
  console.error(String(e && e.message ? e.message : e));
  process.exit(1);
});
