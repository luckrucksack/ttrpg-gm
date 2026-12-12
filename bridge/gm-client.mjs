#!/usr/bin/env node
/**
 * gm-client.mjs — keep an invisible GM client in the world so `bridge/vtt.py`
 * always has somebody to hand a canvas command to.
 *
 * The bridge is a queue, not a socket: `vtt.py` parks an operation and a client
 * in a GM seat collects it. With no such client every canvas command answers 503,
 * and the only road left is the visible UI, which is not ours to use.
 *
 * This starts a headless Chromium with its own profile and debugging port, joins
 * the world's GM seat through Foundry's own join form, and leaves it running.
 * Nothing appears on the desktop. Nothing takes focus.
 *
 *   node bridge/gm-client.mjs            # ensure a client is up (idempotent)
 *   node bridge/gm-client.mjs status     # what is up, what world, who am I
 *   node bridge/gm-client.mjs stop       # close the client
 *
 * Exit codes: 0 up, 1 could not get it up, 2 usage/bad state.
 */
import { spawn } from 'node:child_process';
import { existsSync, readFileSync, writeFileSync, mkdirSync } from 'node:fs';
import { homedir } from 'node:os';
import path from 'node:path';
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
let WebSocket;
try {
  WebSocket = require('./vendor/foundryvtt-mcp/node_modules/ws');
} catch {
  WebSocket = require('ws');
}

const STATE = path.join(homedir(), '.ttrpg_gm', 'gm-client.json');
const PROFILE = path.join(homedir(), '.ttrpg_gm', 'gm-client-profile');
const PORT = Number(process.env.GM_CLIENT_PORT || 9222);
const BASE = `http://127.0.0.1:${PORT}`;
const WORLD = process.env.FOUNDRY_URL || 'http://localhost:30000';
const CHROME = process.env.CHROME_PATH ||
  '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function getJson(url, opts = {}) {
  const res = await fetch(url, opts);
  if (!res.ok) throw new Error(`${url} -> ${res.status}`);
  return res.json();
}

async function debuggerUp() {
  try {
    const v = await getJson(`${BASE}/json/version`);
    return v && v.webSocketDebuggerUrl ? v : null;
  } catch {
    return null;
  }
}

function readState() {
  try {
    return JSON.parse(readFileSync(STATE, 'utf8'));
  } catch {
    return null;
  }
}

function writeState(s) {
  mkdirSync(path.dirname(STATE), { recursive: true });
  writeFileSync(STATE, JSON.stringify(s, null, 2) + '\n');
}

async function launch() {
  if (!existsSync(CHROME)) throw new Error(`no Chrome at ${CHROME}`);
  mkdirSync(PROFILE, { recursive: true });
  const args = [
    '--headless=new',
    `--remote-debugging-port=${PORT}`,
    `--user-data-dir=${PROFILE}`,
    '--no-first-run',
    '--no-default-browser-check',
    // Foundry boots a WebGL canvas. Headless needs software GL for that, and
    // --disable-gpu turns WebGL off entirely, which leaves the app stuck on its
    // splash screen with no join form.
    '--use-gl=angle',
    '--use-angle=swiftshader',
    '--enable-unsafe-swiftshader',
    '--window-size=1400,900',
    'about:blank',
  ];
  const child = spawn(CHROME, args, { detached: true, stdio: 'ignore' });
  child.unref();
  for (let i = 0; i < 100; i += 1) {
    const v = await debuggerUp();
    if (v) return { pid: child.pid, version: v.Browser };
    await sleep(100);
  }
  throw new Error('headless Chromium did not open its debugging port');
}

