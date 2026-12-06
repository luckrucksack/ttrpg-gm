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
 *   node bridge/read-world.cjs list actors|items|journals|scenes|messages|combats
 *   node bridge/read-world.cjs actor <id|name>
 *   node bridge/read-world.cjs item <id|name>
 *   node bridge/read-world.cjs journal <id|name>
 *   node bridge/read-world.cjs scene <id|name>
 *   node bridge/read-world.cjs messages [--limit N]
 *   node bridge/read-world.cjs combat
 * Add --json for machine output.
 *
 * Env: FOUNDRY_WORLD (default deltagreen)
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

const world = process.env.FOUNDRY_WORLD || "deltagreen";
const dataRoot = path.join(
  os.homedir(),
  "Library/Application Support/FoundryVTT/Data/worlds",
  world,
  "data"
);
const classicPath =
  process.env.CLASSIC_LEVEL ||
  "/Applications/FoundryVTT.app/Contents/Resources/app/node_modules/classic-level";

let ClassicLevel;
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

function actorSummary(a, embedded) {
  const sys = a.system || {};
  const num = (v) => (v && typeof v === "object" ? v.value : v);
  const max = (v) => (v && typeof v === "object" ? v.max : undefined);
  return {
    id: a._id,
    name: a.name,
    type: a.type,
    health: { value: num(sys.health), max: max(sys.health) },
    wp: { value: num(sys.wp), max: max(sys.wp) },
    sanity: num(sys.sanity),
    breaking_point: num(sys.breaking_point),
    skills: Object.fromEntries(
      Object.entries(sys.skills || {}).map(([k, v]) => [
        k,
        v && typeof v === "object" ? v.proficiency ?? v.value ?? null : v,
      ])
    ),
    items: embedded,
  };
}

function printActor(s) {
  console.log(`${s.name} (${s.type})`);
  console.log(
    `HP ${s.health.value}/${s.health.max}  WP ${s.wp.value}/${s.wp.max}` +
      (s.sanity != null ? `  SAN ${s.sanity}` : "") +
      (s.breaking_point != null ? `  BP ${s.breaking_point}` : "")
  );
  const skills = Object.entries(s.skills || {})
    .sort((x, y) => String(x[0]).localeCompare(String(y[0])))
    .map(([k, v]) => `${k} ${v}`)
    .join(", ");
  if (skills) console.log("skills: " + skills);
  if (s.items.length) console.log("items: " + s.items.map((i) => i.name).join(", "));
}

async function main() {
  const cmd = argv[0];
  if (!cmd) {
    console.error("usage: read-world.cjs <list|actor|item|journal|scene|messages|combat> ...");
    process.exit(2);
  }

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

  if (cmd === "actor") {
    const docs = await loadAll("actors");
    const hit = findByName(docs, argv[1]);
    if (!hit) throw new Error("actor not found: " + argv[1]);
    const full = await readActor(hit._id);
    const s = actorSummary(full.doc, full.items);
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
