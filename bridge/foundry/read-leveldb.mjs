#!/usr/bin/env node
// Read a Foundry LevelDB directory AFTER COPYING IT. Never open the live DB.
//
//   cp -R "<Data>/worlds/<world>/data/journal" /tmp/jdb
//   node read-leveldb.mjs /tmp/jdb --journal-names
//
//   cp -R "<Data>/modules/<module>/packs/<pack>" /tmp/pack
//   node read-leveldb.mjs /tmp/pack --adventure-text > module.txt
//
// Why this exists: an adventure pack is NOT many keys. It holds ONE document,
// !adventures!<id>, with everything embedded in it (journal, actors, scenes,
// items, tables, macros). Grepping the .ldb files for prose finds fragments and
// misses structure; enumerating the DB and walking value.journal[].pages[]
// recovers the whole printed module in one pass.
//
// Modes:
//   --list            every key and its document name (default)
//   --journal-names   only !journal! keys. Use this to settle what journals
//                     actually exist, since the bridge's cached snapshot
//                     keeps reporting deleted entries.
//   --adventure-text  strip every embedded journal page of every adventure to
//                     plain text, then list actors and scenes.

import { pathToFileURL } from 'node:url';
import fs from 'node:fs';

const [dir, modeArg] = process.argv.slice(2);
const mode = modeArg || '--list';

if (!dir) {
  console.error('usage: read-leveldb.mjs <dbDir> [--list|--journal-names|--adventure-text]');
  process.exit(1);
}
if (!fs.existsSync(dir)) {
  console.error(`no such directory: ${dir}`);
  process.exit(1);
}

const classicPath =
  process.env.FOUNDRY_CLASSIC_LEVEL ||
  '/Applications/FoundryVTT.app/Contents/Resources/app/node_modules/classic-level/index.js';

let ClassicLevel;
try {
  ({ ClassicLevel } = await import(pathToFileURL(classicPath).href));
} catch (err) {
  console.error(`could not load classic-level from ${classicPath}`);
  console.error('set FOUNDRY_CLASSIC_LEVEL to that path on this machine');
  process.exit(1);
}

const db = new ClassicLevel(dir, { keyEncoding: 'utf8', valueEncoding: 'json' });
await db.open();
const rows = [];
for await (const [key, value] of db.iterator()) rows.push([key, value]);
await db.close();

const strip = (s) =>
  String(s || '')
    .replace(/<script[\s\S]*?<\/script>/gi, ' ')
    .replace(/<style[\s\S]*?<\/style>/gi, ' ')
    .replace(/<\/?p[^>]*>/gi, '\n')
    .replace(/<[^>]+>/g, ' ')
    .replace(/&nbsp;/g, ' ')
    .replace(/&amp;/g, '&')
    .replace(/&lt;/g, '<')
    .replace(/&gt;/g, '>')
    .replace(/&quot;/g, '"')
    .replace(/&#39;/g, "'")
    .replace(/[ \t]+/g, ' ')
    .replace(/\n{3,}/g, '\n\n')
    .trim();

if (mode === '--journal-names') {
  for (const [key, value] of rows) {
    if (key.startsWith('!journal!')) console.log(key, '|', value?.name ?? '');
  }
} else if (mode === '--adventure-text') {
  let found = 0;
  for (const [key, value] of rows) {
    if (!key.startsWith('!adventures!')) continue;
    found++;
    console.log(`##### ADVENTURE: ${value?.name ?? key}`);
    if (value?.description) console.log(strip(value.description));
    for (const journal of value.journal || []) {
      console.log(`\n===== JOURNAL: ${journal?.name ?? '(unnamed)'} =====`);
      for (const page of journal.pages || []) {
        const body = (page?.text && page.text.content) || page?.content || '';
        console.log(`\n--- PAGE: ${page?.name ?? '(unnamed)'} ---`);
        console.log(strip(body));
      }
    }
    const names = (list) => (list || []).map((d) => d?.name).filter(Boolean).join('; ');
    for (const field of ['actors', 'scenes', 'items', 'tables', 'macros', 'folders']) {
      const list = names(value[field]);
      if (list) console.log(`\n##### ${field.toUpperCase()}: ${list}`);
    }
  }
  if (!found) console.log('no !adventures! document in this DB');
} else {
  for (const [key, value] of rows) console.log(key, '|', value?.name ?? '');
}
