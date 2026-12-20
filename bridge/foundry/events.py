#!/usr/bin/env python3
"""events.py — the local receiver for player actions from Foundry.

The Foundry module (bridge/ttrpg-gm-bridge) posts what players did; this writes
it down. It is a log, not a state store: Foundry owns state, and every event is
a hint the GM must confirm against the authoritative read before acting on it.

    python3 bridge/foundry/events.py serve            # listen on 127.0.0.1:8765
    python3 bridge/foundry/events.py read --limit 20  # what players just did
    python3 bridge/foundry/events.py stats

Auth: the module sends `Authorization: Bearer <token>`; the token is
TTRPG_EVENTS_TOKEN from the ttrpg profile .env. Requests without it are refused,
so a stray page on the machine cannot write into the campaign log.

Storage: campaigns/active/events.jsonl, one JSON object per line, rotated at
ROTATE_BYTES. Duplicate ids are dropped — several Foundry clients see the same
turn or token move, and the module derives a stable id for those so the log
holds one copy.
"""
from __future__ import annotations

import argparse
import hmac
import json
import os
import re
import subprocess
import sys
import threading
import time
import uuid
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent.parent
EVENTS_DIR = REPO / "campaigns" / "active"
EVENTS_FILE = EVENTS_DIR / "events.jsonl"
ENV_FILE = Path.home() / ".hermes" / "profiles" / "ttrpg" / ".env"
TOKEN_KEY = "TTRPG_EVENTS_TOKEN"
ROTATE_BYTES = 5 * 1024 * 1024
MAX_BODY = 2 * 1024 * 1024
DEDUPE_MEMORY = 5000
DEFAULT_PORT = 8765

_lock = threading.Lock()

# --- roll queue -----------------------------------------------------------
# The GM asks for a check; a Foundry GM client executes it with the game
# system's own roll functions and reports back. This process never rolls: it
# only carries the request and the answer. If no client has polled recently the
# request fails loudly instead of being faked.
_rolls: dict[str, dict] = {}
_rolls_lock = threading.Lock()
_last_poll = 0.0
CLIENT_SILENCE = 5.0   # seconds without a poll => no Foundry client connected
ROLL_WAIT = 25.0       # seconds to wait for the client to answer
ROLL_KEEP = 300.0      # forget finished requests after this long
# The one instruction that gets a caller back on the API road instead of the
# visible UI. Reused so every failure message says the same thing.
GM_HINT = ("run `node ~/ttrpg_gm/bridge/foundry/gm-client.mjs ensure` (headless GM client, "
           "no window, no focus change), then retry")


# --- exec queue -----------------------------------------------------------
# VTT operations (scenes, tokens, drawings, pings, chat) are executed by the
# Foundry client, never here. This process carries the request and the answer,
# exactly like the roll queue, so the GM's table manipulation runs in Foundry
# with Foundry's own permission model instead of writing files behind its back.
_execs: dict[str, dict] = {}
_execs_lock = threading.Lock()
EXEC_WAIT = 20.0


def request_exec(op: dict, wait: float = EXEC_WAIT) -> tuple[int, dict]:
    """Queue a VTT operation for the Foundry client and wait for its answer."""
    _prune_rolls()
    if not _client_connected():
        return 503, {
            "ok": False,
            "error": "no Foundry client is connected: nothing was executed",
            "hint": GM_HINT,
        }
    rid = uuid.uuid4().hex[:12]
    rec = {"id": rid, "op": op, "result": None, "taken": False,
           "created": time.time(), "event": threading.Event()}
    with _execs_lock:
        _execs[rid] = rec
    if not rec["event"].wait(wait):
        with _execs_lock:
            _execs.pop(rid, None)
        return 504, {"ok": False, "error": f"the Foundry client did not answer within {int(wait)}s",
                     "hint": "the client stopped polling mid-request; " + GM_HINT}
    return 200, rec["result"]


