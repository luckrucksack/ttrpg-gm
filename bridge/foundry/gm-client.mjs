#!/usr/bin/env node
/**
 * gm-client.mjs — keep an invisible GM client in the world so `bridge/foundry/vtt.py`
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
 *   node bridge/foundry/gm-client.mjs            # ensure a client is up (idempotent)
 *   node bridge/foundry/gm-client.mjs status     # what is up, what world, who am I
 *   node bridge/foundry/gm-client.mjs stop       # close the client
 *
 * Exit codes: 0 up, 1 could not get it up, 2 usage/bad state.
 *
 * Two hard-won rules live in here.
 *
 * 1. Talk to the page through the BROWSER endpoint, not the page's own
 *    websocket. Chrome 158 accepts a connection to `/devtools/page/<id>` and
 *    then answers nothing, so the page endpoint looks connected while every
 *    command times out. `Target.attachToTarget` + a `sessionId` on each message
 *    is the path that works.
 * 2. Every request has a deadline. A browser that is up with a dead renderer
 *    accepts connections forever, and a probe with no timeout turns that into a
 *    hang — which reads as "still working" to whoever called it. A wedged page
 *    is reported as wedged, and `ensure` restarts it.
 */
import { spawn } from 'node:child_process';
import { existsSync, readFileSync, writeFileSync, mkdirSync } from 'node:fs';
import { homedir } from 'node:os';
import path from 'node:path';
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
let WebSocket;
try {
  WebSocket = require('../vendor/foundryvtt-mcp/node_modules/ws');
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

// How long one CDP command may take. A live page answers Runtime.evaluate in
// milliseconds; five seconds is already generous.
const CMD_TIMEOUT = Number(process.env.GM_CLIENT_CMD_TIMEOUT || 5000);
const HTTP_TIMEOUT = Number(process.env.GM_CLIENT_HTTP_TIMEOUT || 4000);

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

/** A request that cannot hang. */
async function getJson(url, opts = {}) {
  const res = await fetch(url, { ...opts, signal: AbortSignal.timeout(HTTP_TIMEOUT) });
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
  // A cold Chrome takes a couple of seconds to bind the port. Poll with a
  // pause: a bare loop of failing fetches burns its whole budget in 300ms and
  // reports "did not open its debugging port" while Chrome is still starting.
  for (let i = 0; i < 100; i += 1) {
    const v = await debuggerUp();
    if (v) return { pid: child.pid, version: v.Browser };
    await sleep(200);
  }
  throw new Error('headless Chromium did not open its debugging port within 20s');
}

/**
 * One connection to the browser endpoint. Page commands carry a `sessionId`
 * obtained from `attach`, which is the only form Chrome answers reliably.
 */
class Cdp {
  constructor(wsUrl) {
    this.wsUrl = wsUrl;
    this.id = 0;
    this.pending = new Map();
    this.sessionId = null;
  }

  async connect() {
    this.ws = new WebSocket(this.wsUrl, { maxPayload: 64 * 1024 * 1024 });
    await new Promise((res, rej) => {
      const timer = setTimeout(() => rej(new Error('the browser endpoint did not accept the connection')), CMD_TIMEOUT);
      this.ws.once('open', () => { clearTimeout(timer); res(); });
      this.ws.once('error', (e) => { clearTimeout(timer); rej(e); });
    });
    this.ws.on('message', (raw) => {
      let msg;
      try { msg = JSON.parse(raw.toString()); } catch { return; }
      const p = msg.id && this.pending.get(msg.id);
      if (!p) return;
      this.pending.delete(msg.id);
      clearTimeout(p.timer);
      msg.error ? p.rej(new Error(JSON.stringify(msg.error))) : p.res(msg.result);
    });
    // After the handshake, a transport error means the browser is going away.
    // It must not surface as an unhandled 'error' event: closing the browser on
    // purpose is a normal call, and it hangs up mid-request by design.
    this.ws.on('error', () => {});
    this.ws.on('close', () => {
      for (const [, p] of this.pending) { clearTimeout(p.timer); p.rej(new Error('the browser closed the connection')); }
      this.pending.clear();
    });
  }

  send(method, params = {}, ms = CMD_TIMEOUT) {
    const id = ++this.id;
    return new Promise((res, rej) => {
      const timer = setTimeout(() => {
        this.pending.delete(id);
        rej(new Error(`${method} did not answer within ${ms}ms — the page is not responding`));
      }, ms);
      this.pending.set(id, { res, rej, timer });
      const msg = { id, method, params };
      if (this.sessionId) msg.sessionId = this.sessionId;
      this.ws.send(JSON.stringify(msg));
    });
  }

  /** Find the world's tab by URL. Never assumes which page is first. */
  async findPage() {
    const { targetInfos } = await this.send('Target.getTargets');
    const pages = targetInfos.filter((t) => t.type === 'page');
    return pages.find((t) => t.url.startsWith(WORLD)) || null;
  }

  async attach(targetId) {
    const { sessionId } = await this.send('Target.attachToTarget', { targetId, flatten: true });
    this.sessionId = sessionId;
    return sessionId;
  }

  async eval(expression, awaitPromise = true, ms = CMD_TIMEOUT) {
    const r = await this.send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise }, ms);
    if (r.exceptionDetails) throw new Error(r.exceptionDetails.text || 'eval threw');
    return r.result.value;
  }

  close() {
    try { this.ws.close(); } catch { /* already gone */ }
  }
}

async function openCdp() {
  const v = await debuggerUp();
  if (!v) return null;
  const cdp = new Cdp(v.webSocketDebuggerUrl);
  await cdp.connect();
  return cdp;
}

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

/**
 * What the world says right now, or a plain reason it could not be asked.
 * `answering: false` means the tab exists but its renderer is dead — the
 * condition that used to hang here for as long as the caller waited.
 */
