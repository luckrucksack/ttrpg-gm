#!/usr/bin/env node
/**
 * Proof that the dice the GM rolls are dice, not narration.
 *
 * Spawns the real MCP server the GM uses, calls `roll_dice` thousands of times
 * through it with posting off, and reports what the numbers look like:
 *
 *   - uniformity: chi-square over 100 bins for d100, plus the largest deviation
 *   - cycle: the longest repeated run of consecutive results (a simulated or
 *     seeded sequence shows a short period; a real PRNG does not)
 *   - fresh connection: two separate server processes must not replay the same
 *     opening numbers
 *   - serial correlation: adjacent results must not predict each other
 *
 * It prints the numbers it measured. It does not assert a conclusion the data
 * does not support.
 *
 * Usage: node tests/rng_proof.mjs [rolls] [--engine=local|foundry]
 */
import { spawn } from "node:child_process";
import { readFileSync } from "node:fs";
import { homedir } from "node:os";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
const SERVER = join(HERE, "..", "bridge", "vendor", "foundryvtt-mcp", "dist", "index.js");
const ROLLS = Number(process.argv[2] || 3000);
const ENV_FILE = join(homedir(), ".hermes", "profiles", "ttrpg", ".env");

/** Read one key from the profile env file. Never printed. */
function envValue(key) {
  const text = readFileSync(ENV_FILE, "utf8");
  for (const line of text.split("\n")) {
    const m = line.match(/^\s*([A-Z0-9_]+)\s*=\s*(.*)\s*$/);
    if (m && m[1] === key) return m[2].replace(/^["']|["']$/g, "");
  }
  return undefined;
}

/** A live MCP server over stdio, with just enough JSON-RPC to call a tool. */
class Bridge {
  constructor() {
    this.nextId = 1;
    this.pending = new Map();
    this.proc = spawn(process.execPath, [SERVER], {
      cwd: join(HERE, "..", "bridge"),
      env: {
        ...process.env,
        FOUNDRY_URL: "http://localhost:30000",
        FOUNDRY_USERNAME: "mcp-api",
        FOUNDRY_PASSWORD: envValue("MCP_FOUNDRY_PASSWORD"),
        FOUNDRY_WRITE_ENABLED: "true",
      },
      stdio: ["pipe", "pipe", "pipe"],
    });
    let buffer = "";
    this.proc.stdout.on("data", (chunk) => {
      buffer += chunk.toString();
      let nl;
      while ((nl = buffer.indexOf("\n")) !== -1) {
        const line = buffer.slice(0, nl).trim();
        buffer = buffer.slice(nl + 1);
        if (!line) continue;
        let msg;
        try { msg = JSON.parse(line); } catch { continue; }
        const waiter = this.pending.get(msg.id);
        if (waiter) {
          this.pending.delete(msg.id);
          waiter(msg);
        }
      }
    });
    this.proc.stderr.on("data", () => {});
  }

  request(method, params) {
    const id = this.nextId++;
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => {
        this.pending.delete(id);
        reject(new Error(`timeout on ${method}`));
      }, 120000);
      this.pending.set(id, (msg) => {
        clearTimeout(timer);
        if (msg.error) reject(new Error(msg.error.message || JSON.stringify(msg.error)));
        else resolve(msg.result);
      });
      this.proc.stdin.write(`${JSON.stringify({ jsonrpc: "2.0", id, method, params })}\n`);
    });
  }

  async start() {
    await this.request("initialize", {
      protocolVersion: "2024-11-05",
      capabilities: {},
      clientInfo: { name: "rng-proof", version: "1" },
    });
    this.proc.stdin.write(`${JSON.stringify({ jsonrpc: "2.0", method: "notifications/initialized" })}\n`);
  }

  async roll() {
    const result = await this.request("tools/call", {
      name: "roll_dice",
      arguments: { formula: "1d100", post: false },
    });
    const text = result?.content?.[0]?.text ?? "";
    const m = text.match(/\*\*Total:\*\*\s*(-?\d+)/);
    if (!m) throw new Error(`no total in tool response: ${text.slice(0, 300)}`);
    return Number(m[1]);
  }

  close() {
    this.proc.stdin.end();
    this.proc.kill();
  }
}

function chiSquare(values, sides) {
  const counts = new Array(sides + 1).fill(0);
  for (const v of values) counts[v] += 1;
  const expected = values.length / sides;
  let x2 = 0;
  let worst = { face: 0, deviation: 0 };
  for (let face = 1; face <= sides; face += 1) {
    const observed = counts[face];
    x2 += ((observed - expected) ** 2) / expected;
    const deviation = Math.abs(observed - expected) / expected;
    if (deviation > worst.deviation) worst = { face, deviation, observed, expected };
  }
  return { x2: Math.round(x2 * 100) / 100, worst };
}

/** Longest run of consecutive values that repeats an earlier run of the same length. */
function longestRepeat(values) {
  let best = 0;
  let where = -1;
  const seen = new Map();
  for (let i = 0; i < values.length; i += 1) {
    for (let len = 1; len <= 6 && i + len <= values.length; len += 1) {
      const key = values.slice(i, i + len).join(",");
      const first = seen.get(key);
      if (first !== undefined && first + len <= i) {
        if (len > best) { best = len; where = first; }
      }
      if (!seen.has(key)) seen.set(key, i);
    }
  }
  return { length: best, firstAt: where };
}

/** Pearson correlation between each value and the next. */
function lagOne(values) {
  const n = values.length - 1;
  const mean = values.reduce((a, b) => a + b, 0) / values.length;
  let num = 0;
  let den = 0;
  for (let i = 0; i < n; i += 1) {
    num += (values[i] - mean) * (values[i + 1] - mean);
  }
  for (let i = 0; i < values.length; i += 1) den += (values[i] - mean) ** 2;
  return Math.round((num / den) * 10000) / 10000;
}

const t0 = Date.now();
const bridge = new Bridge();
await bridge.start();
const values = [];
for (let i = 0; i < ROLLS; i += 1) {
  values.push(await bridge.roll());
  if ((i + 1) % 500 === 0) process.stderr.write(`  ${i + 1}/${ROLLS}\n`);
}
bridge.close();

const second = new Bridge();
await second.start();
const opening = [];
for (let i = 0; i < 20; i += 1) opening.push(await second.roll());
second.close();

const firstOpening = values.slice(0, 20);
const dist = chiSquare(values, 100);
const report = {
  rolls: values.length,
  seconds: Math.round((Date.now() - t0) / 100) / 10,
  min: Math.min(...values),
  max: Math.max(...values),
  mean: Math.round((values.reduce((a, b) => a + b, 0) / values.length) * 100) / 100,
  distinct: new Set(values).size,
  chi_square: dist.x2,
  chi_square_df: 99,
  chi_square_critical_0_001: 148.23,
  worst_face: dist.worst,
  longest_repeat: longestRepeat(values),
  lag1_correlation: lagOne(values),
  fresh_connection: {
    first_20_a: firstOpening,
    first_20_b: opening,
    identical: firstOpening.join(",") === opening.join(","),
    overlap: firstOpening.filter((v, i) => v === opening[i]).length,
  },
};
console.log(JSON.stringify(report, null, 2));