def take_execs(mark: bool = True) -> list[dict]:
    global _last_poll
    if mark:
        _last_poll = time.time()
    out = []
    now = time.time()
    with _execs_lock:
        for rid, rec in list(_execs.items()):
            if rec["result"] is not None and now - rec["created"] > ROLL_KEEP:
                _execs.pop(rid, None)
                continue
            if rec["result"] is None and not rec["taken"]:
                rec["taken"] = True
                out.append({**rec["op"], "id": rid})
    return out


def resolve_exec(rid: str, result: dict) -> bool:
    with _execs_lock:
        rec = _execs.get(rid)
    if not rec:
        return False
    rec["result"] = result
    rec["event"].set()
    return True


def _client_connected() -> bool:
    return (time.time() - _last_poll) < CLIENT_SILENCE


def _prune_rolls() -> None:
    now = time.time()
    with _rolls_lock:
        for rid, rec in list(_rolls.items()):
            if rec["result"] is not None and now - rec["created"] > ROLL_KEEP:
                _rolls.pop(rid, None)
            elif rec["result"] is None and now - rec["created"] > ROLL_KEEP:
                _rolls.pop(rid, None)


def request_roll(request: dict, wait: float = ROLL_WAIT) -> tuple[int, dict]:
    """Queue a roll for the Foundry client and wait for its answer.

    Returns (http_status, payload). 503 means no client is connected, which is
    the caller's cue to fail loudly rather than invent a number.
    """
    _prune_rolls()
    if not _client_connected():
        return 503, {
            "ok": False,
            "error": "no Foundry client is connected: the roll did not happen",
            "hint": GM_HINT,
        }
    rid = uuid.uuid4().hex[:12]
    # Public is the default; a hidden roll is the exception, and the exception is
    # recorded with the reason the caller gave. The tool refuses a secret roll
    # with no reason, so a null here means somebody went around the tool — which
    # is exactly what the log should show.
    if request.get("messageMode") == "gm":
        append_events([{
            "id": f"secret-{rid}",
            "type": "roll.secret",
            "at": datetime.now(timezone.utc).isoformat(),
            "reason": request.get("secretReason"),
            "actorId": request.get("actorId"),
            "check": request.get("check"),
            "formula": request.get("formula"),
        }])
    rec = {"id": rid, "request": request, "result": None, "taken": False,
           "created": time.time(), "event": threading.Event()}
    with _rolls_lock:
        _rolls[rid] = rec
    if not rec["event"].wait(wait):
        with _rolls_lock:
            _rolls.pop(rid, None)
        return 504, {"ok": False, "error": f"the Foundry client did not answer within {int(wait)}s",
                     "hint": "the client stopped polling mid-request; " + GM_HINT}
    return 200, rec["result"]


def take_rolls(mark: bool = True) -> list[dict]:
    """Hand the client every request it has not taken yet.

    Only a caller that identifies itself as the Foundry module counts as the
    client heartbeat; anything else (a health probe, a test) must not make a
    roll look deliverable when nobody is there to run it.
    """
    global _last_poll
    if mark:
        _last_poll = time.time()
    out = []
    with _rolls_lock:
        for rec in _rolls.values():
            if rec["result"] is None and not rec["taken"]:
                rec["taken"] = True
                out.append({**rec["request"], "id": rec["id"]})
    return out


def resolve_roll(rid: str, result: dict) -> bool:
    with _rolls_lock:
        rec = _rolls.get(rid)
    if not rec:
        return False
    rec["result"] = result
    rec["event"].set()
    return True


_seen: list[str] = []
_seen_set: set[str] = set()
_seq = 0


def load_token() -> str | None:
    token = os.environ.get(TOKEN_KEY)
    if token:
        return token.strip()
    if not ENV_FILE.exists():
        return None
    for line in ENV_FILE.read_text(errors="replace").splitlines():
        m = re.match(rf"^\s*{TOKEN_KEY}\s*=\s*(.+)$", line)
        if m:
            return m.group(1).strip().strip("'\"")
    return None


