// pack-leveldb.mjs — write a Foundry compendium pack.
//
// Foundry reads compendium packs from LevelDB directories, not JSON, so the
// renderer hands its documents to this script and this script writes the pack.
// It uses the copy of `classic-level` that ships inside the Foundry application,
// which is the same library the world itself uses to read the pack back, so the
// format cannot drift from what Foundry expects.
//
// Safety rules, because a pack is a database:
//   * it refuses to write into a directory that already holds a pack unless
//     --force is given, so a live pack is never clobbered by accident;
//   * it never writes anywhere under Foundry's own Data directory — the caller
//     builds in the repo and installs by copying;
//   * after writing it reopens the pack and reads every key back, printing what
//     it found, because a write that was not read back is not a verified write.
import { readFileSync } from 'node:fs';
import { existsSync, mkdirSync, readdirSync } from 'node:fs';
import { pathToFileURL } from 'node:url';
import { resolve } from 'node:path';

const FOUNDRY_CLASSIC_LEVEL = process.env.FOUNDRY_CLASSIC_LEVEL
  || '/Applications/FoundryVTT.app/Contents/Resources/app/node_modules/classic-level/index.js';

function usage() {
  console.error('usage: pack-leveldb.mjs <pack-dir> <documents.json> [--force] [--verify-only]');
  process.exit(2);
}

const [, , packDirArg, docsArg, ...flags] = process.argv;
if (!packDirArg || !docsArg) usage();
const force = flags.includes('--force');
const verifyOnly = flags.includes('--verify-only');

const packDir = resolve(packDirArg);
if (packDir.includes('/FoundryVTT/Data/')) {
  console.error(`refusing to write inside Foundry's own Data directory: ${packDir}`);
  process.exit(3);
}
if (existsSync(packDir) && !force && !verifyOnly) {
  const entries = readdirSync(packDir);
  if (entries.length) {
    console.error(`${packDir} already holds ${entries.length} entries; pass --force to replace it`);
    process.exit(4);
  }
}
if (!existsSync(FOUNDRY_CLASSIC_LEVEL)) {
  console.error(`classic-level not found at ${FOUNDRY_CLASSIC_LEVEL}; set FOUNDRY_CLASSIC_LEVEL`);
  process.exit(5);
}

const { ClassicLevel } = await import(pathToFileURL(FOUNDRY_CLASSIC_LEVEL).href);

if (!verifyOnly) {
  const documents = JSON.parse(readFileSync(resolve(docsArg), 'utf8'));
  mkdirSync(packDir, { recursive: true });
  const db = new ClassicLevel(packDir, { keyEncoding: 'utf8', valueEncoding: 'json' });
  await db.open();
  for (const [key, value] of Object.entries(documents)) await db.put(key, value);
  await db.close();
}

const check = new ClassicLevel(packDir, { keyEncoding: 'utf8', valueEncoding: 'json' });
await check.open();
let count = 0;
for await (const [key, value] of check.iterator()) {
  count += 1;
  const summary = ['actors', 'combats', 'items', 'journal', 'scenes', 'tables', 'macros', 'cards', 'playlists', 'folders']
    .map(collection => `${collection}=${(value[collection] || []).length}`)
    .join(' ');
  console.log(`key ${key} name=${JSON.stringify(value.name || '')} ${summary}`);
}
await check.close();
if (!count) {
  console.error('pack verified empty: nothing was written');
  process.exit(6);
}
console.log(`verified ${count} key(s) in ${packDir}`);
