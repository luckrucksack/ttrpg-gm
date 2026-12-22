#!/usr/bin/env python3
"""Call tools on the foundryvtt-mcp stdio server directly.

Why: a session (WebUI especially) can have ZERO mcp_foundry_* tools even though
the bridge is healthy - the serving backend kept a stale MCP registration. This
script speaks the same JSON-RPC to the same server the GM uses, so reads and
writes work from a plain shell.

This is the only copy. The GM's skill points here; do not vendor a second one.

Usage:
  python3 bridge/foundry/foundry-call.py list
  python3 bridge/foundry/foundry-call.py search_journals '{"query": "Billy Ray"}'
  python3 bridge/foundry/foundry-call.py --file calls.json   # [{"tool": ..., "args": {...}}, ...]

Env overrides: HERMES_PROFILE (which profile .env to read; default ttrpg),
HERMES_PROFILE_ENV (the .env itself), MCP_CMD (full server command,
shlex-split), MCP_PACKAGE (npm fallback), FOUNDRY_URL, FOUNDRY_USERNAME,
BRIDGE_CWD (default ~/ttrpg_gm/bridge), FOUNDRY_JOURNAL_TEXT_LIMIT (optional
page text cap; unset means no cap).

By default it runs the VENDORED PATCHED build at
~/ttrpg_gm/bridge/vendor/foundryvtt-mcp (built by bridge/vendor/setup.sh) when
present — the stock npm package truncates every journal page to 500 chars.

Why cwd matters: the server calls dotenv.config(), which reads .env from its
WORKING DIRECTORY - a stray .env there (e.g. LOG_LEVEL=INFO) kills startup with
an opaque "Connection closed". Always pin it to the bridge dir.
"""
import json
import os
import re
import select
import shlex
import subprocess
import sys
import tempfile
import time

ENV_FILE = os.environ.get(
    "HERMES_PROFILE_ENV",
    os.path.expanduser(
        "~/.hermes/profiles/%s/.env" % os.environ.get("HERMES_PROFILE", "ttrpg")
    ),
)
BRIDGE_CWD = os.environ.get("BRIDGE_CWD", os.path.expanduser("~/ttrpg_gm/bridge"))
# Prefer the vendored PATCHED build (bridge/vendor/setup.sh). It raises the
# get_journal page-text limit; the stock npm package truncates pages at 500 chars.
VENDORED = os.path.expanduser("~/ttrpg_gm/bridge/vendor/foundryvtt-mcp/dist/index.js")
if os.environ.get("MCP_CMD"):
    CMD = shlex.split(os.environ["MCP_CMD"])
elif os.path.exists(VENDORED):
    CMD = ["node", VENDORED]
else:
    CMD = ["npx", "-y", os.environ.get("MCP_PACKAGE", "foundryvtt-mcp@1.5.2")]
# full page text by default (the patch reads this; stock builds ignore it)
JOURNAL_LIMIT = os.environ.get("FOUNDRY_JOURNAL_TEXT_LIMIT", "")


def password() -> str:
    for line in open(ENV_FILE):
        m = re.match(r"^\s*(?:export\s+)?MCP_FOUNDRY_PASSWORD\s*=\s*(.*)$", line)
        if m:
            return m.group(1).strip().strip('"').strip("'")
    sys.exit("no MCP_FOUNDRY_PASSWORD in %s" % ENV_FILE)


class Bridge:
    def __init__(self):
        env = dict(os.environ)
        env.update({
            "FOUNDRY_URL": os.environ.get("FOUNDRY_URL", "http://localhost:30000"),
            "FOUNDRY_USERNAME": os.environ.get("FOUNDRY_USERNAME", "mcp-api"),
            "FOUNDRY_PASSWORD": password(),
            "FOUNDRY_WRITE_ENABLED": "true",
            **({"FOUNDRY_JOURNAL_TEXT_LIMIT": JOURNAL_LIMIT} if JOURNAL_LIMIT else {}),
        })
        self.errlog = tempfile.NamedTemporaryFile("w+", prefix="foundry-call-", suffix=".log", delete=False)
        self.p = subprocess.Popen(CMD, stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=self.errlog,
                                  text=True, bufsize=1, env=env, cwd=BRIDGE_CWD)
        self.next_id = 1
        self._call("initialize", {"protocolVersion": "2024-11-05", "capabilities": {},
                                  "clientInfo": {"name": "foundry-call", "version": "1.0"}}, raw=True)
        self.send({"jsonrpc": "2.0", "method": "notifications/initialized"})

    def send(self, obj) -> None:
        self.p.stdin.write(json.dumps(obj) + "\n")
        self.p.stdin.flush()

    def read_until(self, pred, timeout=300):
        deadline = time.time() + timeout
        noise = 0
        found = None
        while time.time() < deadline:
            r, _, _ = select.select([self.p.stdout], [], [], 1.0)
            if not r:
                if self.p.poll() is not None:
                    break
                continue
            line = self.p.stdout.readline()
            if not line:
                break
            line = line.strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except json.JSONDecodeError:
                noise += 1
                continue
            if pred(msg):
                found = msg
                break
        if noise:
            print("foundry-call: %d line(s) from the bridge were not JSON — stdout is the "
                  "protocol channel, so the bridge is writing somewhere it should not"
                  % noise, file=sys.stderr)
        return found

    def _call(self, method: str, params: dict, raw: bool = False):
        i = self.next_id
        self.next_id += 1
        self.send({"jsonrpc": "2.0", "id": i, "method": method if raw else "tools/call",
                   "params": params})
        res = self.read_until(lambda m: m.get("id") == i)
        if not res or "result" not in res:
            self.errlog.flush()
            sys.exit("call failed: %s\n--- server stderr ---\n%s" %
                     (method, open(self.errlog.name).read()[-1500:]))
        return res["result"]

    def call(self, name: str, args: dict) -> str:
        out = self._call("tools/call", {"name": name, "arguments": args})
        if isinstance(out, dict) and "content" in out:
            return "\n".join(c.get("text", "") for c in out["content"])
        return json.dumps(out)


def main() -> int:
    argv = sys.argv[1:]
    if not argv:
        sys.exit(__doc__)
    bridge = Bridge()
    try:
        if argv[0] == "list":
            tools = bridge._call("tools/list", {}, raw=True)["tools"]
            for t in tools:
                props = ", ".join(t.get("inputSchema", {}).get("properties", {}).keys())
                print("%-28s %s" % (t["name"], props))
            return 0
        if argv[0] == "--file":
            calls = json.load(open(argv[1]))
        else:
            calls = [{"tool": argv[0], "args": json.loads(argv[1]) if len(argv) > 1 else {}}]
        for c in calls:
            label = c.get("args", {}).pop("_label", c["tool"])
            print("=== %s ===" % label)
            print(bridge.call(c["tool"], c.get("args", {})))
        return 0
    finally:
        bridge.p.kill()


if __name__ == "__main__":
    raise SystemExit(main())