class Cdp {
  constructor(wsUrl) {
    this.wsUrl = wsUrl;
    this.id = 0;
    this.pending = new Map();
  }
  async connect() {
    this.ws = new WebSocket(this.wsUrl, { maxPayload: 64 * 1024 * 1024 });
    await new Promise((res, rej) => {
      this.ws.once('open', res);
      this.ws.once('error', rej);
    });
    this.ws.on('message', (raw) => {
      const msg = JSON.parse(raw.toString());
      const p = this.pending.get(msg.id);
      if (p) {
        this.pending.delete(msg.id);
        msg.error ? p.rej(new Error(JSON.stringify(msg.error))) : p.res(msg.result);
      }
    });
  }
  send(method, params = {}) {
    const id = ++this.id;
    return new Promise((res, rej) => {
      this.pending.set(id, { res, rej });
      this.ws.send(JSON.stringify({ id, method, params }));
    });
  }
  async eval(expression, awaitPromise = true) {
    const r = await this.send('Runtime.evaluate', {
      expression,
      returnByValue: true,
      awaitPromise,
    });
    if (r.exceptionDetails) throw new Error(r.exceptionDetails.text || 'eval threw');
    return r.result.value;
  }
  close() {
    try { this.ws.close(); } catch { /* already gone */ }
  }
}

async function openTab(url) {
  const target = await getJson(`${BASE}/json/new?${encodeURIComponent(url)}`, { method: 'PUT' })
    .catch(async () => getJson(`${BASE}/json/new?${encodeURIComponent(url)}`));
  const cdp = new Cdp(target.webSocketDebuggerUrl);
  await cdp.connect();
  return { target, cdp };
}

// The join page is a form with a user <select>. Pick the GM seat by its label,
// never by id: ids change when a world is rebuilt, and `mcp-api` sits in the
// same list, disabled, because the MCP server already holds that connection.
const JOIN = `(() => {
  if (typeof game !== 'undefined' && game && game.user) return 'already:' + game.user.name;
  const f = document.querySelector('#join-game-form');
  if (!f) return 'no-form:' + (document.body ? document.body.innerText.slice(0, 120) : '');
  const s = f.querySelector('select[name=userid]');
  const options = [...s.options].filter(o => o.value);
  const gm = options.find(o => /gamemaster|game master/i.test(o.text))
    || options.find(o => !o.disabled && !/chris/i.test(o.text));
  if (!gm) return 'no-gm:' + options.map(o => o.text + (o.disabled ? '(x)' : '')).join('|');
  if (gm.disabled) return 'gm-disabled:' + gm.text;
  s.value = gm.value;
  s.dispatchEvent(new Event('change', { bubbles: true }));
  const btn = f.querySelector('button[name=join]');
  f.requestSubmit ? f.requestSubmit(btn) : f.submit();
  return 'submitted:' + gm.text;
})()`;

const STATE_PROBE = `(() => {
  if (typeof game === 'undefined' || !game || !game.user) return { ready: false };
  return {
    ready: !!game.ready,
    user: game.user.name,
    isGM: !!game.user.isGM,
    scene: game.scenes && game.scenes.active ? game.scenes.active.name : null,
    sceneId: game.scenes && game.scenes.active ? game.scenes.active.id : null,
    world: game.world ? game.world.title : null,
  };
})()`;

async function waitForGame(cdp, timeoutMs = 45000) {
  const started = Date.now();
  let last = {};
  while (Date.now() - started < timeoutMs) {
    last = await cdp.eval(STATE_PROBE).catch(() => ({ ready: false }));
    if (last.ready && last.isGM) return last;
    await sleep(500);
  }
  return last;
}

// The join app renders after its scripts boot, so the form is not there on the
// first tick. Ask again until it answers, rather than submitting into an empty
// document and then waiting for a page that was never clicked.
async function joinWithRetries(cdp, timeoutMs = 30000) {
  const started = Date.now();
  let last = '';
  while (Date.now() - started < timeoutMs) {
    last = await cdp.eval(JOIN, false).catch((e) => 'eval:' + e.message);
    if (typeof last === 'string' &&
        (last.startsWith('already:') || last.startsWith('submitted:') || last.startsWith('gm-disabled'))) {
      return last;
    }
    await sleep(1000);
  }
  return last;
}

