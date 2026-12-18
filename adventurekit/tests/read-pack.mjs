// read-pack.mjs — read a rendered pack back out of LevelDB and report what is
// in it. The test calls this because a pack that was written is not a pack that
// can be read, and only the second one matters.
import { pathToFileURL } from 'node:url';

const FOUNDRY_CLASSIC_LEVEL = process.env.FOUNDRY_CLASSIC_LEVEL
  || '/Applications/FoundryVTT.app/Contents/Resources/app/node_modules/classic-level/index.js';

const dir = process.argv[2];
if (!dir) {
  console.error('usage: read-pack.mjs <pack-dir>');
  process.exit(2);
}

const { ClassicLevel } = await import(pathToFileURL(FOUNDRY_CLASSIC_LEVEL).href);
const db = new ClassicLevel(dir, { keyEncoding: 'utf8', valueEncoding: 'json' });
await db.open();

let keys = 0;
let report = { keys: 0, key: null, actors: 0, scenes: 0, journal: 0, tables: 0, items: 0, folders: 0 };
for await (const [key, value] of db.iterator()) {
  keys += 1;
  report = {
    keys,
    key,
    name: value.name || null,
    actors: (value.actors || []).length,
    scenes: (value.scenes || []).length,
    journal: (value.journal || []).length,
    tables: (value.tables || []).length,
    items: (value.items || []).length,
    folders: (value.folders || []).length,
  };
}
await db.close();
console.log(JSON.stringify(report));
