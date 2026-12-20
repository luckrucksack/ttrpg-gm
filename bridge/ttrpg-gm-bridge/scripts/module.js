/**
 * TTRPG GM Bridge — reports player-initiated actions to a local receiver.
 *
 * Authority: Foundry owns game state. This module never writes anything, never
 * mirrors state, and never becomes a second source of truth. It sends a stream
 * of "this happened" hints to bridge/foundry/events.py, which appends them to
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
      result = req.module ? await rollCheck(req) : await rollFormula(req);
    } catch (error) {
      result = { ok: false, error: error?.message || String(error) };
    }
    await reportRoll(req.id, result);
  }

  /**
   * A bare formula is still Foundry's roll. Foundry's own RNG evaluates it,
   * Foundry builds the chat message, and the faces come back with the total.
   * Nothing here computes a die: a number the table sees has to come from the
   * world, not from the bridge.
   */
  async function rollFormula(req) {
    const count = Math.max(1, Math.min(1000, Number(req.count ?? 1) || 1));
    const totals = [];
    let last = null;
    let messageId = null;
    for (let i = 0; i < count; i += 1) {
      const roll = new Roll(String(req.formula), {});
      await roll.evaluate();
      const mode = req.messageMode || "public";
      roll.options.messageMode = mode;
      totals.push(roll.total);
      last = roll;
      if (req.post) {
        const message = await roll.toMessage(
          { flavor: req.reason || "", flags: { [MODULE_ID]: { reason: req.reason || null, secretReason: req.secretReason || null } } },
          { messageMode: mode },
        );
        messageId = message?.id ?? null;
      }
    }
    return {
      ok: true,
      formula: String(req.formula),
      total: last.total,
      terms: last.terms.filter((t) => Array.isArray(t.results)).map((t) => ({
        faces: t.faces ?? null,
        results: t.results.filter((r) => r.active !== false).map((r) => r.result),
      })),
      count,
      totals,
      messageMode: req.messageMode || "public",
      chatMessageId: messageId,
    };
  }

  async function rollCheck(req) {
    const actor = game.actors.get(req.actorId);
    if (!actor) throw new Error(`no actor ${req.actorId} in this world`);
    // A dynamic import from inside a module script does not resolve Foundry's
    // bare paths: `systems/x/y.js` has to be a URL. Systems refer to
    // themselves that way in their own templates, so normalise rather than
    // demand a leading slash in the profile.
    const spec = String(req.module.import || "");
    const url = /^(?:https?:)?\//.test(spec) ? spec : `/${spec.replace(/^\.?\//, "")}`;
    const mod = await import(url);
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
    return {
      ok: true,
      total: roll.total,
      target: effective ?? roll.target ?? null,
      baseTarget: roll.target ?? null,
      modifier: roll.modifier ?? 0,
      formula: roll.formula,
      messageMode: roll.options?.messageMode ?? "public",
      chatMessageId: message?.id ?? null,
    };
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



  // -------------------------------------------------------------------------
  // VTT operations: scenes, tokens, drawings, pings, chat
  // -------------------------------------------------------------------------
  // The GM (an AI or a person) queues an operation; the Foundry client runs it
  // with Foundry's own API and permission model and reports what happened. The
  // bridge never writes world files directly, so there is one writer: Foundry.
  let execBusy = false;

  async function reportExec(id, result) {
    const token = setting("token");
    try {
      await fetch(receiverBase() + "/exec/result", {
        method: "POST",
        headers: { "content-type": "application/json", authorization: "Bearer " + token },
        body: JSON.stringify({ id, ...result }),
      });
    } catch (error) {
      console.warn(`${MODULE_ID}: could not report exec ${id} (${error.message})`);
    }
  }

  const sceneById = (id) => (id ? game.scenes.get(id) : canvas?.scene);
  const sceneByName = (name) => game.scenes.find((s) => s.name === name);

  function arrowPoints(x1, y1, x2, y2, head) {
    const ang = Math.atan2(y2 - y1, x2 - x1);
    const h = Math.max(6, head || 18);
    const spread = Math.PI / 7;
    const ax = x2 - h * Math.cos(ang - spread), ay = y2 - h * Math.sin(ang - spread);
    const bx = x2 - h * Math.cos(ang + spread), by = y2 - h * Math.sin(ang + spread);
    return [x1, y1, x2, y2, ax, ay, x2, y2, bx, by].map((n) => Math.round(n));
  }

  async function runExec(req) {
    let result;
    try {
      switch (req.op) {
        case "scene.create": {
          const data = {
            name: req.name,
            width: req.width,
            height: req.height,
            padding: req.padding ?? 0,
            background: { src: req.image },
            grid: {
              size: req.grid ?? 100,
              type: 1,
              units: req.units ?? "m",
              distance: req.distance ?? 1.5,
              color: "#000000",
              alpha: 0.18,
            },
            navigation: req.navigation ?? true,
            globalLight: req.globalLight ?? true,
            tokenVision: req.tokenVision ?? false,
            fog: { exploration: false },
            flags: { [MODULE_ID]: { scale: req.scale ?? null, built: new Date().toISOString() } },
          };
          const [scene] = await Scene.createDocuments([data]);
          for (const lvl of scene.levels) await lvl.update({ background: { src: req.image } }, { diff: false });
          result = { ok: true, sceneId: scene.id, name: scene.name, width: scene.width, height: scene.height, grid: scene.grid?.size ?? null };
          break;
        }
        case "scene.list": {
          result = {
            ok: true,
            active: canvas?.scene?.id ?? null,
            scenes: game.scenes.map((s) => ({ id: s.id, name: s.name, grid: s.grid?.size ?? null,
              units: s.grid?.units ?? null, distance: s.grid?.distance ?? null })),
          };
          break;
        }
        case "scene.update": {
          const scene = sceneById(req.sceneId);
          if (!scene) throw new Error(`no scene ${req.sceneId}`);
          await scene.update(req.patch ?? {});
          // Foundry v14 keeps the map image on a Level document, not on the scene.
          const src = req.patch?.background?.src;
          if (src) {
            for (const lvl of scene.levels) await lvl.update({ background: { src } }, { diff: false });
          }
          result = { ok: true, sceneId: scene.id, levelBackground: src ?? null };
          break;
        }
        case "scene.activate": {
          const scene = req.sceneId ? sceneById(req.sceneId) : sceneByName(req.name);
          if (!scene) throw new Error(`no scene ${req.sceneId ?? req.name}`);
          await scene.activate();
          result = { ok: true, sceneId: scene.id, name: scene.name };
          break;
        }
        case "token.create": {
          const scene = sceneById(req.sceneId) ?? sceneByName(req.sceneName);
          if (!scene) throw new Error("no scene given");
          const actor = req.actorId ? game.actors.get(req.actorId) : game.actors.getName(req.actorName ?? "");
          const doc = {
            name: req.name ?? actor?.name ?? "Token",
            actorId: actor?.id ?? null,
            actorLink: false,
            x: req.x, y: req.y,
            width: req.width ?? 1, height: req.height ?? 1,
            texture: { src: req.img ?? actor?.img ?? null },
            disposition: req.disposition ?? 1,
            hidden: req.hidden ?? false,
            vision: false,
          };
          if (!doc.texture.src) delete doc.texture;
          if (req.unit === "fraction") {
            const gs = scene.grid?.size ?? 100;
            const wPx = (doc.width ?? 1) * gs, hPx = (doc.height ?? 1) * gs;
            doc.x = Math.round(req.x * scene.width - wPx / 2);
            doc.y = Math.round(req.y * scene.height - hPx / 2);
          }
          const [tok] = await scene.createEmbeddedDocuments("Token", [doc]);
          result = { ok: true, tokenId: tok.id, sceneId: scene.id, x: tok.x, y: tok.y, width: tok.width, height: tok.height };
          break;
        }
        case "token.move": {
          const scene = sceneById(req.sceneId);
          if (!scene) throw new Error(`no scene ${req.sceneId}`);
          const tok = scene.tokens.get(req.tokenId);
          if (!tok) throw new Error(`no token ${req.tokenId}`);
          await tok.update({ x: req.x, y: req.y });
          result = { ok: true, tokenId: tok.id, x: tok.x, y: tok.y };
          break;
        }
        case "draw.create": {
          const scene = sceneById(req.sceneId) ?? sceneByName(req.sceneName);
          if (!scene) throw new Error("no scene given");
          const W = scene.width, H = scene.height;
          const px = (v, span) => (req.unit === "fraction" ? Math.round(v * span) : v);
          const docs = (req.shapes ?? []).map((s) => {
            const base = {
              author: game.user.id,
              x: px(s.x ?? 0, W), y: px(s.y ?? 0, H),
              hidden: false, locked: false,
              strokeWidth: s.strokeWidth ?? 4,
              strokeColor: s.color ?? "#d21f1f",
              strokeAlpha: s.strokeAlpha ?? 1,
              fillType: s.fill ? 1 : 0,
              fillColor: s.color ?? "#d21f1f",
              fillAlpha: s.fillAlpha ?? 0.15,
            };
            // Foundry v14 has no circle shape: a circle is an ellipse with equal axes.
            if (s.type === "circle") {
              const d = px(s.radius, W) * 2;
              return { ...base, shape: { type: "e", x: -Math.round(d / 2), y: -Math.round(d / 2), width: Math.round(d), height: Math.round(d) } };
            }
            if (s.type === "ellipse") return { ...base, shape: { type: "e", x: 0, y: 0, width: px(s.width, W), height: px(s.height, H) } };
            if (s.type === "rect") return { ...base, shape: { type: "r", x: 0, y: 0, width: px(s.width, W), height: px(s.height, H) } };
            if (s.type === "arrow") {
              const dx = px(s.dx, W), dy = px(s.dy, H);
              return { ...base, shape: { type: "p", points: arrowPoints(0, 0, dx, dy, s.head) } };
            }
            if (s.type === "line") {
              const dx = px(s.dx, W), dy = px(s.dy, H);
              return { ...base, shape: { type: "p", points: [0, 0, dx, dy] } };
            }
            throw new Error(`unknown shape ${s.type} (this Foundry refuses text drawings: label in chat instead)`);
          });
          const created = await scene.createEmbeddedDocuments("Drawing", docs);
          result = { ok: true, sceneId: scene.id, drawingIds: created.map((d) => d.id) };
          break;
        }
        case "draw.clear": {
          const scene = sceneById(req.sceneId) ?? sceneByName(req.sceneName);
          if (!scene) throw new Error("no scene given");
          const ids = scene.drawings.map((d) => d.id);
          if (ids.length) await scene.deleteEmbeddedDocuments("Drawing", ids);
          result = { ok: true, removed: ids.length };
          break;
        }
        case "world.unpause": {
          await game.togglePause(false, { broadcast: true });
          result = { ok: true, paused: game.paused };
          break;
        }
        case "ping": {
          if (!canvas?.ping) throw new Error("canvas not ready");
          await canvas.ping({ x: req.x, y: req.y });
          result = { ok: true };
          break;
        }
        case "chat": {
          const msg = await ChatMessage.create({
            content: req.content,
            whisper: req.gmOnly ? game.users.filter((u) => u.isGM).map((u) => u.id) : [],
          });
          result = { ok: true, messageId: msg?.id ?? null };
          break;
        }
        case "journal.create": {
          const pages = (req.pages ?? [{ name: req.name, text: req.content ?? "" }]).map((p) => ({
            name: p.name ?? req.name,
            type: "text",
            text: { content: p.text ?? p.content ?? "", format: 1 },
          }));
          const [entry] = await JournalEntry.createDocuments([{ name: req.name, pages }]);
          result = { ok: true, journalId: entry.id, name: entry.name };
          break;
        }
        default:
          throw new Error(`unknown op ${req.op}`);
      }
    } catch (error) {
      result = { ok: false, error: error?.message || String(error) };
    }
    await reportExec(req.id, result);
  }

  async function pollExecs() {
    if (execBusy || !game.user?.isGM) return;
    const token = setting("token");
    if (!token) return;
    execBusy = true;
    try {
      const res = await fetch(receiverBase() + "/exec/queue", {
        headers: { authorization: "Bearer " + token, "x-foundry-client": "1" },
      });
      if (!res.ok) return;
      const body = await res.json();
      for (const req of body.requests ?? []) await runExec(req);
    } catch (error) {
      /* receiver down: the caller times out and says so */
    } finally {
      execBusy = false;
    }
  }

  setInterval(pollExecs, 1000);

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
    pollExecs,
  };
});