async function ensure() {
  const world = await fetch(`${WORLD}/join`).then((r) => r.ok).catch(() => false);
  if (!world) throw new Error(`Foundry is not answering at ${WORLD}`);

  let state = readState();
  let ws = state && state.wsUrl;
  if (!ws || !(await debuggerUp())) {
    const launched = await launch();
    state = { launchedAt: new Date().toISOString(), pid: launched.pid, browser: launched.version };
    writeState(state);
  }

  // One tab, reused. /json/list tells us whether the page is already open.
  let targets = await getJson(`${BASE}/json/list`);
  let page = targets.find((t) => t.type === 'page' && t.url.startsWith(WORLD));
  let cdp;
  if (page) {
    cdp = new Cdp(page.webSocketDebuggerUrl);
    await cdp.connect();
  } else {
    const opened = await openTab(`${WORLD}/join`);
    page = opened.target;
    cdp = opened.cdp;
    await sleep(1500);
  }

  await cdp.send('Emulation.setDeviceMetricsOverride', {
    width: 1400, height: 900, deviceScaleFactor: 1, mobile: false,
  });

  let probe = await cdp.eval(STATE_PROBE);
  if (!probe.ready || !probe.isGM) {
    const joined = await joinWithRetries(cdp);
    if (typeof joined === 'string' && joined.startsWith('gm-disabled')) {
      throw new Error('GM seat is occupied by another connection: ' + joined);
    }
    if (typeof joined === 'string' && joined.startsWith('eval:')) {
      throw new Error('could not read the join page: ' + joined);
    }
    probe = await waitForGame(cdp);
  }
  cdp.close();

  // Record where the page actually ended up, not where it started: the join
  // submit navigates to /game, so the URL captured before the join is stale.
  const after = await getJson(`${BASE}/json/list`).catch(() => []);
  const live = after.find((t) => t.type === 'page' && t.url.startsWith(WORLD)) || page;
  writeState({
    ...readState(),
    wsUrl: live.webSocketDebuggerUrl,
    url: live.url,
    checkedAt: new Date().toISOString(),
    probe,
  });

  if (!probe.ready || !probe.isGM) {
    throw new Error(`client did not reach a GM seat: ${JSON.stringify(probe)}`);
  }
  return probe;
}

async function stop() {
  const state = readState();
  const v = await debuggerUp();
  if (!v) return { stopped: false, reason: 'no debugging port answering' };
  const cdp = new Cdp(v.webSocketDebuggerUrl);
  await cdp.connect();
  await cdp.send('Browser.close').catch(() => {});
  cdp.close();
  if (state) writeState({ ...state, stoppedAt: new Date().toISOString() });
  return { stopped: true };
}

async function main() {
  const cmd = process.argv[2] || 'ensure';
  try {
    if (cmd === 'stop') {
      console.log(JSON.stringify(await stop(), null, 2));
      return 0;
    }
    if (cmd === 'eval') {
      const v = await debuggerUp();
      if (!v) throw new Error('no debugging port answering');
      const targets = await getJson(`${BASE}/json/list`);
      const page = targets.find((t) => t.type === 'page' && t.url.startsWith(WORLD))
        || targets.find((t) => t.type === 'page');
      const cdp = new Cdp(page.webSocketDebuggerUrl);
      await cdp.connect();
      const value = await cdp.eval(process.argv[3] || '1');
      cdp.close();
      console.log(JSON.stringify({ url: page.url, value }, null, 2));
      return 0;
    }
    if (cmd === 'status') {
      const state = readState();
      const v = await debuggerUp();
      const probe = v ? await (async () => {
        const targets = await getJson(`${BASE}/json/list`);
        const page = targets.find((t) => t.type === 'page');
        if (!page) return { page: null };
        const cdp = new Cdp(page.webSocketDebuggerUrl);
        await cdp.connect();
        const p = await cdp.eval(STATE_PROBE);
        cdp.close();
        return p;
      })() : null;
      console.log(JSON.stringify({ debuggingPort: !!v, state, game: probe }, null, 2));
      return v && probe && probe.isGM ? 0 : 1;
    }
    const probe = await ensure();
    console.log(JSON.stringify({ ok: true, ...probe }, null, 2));
    return 0;
  } catch (err) {
    console.log(JSON.stringify({ ok: false, error: String(err && err.message || err) }, null, 2));
    return 1;
  }
}

process.exitCode = await main();
