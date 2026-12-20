/**
 * Exercises bridge/ttrpg-gm-bridge/scripts/module.js against a fake Foundry.
 * Proves the filtering (players only), the id scheme, the drag coalescing and
 * the offline queue — without needing a browser or a live world.
 */
import assert from "node:assert/strict";

const onceQ = {};
const liveQ = {};
globalThis.Hooks = {
  once(name, fn) { (onceQ[name] ||= []).push(fn); },
  on(name, fn) { (liveQ[name] ||= []).push(fn); },
};

const users = new Map();
function mkUser(id, name, role) { users.set(id, { id, name, role }); return users.get(id); }
const player = mkUser("u-player", "Chris", 1);
const gm = mkUser("u-gm", "Gamemaster", 4);
const assistant = mkUser("u-api", "mcp-api", 3);

const settings = { endpoint: "http://127.0.0.1:8765/events", token: "test-token" };
const actors = new Map([["a1", { id: "a1", name: "Ghent", ownership: { "u-player": 3, default: 0 } }]]);

globalThis.game = {
  user: player,
  users: { get: (id) => users.get(id) ?? null, filter: (f) => [...users.values()].filter(f) },
  actors: { get: (id) => actors.get(id) ?? null },
  world: { id: "deltagreen" },
  modules: new Map([["ttrpg-gm-bridge", {}]]),
  settings: {
    register: (mod, key, cfg) => { if (!(key in settings)) settings[key] = cfg.default; },
    get: (mod, key) => settings[key],
  },
};
globalThis.canvas = { scene: { id: "scene-1" } };

const store = new Map();
globalThis.localStorage = {
  getItem: (k) => store.get(k) ?? null,
  setItem: (k, v) => store.set(k, v),
};

let sent = [];
let receiverUp = true;
globalThis.fetch = async (url, opts) => {
  if (!receiverUp) throw new Error("ECONNREFUSED");
  const body = JSON.parse(opts.body);
  assert.equal(opts.headers.authorization, "Bearer test-token");
  sent.push(...body.events);
  return { ok: true, status: 200, json: async () => ({ ok: true }) };
};

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const fire = async (name, ...args) => { for (const fn of liveQ[name] || []) await fn(...args); };

await import(new URL("../bridge/ttrpg-gm-bridge/scripts/module.js", import.meta.url).href);
for (const fn of onceQ.init || []) await fn();
for (const fn of onceQ.ready || []) await fn();
const api = game.modules.get("ttrpg-gm-bridge").api;

function chat(id, user, isRoll, rolls = []) {
  return fire("createChatMessage", {
    id, isRoll, rolls, content: isRoll ? "" : "<p>I check the door</p>",
    speaker: { actor: "a1" },
  }, {}, user.id);
}

// 1. player chat is reported
await chat("m1", player, false);
await sleep(30);
assert.equal(sent.length, 1, "player chat should be sent");
assert.equal(sent[0].type, "chat");
assert.equal(sent[0].id, "chat:m1");
assert.equal(sent[0].user.id, "u-player");
assert.equal(sent[0].actor.name, "Ghent");
assert.equal(sent[0].data.content, "I check the door");

// 2. GM chat is not
await chat("m2", gm, false);
// 3. assistant-GM (the bridge account) chat is not — its writes are the GM's own
await chat("m3", assistant, false);
await sleep(30);
assert.equal(sent.length, 1, "GM and assistant-GM actions must not be forwarded");

// 4. a player roll carries the formula and total
await chat("m4", player, true, [{ formula: "1d100", total: 37 }]);
await sleep(30);
assert.equal(sent.length, 2);
assert.equal(sent[1].type, "roll");
assert.deepEqual(sent[1].data.rolls, [{ formula: "1d100", total: 37 }]);

// 5. a drag coalesces to one final position
const token = { id: "t1", actor: { id: "a1", name: "Ghent" }, x: 100, y: 100, elevation: 0, parent: { id: "scene-1" } };
// Foundry has already applied the change when the hook fires, so the document
// is mutated the same way here.
const move = async (changes, userId) => { Object.assign(token, changes); await fire("updateToken", token, changes, {}, userId); };
await move({ x: 120 }, player.id);
await move({ x: 160 }, player.id);
await move({ x: 200, y: 140 }, player.id);
await sleep(600);
assert.equal(sent.length, 3, "three updates inside one drag must produce one event");
assert.equal(sent[2].type, "token-move");
assert.equal(sent[2].data.x, 200);
assert.equal(sent[2].data.y, 140);

// 6. a GM drag is not reported
await move({ x: 300 }, gm.id);
await sleep(600);
assert.equal(sent.length, 3, "GM token moves must not be forwarded");

// 7. combat turn: attributed to the combatant's owner, id is stable
const combat = {
  id: "c1", round: 2, turn: 0,
  combatants: { get: () => ({ actor: actors.get("a1") }) },
};
await fire("combatTurnChange", combat, { turn: -1 }, { round: 2, turn: 0, combatantId: "cb1" });
await sleep(30);
assert.equal(sent.length, 4);
assert.equal(sent[3].type, "combat-turn");
assert.equal(sent[3].id, "turn:c1:2:0");
assert.equal(sent[3].user.id, "u-player", "turn attributed to the combatant's owning player");

// 8. receiver down: events queue instead of vanishing
receiverUp = false;
await chat("m5", player, false);
await sleep(1200);
assert.equal(api.queued >= 1, true, "queue must hold events while the receiver is down");
const held = sent.length;

// 9. receiver back: the queue drains
receiverUp = true;
await api.flush();
await sleep(200);
assert.equal(sent.length, held + 1, "queued event must be delivered on recovery");
assert.equal(api.queued, 0);

// 10. the queue survives a reload (localStorage)
receiverUp = false;
await chat("m6", player, false);
await sleep(50);
assert.ok(store.get("ttrpg-gm-bridge:queue"), "queue is persisted for the next page load");

console.log("module harness: 10/10 checks passed");
// the retry timer is still armed by design; stop the process explicitly
process.exit(0);