async function probeWorld() {
  const cdp = await openCdp();
  if (!cdp) return { browser: false, answering: false, reason: 'no debugging port answering' };
  try {
    const page = await cdp.findPage();
    if (!page) return { browser: true, answering: false, reason: `no tab open on ${WORLD}` };
    await cdp.attach(page.targetId);
    const game = await cdp.eval(STATE_PROBE);
    return { browser: true, answering: true, page: { id: page.targetId, url: page.url }, game };
  } catch (err) {
    return { browser: true, answering: false, reason: String(err && err.message || err) };
  } finally {
    cdp.close();
  }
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
  const world = await fetch(`${WORLD}/join`, { signal: AbortSignal.timeout(HTTP_TIMEOUT) })
    .then((r) => r.ok)
    .catch(() => false);
  if (!world) throw new Error(`Foundry is not answering at ${WORLD}`);

  const state = readState();
  const up = await debuggerUp();

  // Reuse a browser that is up AND whose world tab answers. A browser whose
  // renderer died is not reusable: it holds the debugging port and answers
  // nothing, which is exactly the state that looks healthy from outside.
  if (up) {
    const probe = await probeWorld();
    if (probe.answering && probe.game?.ready && probe.game?.isGM) {
      writeState({ ...state, wsUrl: up.webSocketDebuggerUrl, url: probe.page.url,
        checkedAt: new Date().toISOString(), probe: probe.game });
      return probe.game;
    }
    if (probe.answering) {
      // Page is alive but not in a GM seat: join it, don't relaunch.
      return await joinExisting(probe);
    }
    console.error(`gm-client: browser is up but ${probe.reason} — restarting it`);
    await stop();
    await sleep(1000);
  } else if (state) {
    console.error('gm-client: no debugging port answering — starting a fresh browser');
  }

  const launched = await launch();
  writeState({ launchedAt: new Date().toISOString(), pid: launched.pid, browser: launched.version });
  return await joinExisting(null);
}

/** Get the (new or existing) tab into the GM seat and record where it landed. */
async function joinExisting() {
  const cdp = await openCdp();
  if (!cdp) throw new Error('no debugging port answering');
  try {
    let page = await cdp.findPage();
    if (!page) {
      // Reuse the blank tab Chrome starts with. `Target.createTarget` fails with
      // "Failed to open a new tab" while the browser is still booting, and a
      // second tab on the same world would take a second GM seat anyway.
      const { targetInfos } = await cdp.send('Target.getTargets');
      const blank = targetInfos.find((t) => t.type === 'page' && t.url === 'about:blank');
      if (blank) {
        page = blank;
      } else {
        const { targetId } = await cdp.send('Target.createTarget', { url: 'about:blank' });
        const after = await cdp.send('Target.getTargets');
        page = after.targetInfos.find((t) => t.targetId === targetId) || null;
        if (!page) throw new Error('the browser did not open a tab');
      }
    }
    await cdp.attach(page.targetId);
    await cdp.send('Emulation.setDeviceMetricsOverride', {
      width: 1400, height: 900, deviceScaleFactor: 1, mobile: false,
    });
    if (!page.url.startsWith(WORLD)) {
      await cdp.send('Page.enable').catch(() => {});
      await cdp.send('Page.navigate', { url: `${WORLD}/join` });
      // Foundry's bundle is heavy and its first paint blocks the main thread.
      // A cold load gets a long first command; a page that is merely busy is
      // not a page that is dead.
      await sleep(2000);
      await cdp.eval('document.readyState', false, 30000).catch(() => null);
    }

    let probe = await cdp.eval(STATE_PROBE, true, 30000).catch(() => ({ ready: false }));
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

    // Record where the page actually ended up, not where it started: the join
    // submit navigates to /game, so the URL captured before the join is stale.
    const after = await cdp.findPage().catch(() => null);
    const v = await debuggerUp();
    writeState({
      ...readState(),
      wsUrl: v?.webSocketDebuggerUrl,
      pageId: after?.targetId ?? page.targetId,
      url: after?.url ?? page.url,
      checkedAt: new Date().toISOString(),
      probe,
    });

    if (!probe.ready || !probe.isGM) {
      throw new Error(`client did not reach a GM seat: ${JSON.stringify(probe)}`);
    }
    return probe;
  } finally {
    cdp.close();
  }
}

async function stop() {
  const state = readState();
  const v = await debuggerUp();
  if (!v) return { stopped: false, reason: 'no debugging port answering' };
  const cdp = new Cdp(v.webSocketDebuggerUrl);
  await cdp.connect();
  await cdp.send('Browser.close').catch(() => {});
  cdp.close();
  // The port lingers for a moment after Browser.close. Wait it out, so the
  // caller can relaunch immediately without racing the dying process.
  for (let i = 0; i < 50; i += 1) {
    if (!(await debuggerUp())) break;
    await sleep(200);
  }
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
      const probe = await probeWorld();
      if (!probe.answering) throw new Error(probe.reason);
      const cdp = await openCdp();
      try {
        const page = await cdp.findPage();
        await cdp.attach(page.targetId);
        const value = await cdp.eval(process.argv[3] || '1');
        console.log(JSON.stringify({ url: page.url, value }, null, 2));
        return 0;
      } finally {
        cdp.close();
      }
    }
    if (cmd === 'status') {
      const probe = await probeWorld();
      console.log(JSON.stringify({ debuggingPort: probe.browser, state: readState(), probe }, null, 2));
      return probe.answering && probe.game?.isGM ? 0 : 1;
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
// A live websocket keeps the event loop open; every path here is finished.
setTimeout(() => process.exit(process.exitCode ?? 0), 50).unref();
