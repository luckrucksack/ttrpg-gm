/**
 * TTRPG GM Bridge — reports player-initiated actions to a local receiver.
 *
 * Authority: Foundry owns game state. This module never writes anything, never
 * mirrors state, and never becomes a second source of truth. It sends a stream
 * of "this happened" hints to bridge/events.py, which appends them to
 * campaigns/active/events.jsonl. The GM must re-read authoritative state
 * through the MCP bridge before acting on any of them.
 *
 * Who emits: every client loads this module. An event is forwarded only when
 * the *acting* user is a player (role PLAYER or TRUSTED). GM and assistant-GM
 * actions are dropped on purpose:
 *   - the GM's own writes are already known to the GM, and echoing them back
 *     would double every action;
 *   - the MCP bridge connects as an assistant-GM account, so its writes are
 *     excluded by the same rule and never loop back as "player" events.
 * Player actions therefore reach the GM even when no GM tab is open.
 *
 * Reliability: the receiver can be down for as long as it likes. Events queue
 * in memory (and in localStorage across reloads), bounded at MAX_QUEUE, and are
 * retried with exponential backoff. Nothing is dropped silently: if the queue
 * fills, the oldest are discarded and a counter is kept.
 */
const MODULE_ID = "ttrpg-gm-bridge";
const QUEUE_KEY = "ttrpg-gm-bridge:queue";
const MAX_QUEUE = 500;
const BATCH = 50;
const COALESCE_MS = 400;
const BACKOFF_MIN = 1000;
const BACKOFF_MAX = 30000;

let queue = [];
let dropped = 0;
let backoff = BACKOFF_MIN;
let flushing = false;
let flushTimer = null;
const pendingMoves = new Map();

// ---------------------------------------------------------------------------
// Settings
// ---------------------------------------------------------------------------
Hooks.once("init", () => {
  game.settings.register(MODULE_ID, "endpoint", {
    name: "Receiver URL",
    hint: "Where player actions are posted. Default: the local receiver.",
    scope: "world",
    config: true,
    type: String,
    default: "http://127.0.0.1:8765/events",
  });
  game.settings.register(MODULE_ID, "token", {
    name: "Shared token",
    hint: "Must match TTRPG_EVENTS_TOKEN in the ttrpg profile .env.",
    scope: "world",
    config: true,
    type: String,
    default: "",
  });
});

const setting = (key) => {
  try {
    return game.settings.get(MODULE_ID, key);
  } catch (e) {
    return key === "endpoint" ? "http://127.0.0.1:8765/events" : "";
  }
};

// ---------------------------------------------------------------------------
// Queue
// ---------------------------------------------------------------------------
function loadQueue() {
  try {
    const raw = globalThis.localStorage?.getItem(QUEUE_KEY);
    if (raw) queue = JSON.parse(raw).slice(-MAX_QUEUE);
  } catch (e) {
    queue = [];
  }
}

function persist() {
  try {
    globalThis.localStorage?.setItem(QUEUE_KEY, JSON.stringify(queue));
  } catch (e) {
    /* storage full or unavailable — the in-memory queue still works */
  }
}

function enqueue(event) {
  queue.push(event);
  while (queue.length > MAX_QUEUE) {
    queue.shift();
    dropped += 1;
  }
  persist();
  scheduleFlush(0);
}

function scheduleFlush(delay) {
  if (flushTimer) return;
  flushTimer = setTimeout(() => {
    flushTimer = null;
    flush();
  }, delay);
}

async function flush() {
  if (flushing || !queue.length) return;
  flushing = true;
  try {
    const batch = queue.slice(0, BATCH);
    const authHeader = "Bearer " + setting("token");
    const res = await fetch(setting("endpoint"), {
      method: "POST",
      headers: {
        "content-type": "application/json",
        authorization: authHeader,
      },
      body: JSON.stringify({ events: batch }),
    });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    queue.splice(0, batch.length);
    persist();
    backoff = BACKOFF_MIN;
    if (queue.length) scheduleFlush(0);
  } catch (e) {
    backoff = Math.min(backoff * 2, BACKOFF_MAX);
    console.warn(`${MODULE_ID}: receiver unreachable (${e.message}); retrying in ${backoff}ms`);
    scheduleFlush(backoff);
  } finally {
    flushing = false;
  }
}