def _remember(event_id: str) -> None:
    _seen.append(event_id)
    _seen_set.add(event_id)
    while len(_seen) > DEDUPE_MEMORY:
        old = _seen.pop(0)
        _seen_set.discard(old)


def _load_tail_ids() -> None:
    """Prime the dedupe set from the end of the log, so a restart does not
    re-append events that are already recorded."""
    global _seq
    if not EVENTS_FILE.exists():
        return
    with EVENTS_FILE.open("rb") as fh:
        fh.seek(0, os.SEEK_END)
        size = fh.tell()
        fh.seek(max(0, size - 512 * 1024))
        tail = fh.read().decode("utf-8", "replace").splitlines()
    for line in tail[-DEDUPE_MEMORY:]:
        try:
            rec = json.loads(line)
        except Exception:
            continue
        if "id" in rec:
            _remember(rec["id"])
        if isinstance(rec.get("seq"), int):
            _seq = max(_seq, rec["seq"])


def _rotate_if_needed() -> None:
    if EVENTS_FILE.exists() and EVENTS_FILE.stat().st_size > ROTATE_BYTES:
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        EVENTS_FILE.rename(EVENTS_DIR / f"events-{stamp}.jsonl")


def append_events(events: list[dict]) -> tuple[int, int]:
    """Append accepted events; returns (accepted, skipped_duplicates)."""
    global _seq
    accepted = skipped = 0
    with _lock:
        EVENTS_DIR.mkdir(parents=True, exist_ok=True)
        _rotate_if_needed()
        with EVENTS_FILE.open("a", encoding="utf-8") as fh:
            for ev in events:
                if not isinstance(ev, dict):
                    continue
                event_id = str(ev.get("id") or "")
                if not event_id or event_id in _seen_set:
                    skipped += 1
                    continue
                _seq += 1
                record = dict(ev)
                record["seq"] = _seq
                record["received"] = datetime.now(timezone.utc).isoformat()
                fh.write(json.dumps(record, ensure_ascii=False) + "\n")
                _remember(event_id)
                accepted += 1
            fh.flush()
            os.fsync(fh.fileno())
    return accepted, skipped


