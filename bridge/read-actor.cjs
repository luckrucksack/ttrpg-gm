#!/usr/bin/env node
/* read-actor.cjs — kept for old links; read-world.cjs does the work. */
const path = require("path");
const { spawnSync } = require("child_process");
const r = spawnSync(
  process.execPath,
  [path.join(__dirname, "read-world.cjs"), "actor", ...process.argv.slice(2)],
  { stdio: "inherit" }
);
process.exit(r.status || 0);
