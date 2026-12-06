#!/usr/bin/env python3
"""events.py — the local receiver for player actions from Foundry.

The Foundry module (bridge/ttrpg-gm-bridge) posts what players did; this writes
it down. It is a log, not a state store: Foundry owns state, and every event is
a hint the GM must confirm against the authoritative read before acting on it.

    python3 bridge/events.py serve            # listen on 127.0.0.1:8765
    python3 bridge/events.py read --limit 20  # what players just did
    python3 bridge/events.py stats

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
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
EVENTS_DIR = REPO / "campaigns" / "active"
EVENTS_FILE = EVENTS_DIR / "events.jsonl"
ENV_FILE = Path.home() / ".hermes" / "profiles" / "ttrpg" / ".env"
TOKEN_KEY = "TTRPG_EVENTS_TOKEN"
ROTATE_BYTES = 5 * 1024 * 1024
MAX_BODY = 2 * 1024 * 1024
DEDUPE_MEMORY = 5000
DEFAULT_PORT = 8765

_lock = threading.Lock()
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

    def _reply(self, code: int, payload: dict) -> None:
        body = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(body)))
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
                },
            )
        return self._reply(404, {"ok": False, "error": "not found"})

    def do_POST(self):  # noqa: N802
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