class Handler(BaseHTTPRequestHandler):
    server_version = "ttrpg-events/1"

    def log_message(self, format, *args):  # noqa: A002 - matches the base signature
        sys.stderr.write("events: " + (format % args) + "\n")

    def _cors(self) -> None:
        """The Foundry page is a different origin (localhost:30000), so the
        module's fetches are cross-origin and carry an authorization header,
        which the browser preflights. Without these headers every module
        request fails as an opaque network error and the module looks dead."""
        self.send_header("access-control-allow-origin", "*")
        self.send_header("access-control-allow-methods", "GET, POST, OPTIONS")
        self.send_header("access-control-allow-headers", "authorization, content-type, x-foundry-client")
        self.send_header("access-control-max-age", "600")

    def do_OPTIONS(self):  # noqa: N802
        self.send_response(204)
        self._cors()
        self.send_header("content-length", "0")
        self.end_headers()

    def _reply(self, code: int, payload: dict) -> None:
        body = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(body)))
        self._cors()
        self.end_headers()
        self.wfile.write(body)

    def _authorised(self) -> bool:
        expected = load_token()
        if not expected:
            self._reply(503, {"ok": False, "error": f"{TOKEN_KEY} not configured"})
            return False
        header = self.headers.get("authorization", "")
        supplied = header[7:] if header.lower().startswith("bearer ") else ""
        if not hmac.compare_digest(supplied, expected):
            self._reply(401, {"ok": False, "error": "bad token"})
            return False
        return True

    def do_GET(self):  # noqa: N802
        if self.path == "/health":
            return self._reply(
                200,
                {
                    "ok": True,
                    "queued": _seq,
                    "file": str(EVENTS_FILE),
                    "bytes": EVENTS_FILE.stat().st_size if EVENTS_FILE.exists() else 0,
                    "foundry_client": _client_connected(),
                    "rolls_pending": sum(1 for r in _rolls.values() if r["result"] is None),
                    "execs_pending": sum(1 for r in _execs.values() if r["result"] is None),
                },
            )
        if self.path == "/roll/queue":
            if not self._authorised():
                return
            mark = self.headers.get("x-foundry-client", "") == "1"
            return self._reply(200, {"ok": True, "requests": take_rolls(mark)})
        if self.path == "/exec/queue":
            if not self._authorised():
                return
            mark = self.headers.get("x-foundry-client", "") == "1"
            return self._reply(200, {"ok": True, "requests": take_execs(mark)})
        return self._reply(404, {"ok": False, "error": "not found"})

    def _read_json(self):
        try:
            length = int(self.headers.get("content-length", "0"))
        except ValueError:
            return None, (400, {"ok": False, "error": "bad content-length"})
        if length <= 0 or length > MAX_BODY:
            return None, (413, {"ok": False, "error": "body too large or empty"})
        try:
            return json.loads(self.rfile.read(length)), None
        except Exception as exc:
            return None, (400, {"ok": False, "error": f"bad json: {exc}"})

    def do_POST(self):  # noqa: N802
        if self.path == "/roll/request":
            if not self._authorised():
                return
            payload, err = self._read_json()
            if err:
                return self._reply(*err)
            if not isinstance(payload, dict) or not (payload.get("actorId") or payload.get("formula")):
                return self._reply(
                    400,
                    {"ok": False, "error": "expected {actorId, module, ...} for a check, or {formula, ...} for dice"},
                )
            code, result = request_roll(payload)
            return self._reply(code, result)

        if self.path == "/roll/result":
            if not self._authorised():
                return
            payload, err = self._read_json()
            if err:
                return self._reply(*err)
            rid = payload.get("id") if isinstance(payload, dict) else None
            if not rid:
                return self._reply(400, {"ok": False, "error": "expected {id, ...}"})
            found = resolve_roll(rid, payload)
            return self._reply(200 if found else 404, {"ok": found})

        if self.path == "/exec/request":
            if not self._authorised():
                return
            payload, err = self._read_json()
            if err:
                return self._reply(*err)
            if not isinstance(payload, dict) or not payload.get("op"):
                return self._reply(400, {"ok": False, "error": "expected {op, ...}"})
            code, result = request_exec(payload)
            return self._reply(code, result)

        if self.path == "/exec/result":
            if not self._authorised():
                return
            payload, err = self._read_json()
            if err:
                return self._reply(*err)
            rid = payload.get("id") if isinstance(payload, dict) else None
            if not rid:
                return self._reply(400, {"ok": False, "error": "expected {id, ...}"})
            found = resolve_exec(rid, payload)
            return self._reply(200 if found else 404, {"ok": found})

        if self.path != "/events":
            return self._reply(404, {"ok": False, "error": "not found"})
        if not self._authorised():
            return
        try:
            length = int(self.headers.get("content-length", "0"))
        except ValueError:
            return self._reply(400, {"ok": False, "error": "bad content-length"})
        if length <= 0 or length > MAX_BODY:
            return self._reply(413, {"ok": False, "error": "body too large or empty"})
        try:
            payload = json.loads(self.rfile.read(length))
        except Exception as exc:
            return self._reply(400, {"ok": False, "error": f"bad json: {exc}"})
        events = payload.get("events") if isinstance(payload, dict) else None
        if not isinstance(events, list):
            return self._reply(400, {"ok": False, "error": "expected {\"events\": [...]}"})
        accepted, skipped = append_events(events)
        return self._reply(200, {"ok": True, "accepted": accepted, "skipped": skipped, "seq": _seq})


def serve(port: int) -> int:
    if not load_token():
        print(f"{TOKEN_KEY} is not set in {ENV_FILE} — the receiver would refuse every request.", file=sys.stderr)
        return 2
    _load_tail_ids()
    httpd = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"listening on http://127.0.0.1:{port}  ->  {EVENTS_FILE}  (seq {_seq})")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nstopped")
    finally:
        httpd.server_close()
    return 0


