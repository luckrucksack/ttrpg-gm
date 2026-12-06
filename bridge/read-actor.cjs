#!/usr/bin/env node
/*
 * read-actor.cjs — read a real actor sheet from the Foundry world data.
 *
 * The MCP get_actor_details tool is generic and reports Unknown for Delta Green
 * (health lives at system.health, not system.attributes.hp). This reads the
 * world's own LevelDB, which is authoritative, and prints the fields the table
 * actually needs. Safe while Foundry runs: it copies the actors database to a
 * temp dir first.
 *
 * Usage: node bridge/read-actor.cjs <actorId> [--json]
 * Env:   FOUNDRY_WORLD (default deltagreen)
 *        CLASSIC_LEVEL (default Foundry's bundled module)
 */
const fs = require("fs");
const os = require("os");
const path = require("path");

const id = process.argv[2];
const asJson = process.argv.includes("--json");
if (!id) {
  console.error("usage: read-actor.cjs <actorId> [--json]");
  process.exit(2);
}

const classicPath =
  process.env.CLASSIC_LEVEL ||
  "/Applications/FoundryVTT.app/Contents/Resources/app/node_modules/classic-level";
const world = process.env.FOUNDRY_WORLD || "deltagreen";
const src = path.join(
  os.homedir(),
  "Library/Application Support/FoundryVTT/Data/worlds",
  world,
  "data",
  "actors"
);

if (!fs.existsSync(src)) {
  console.error("no actors database at " + src);
  process.exit(1);
}

let ClassicLevel;
try {
  ({ ClassicLevel } = require(classicPath));
} catch (e) {
  console.error("cannot load classic-level at " + classicPath);
  console.error(String(e.message || e));
  process.exit(1);
}

const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "actor-read-"));
fs.cpSync(src, tmp, { recursive: true });

(async () => {
  const db = new ClassicLevel(tmp, {
    keyEncoding: "utf8",
    valueEncoding: "utf8",
  });
  let raw;
  try {
    raw = await db.get("!actors!" + id);
  } catch (e) {
    await db.close();
    fs.rmSync(tmp, { recursive: true, force: true });
    console.error("actor not found: " + id);
    process.exit(1);
  }
  const embedded = [];
  const prefix = "!actors.items!" + id + ".";
  for await (const [key] of db.iterator()) {
    if (!String(key).startsWith(prefix)) continue;
    try {
      const it = JSON.parse(await db.get(key));
      embedded.push({ id: it._id, name: it.name, type: it.type });
    } catch (e) {
      /* skip unreadable item */
    }
  }
  await db.close();
  fs.rmSync(tmp, { recursive: true, force: true });

  const a = JSON.parse(raw);
  const sys = a.system || {};
  const num = (v) => (v && typeof v === "object" ? v.value : v);
  const max = (v) => (v && typeof v === "object" ? v.max : undefined);
  const out = {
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
        v && typeof v === "object"
          ? v.proficiency ?? v.value ?? null
          : v,
      ])
    ),
    items: embedded,
  };

  if (asJson) {
    console.log(JSON.stringify(out, null, 1));
    return;
  }
  console.log(`${out.name} (${out.type})`);
  console.log(
    `HP ${out.health.value}/${out.health.max}  WP ${out.wp.value}/${out.wp.max}` +
      (out.sanity != null ? `  SAN ${out.sanity}` : "") +
      (out.breaking_point != null ? `  BP ${out.breaking_point}` : "")
  );
  const skills = Object.entries(out.skills)
    .sort((x, y) => String(x[0]).localeCompare(String(y[0])))
    .map(([k, v]) => `${k} ${v}`)
    .join(", ");
  if (skills) console.log("skills: " + skills);
  if (out.items.length) console.log("items: " + out.items.map((i) => i.name).join(", "));
})().catch((e) => {
  console.error(String(e && e.message ? e.message : e));
  process.exit(1);
});