// ---------------------------------------------------------------------------
// Event construction
// ---------------------------------------------------------------------------
/** Player roles only: PLAYER (1) and TRUSTED (2). GM (4) and assistant (3) are
 *  the GM's own side of the table. */
function isPlayer(user) {
  return !!user && typeof user.role === "number" && user.role <= 2;
}

function userOf(userId) {
  return game.users.get(userId) ?? (userId === game.user.id ? game.user : null);
}

function buildEvent(id, type, user, actor, data) {
  return {
    id,
    type,
    ts: new Date().toISOString(),
    world: game.world?.id ?? null,
    scene: canvas?.scene?.id ?? null,
    user: { id: user.id, name: user.name, role: user.role },
    actor: actor ? { id: actor.id ?? actor._id, name: actor.name } : null,
    data,
  };
}

// ---------------------------------------------------------------------------
// Hooks
// ---------------------------------------------------------------------------
Hooks.once("ready", () => {
  loadQueue();
  scheduleFlush(0);

  // Only a GM client runs checks: it owns the chat message and the visibility.
  if (game.user?.isGM) {
    setInterval(pollRolls, 1000);
  }

  // Chat and dice rolls: one event per message.
  Hooks.on("createChatMessage", (message, options, userId) => {
    const user = userOf(userId);
    if (!isPlayer(user)) return;
    const rolls = (message.rolls ?? []).map((r) => ({ formula: r.formula, total: r.total }));
    const actor = message.speaker?.actor ? game.actors.get(message.speaker.actor) : null;
    enqueue(
      buildEvent(`chat:${message.id}`, message.isRoll ? "roll" : "chat", user, actor, {
        messageId: message.id,
        content: String(message.content ?? "").replace(/<[^>]+>/g, " ").replace(/\s+/g, " ").trim().slice(0, 2000),
        isRoll: !!message.isRoll,
        rolls,
      })
    );
  });

  // Combat turn changes. The hook carries no acting user, so attribute the turn
  // to the combatant's owning player when the sheet says who that is, else to
  // this client's user. Every client sees the same turn, so the event id is
  // derived from (combat, round, turn): the receiver collapses the duplicates.
  Hooks.on("combatTurnChange", (combat, prior, current) => {
    const combatant = current?.combatantId ? combat.combatants.get(current.combatantId) : null;
    const actor = combatant?.actor ?? null;
    const owners = Object.entries(actor?.ownership ?? {}).filter(([id, lvl]) => id !== "default" && lvl >= 3);
    const owner = owners.length ? game.users.get(owners[0][0]) : null;
    const user = isPlayer(owner) ? owner : isPlayer(game.user) ? game.user : null;
    if (!user) return;
    const round = current?.round ?? combat.round;
    const turn = current?.turn ?? combat.turn;
    enqueue(
      buildEvent(`turn:${combat.id}:${round}:${turn}`, "combat-turn", user, actor, {
        combatId: combat.id,
        round: current?.round ?? combat.round,
        turn: current?.turn ?? combat.turn,
        combatantId: current?.combatantId ?? null,
        priorTurn: prior?.turn ?? null,
      })
    );
  });

  // Token moves: coalesce a drag into one final position.
  Hooks.on("updateToken", (tokenDoc, changes, options, userId) => {
    if (!("x" in changes) && !("y" in changes)) return;
    const user = userOf(userId);
    if (!isPlayer(user)) return;
    const key = `${user.id}:${tokenDoc.id}`;
    const prior = pendingMoves.get(key);
    if (prior) clearTimeout(prior);
    const timer = setTimeout(() => {
      pendingMoves.delete(key);
      // Same final position seen by several clients collapses to one event.
      const bucket = Math.floor(Date.now() / 5000);
      enqueue(
        buildEvent(`move:${tokenDoc.id}:${tokenDoc.x}:${tokenDoc.y}:${bucket}`, "token-move", user, tokenDoc.actor ?? null, {
          tokenId: tokenDoc.id,
          x: tokenDoc.x,
          y: tokenDoc.y,
          elevation: tokenDoc.elevation ?? 0,
          sceneId: tokenDoc.parent?.id ?? canvas?.scene?.id ?? null,
        })
      );
    }, COALESCE_MS);
    pendingMoves.set(key, timer);
  });

  // -------------------------------------------------------------------------
  // Rolls: the game system owns the math, so the roll runs here, in a client
  // -------------------------------------------------------------------------
  // A GM client polls for roll requests. A request names the system's own
  // factory, its process function, and the dataset they take; no game system is
  // named in this file. If the system cannot roll, the caller is told why. This
  // module never substitutes a bare die for a check.
  let rollBusy = false;

  const receiverBase = () => setting("endpoint").replace(/\/events$/, "");

  async function reportRoll(id, result) {
    const token = setting("token");
    try {
      await fetch(receiverBase() + "/roll/result", {
        method: "POST",
        headers: { "content-type": "application/json", authorization: "Bearer " + token },
        body: JSON.stringify({ id, ...result }),
      });
    } catch (error) {
      console.warn(`${MODULE_ID}: could not report roll ${id} (${error.message})`);
    }
  }

  async function runRoll(req) {
    let result;
    try {
      const actor = game.actors.get(req.actorId);
      if (!actor) throw new Error(`no actor ${req.actorId} in this world`);
      const mod = await import(req.module.import);
      const factory = mod[req.module.factory];
      const process = mod[req.module.process];
      if (typeof factory !== "function" || typeof process !== "function") {
        throw new Error(`${req.module.import} exports no ${req.module.factory} / ${req.module.process}`);
      }
      const roll = factory(req.module.dataset ?? {}, { actor, item: null, token: null });
      roll.modifier = Number(req.modifier ?? 0);
      if (req.messageMode) roll.options.messageMode = req.messageMode;
      const seen = new Set(game.messages.keys());
      await process(undefined, roll);
      const message = game.messages.contents.filter((m) => !seen.has(m.id)).pop();
      // effectiveTarget is the system's own arithmetic: base target plus any
      // active-effect modifier plus the situational modifier the GM passed.
      // Report both so a dropped adjustment is visible on the table.
      const effective = roll.effectiveTarget ?? null;
      result = {
        ok: true,
        total: roll.total,
        target: effective ?? roll.target ?? null,
        baseTarget: roll.target ?? null,
        modifier: roll.modifier ?? 0,
        formula: roll.formula,
        messageMode: roll.options?.messageMode ?? "public",
        chatMessageId: message?.id ?? null,
      };
    } catch (error) {
      result = { ok: false, error: error?.message || String(error) };
    }
    await reportRoll(req.id, result);
  }

  async function pollRolls() {
    if (rollBusy) return;
    const token = setting("token");
    if (!token) return;
    rollBusy = true;
    try {
      const res = await fetch(receiverBase() + "/roll/queue", {
        headers: { authorization: "Bearer " + token, "x-foundry-client": "1" },
      });
      if (!res.ok) return;
      const body = await res.json();
      for (const req of body.requests ?? []) await runRoll(req);
    } catch (error) {
      // The receiver is allowed to be down. The GM's request times out and
      // says so; nothing is faked here.
    } finally {
      rollBusy = false;
    }
  }


  game.modules.get(MODULE_ID).api = {
    get queued() {
      return queue.length;
    },
    get dropped() {
      return dropped;
    },
    flush,
    peek: () => queue.slice(),
    pollRolls,
  };
});