def iter_events() -> list[dict]:
    files = sorted(EVENTS_DIR.glob("events*.jsonl")) if EVENTS_DIR.exists() else []
    out: list[dict] = []
    for path in files:
        for line in path.read_text(errors="replace").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                out.append(json.loads(line))
            except Exception:
                continue
    return out


def read(limit: int, since: int, kind: str | None) -> int:
    rows = [e for e in iter_events() if isinstance(e.get("seq"), int)]
    rows.sort(key=lambda e: e["seq"])
    if since:
        rows = [e for e in rows if e["seq"] > since]
    if kind:
        rows = [e for e in rows if e.get("type") == kind]
    rows = rows[-limit:]
    for e in rows:
        who = (e.get("user") or {}).get("name", "?")
        actor = (e.get("actor") or {}).get("name")
        detail = e.get("data") or {}
        if e.get("type") == "roll":
            summary = ", ".join(f"{r.get('formula')} = {r.get('total')}" for r in detail.get("rolls") or [])
        elif e.get("type") == "chat":
            summary = (detail.get("content") or "")[:120]
        elif e.get("type") == "token-move":
            summary = f"{detail.get('tokenId')} -> ({detail.get('x')},{detail.get('y')})"
        else:
            summary = f"round {detail.get('round')} turn {detail.get('turn')}"
        print(f"{e['seq']:>6}  {e.get('ts','')[:19]}  {e.get('type'):<11} {who}{' / ' + actor if actor else ''}: {summary}")
    if not rows:
        print("(no events)")
    return 0


def token_cmd(clip: bool) -> int:
    """Hand the module's shared token to the user without printing it.

    The token is a secret; a terminal transcript is the wrong place for it. With
    --clipboard it goes straight to the pasteboard, which is one paste into the
    module's "Shared token" setting.
    """
    token = load_token()
    if not token:
        print(f"{TOKEN_KEY} is not set in {ENV_FILE}", file=sys.stderr)
        return 2
    if clip:
        subprocess.run(["pbcopy"], input=token.encode(), check=True)
        print(
            f"copied {TOKEN_KEY} to the clipboard ({len(token)} chars) — "
            "paste it into the module's Shared token setting"
        )
        return 0
    print(f"{TOKEN_KEY} is set ({len(token)} chars). Pass --clipboard to copy it for the module setting.")
    return 0


def stats() -> int:
    rows = iter_events()
    by_type: dict[str, int] = {}
    for e in rows:
        by_type[e.get("type", "?")] = by_type.get(e.get("type", "?"), 0) + 1
    print(f"file:  {EVENTS_FILE}")
    print(f"events: {len(rows)}  " + "  ".join(f"{k}={v}" for k, v in sorted(by_type.items())))
    if rows:
        print(f"last:  {rows[-1].get('ts','')}  seq {rows[-1].get('seq')}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Foundry player-action receiver")
    sub = ap.add_subparsers(dest="cmd")
    sp = sub.add_parser("serve")
    sp.add_argument("--port", type=int, default=DEFAULT_PORT)
    rp = sub.add_parser("read")
    rp.add_argument("--limit", type=int, default=20)
    rp.add_argument("--since", type=int, default=0)
    rp.add_argument("--type", default=None)
    sub.add_parser("stats")
    tp = sub.add_parser("token", help="where the module's shared token lives")
    tp.add_argument("--clipboard", action="store_true", help="copy it to the pasteboard instead of printing")
    args = ap.parse_args()
    if args.cmd == "read":
        return read(args.limit, args.since, args.type)
    if args.cmd == "stats":
        return stats()
    if args.cmd == "token":
        return token_cmd(args.clipboard)
    return serve(getattr(args, "port", DEFAULT_PORT))


if __name__ == "__main__":
    raise SystemExit(main())
