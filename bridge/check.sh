#!/usr/bin/env bash
# bridge/check.sh — prove the Foundry MCP bridge actually works end to end.
#
# Checks, in order:
#   1. Foundry VTT answers on its HTTP port
#   2. MCP_FOUNDRY_PASSWORD is present in the profile .env
#   3. foundryvtt-mcp starts, authenticates, and registers tools (the real path)
#
# Exit 0 = the GM Bot will see mcp_foundry_* tools. Anything else = it will not.
#
# Usage: bash bridge/check.sh [--list]
#   --list  also print every registered tool name
#
# Proving Hermes itself resolves the password (as opposed to the credential being valid):
#   hermes --profile ttrpg -z "Call the mcp_foundry_get_health_status tool and print its raw output."
# `hermes --profile ttrpg mcp test foundry` proves only that the server starts and registers its
# tools (it prints "✓ Connected" and 32 tools), because auth happens per tool call. Only the tool
# call proves the ${env:MCP_FOUNDRY_PASSWORD} ref resolved from the profile .env; the "not set
# (check ~/.hermes/.env); keeping the literal placeholder" warning is cosmetic noise from config
# loads outside a profile secret scope.

set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ENV_FILE="${HERMES_PROFILE_ENV:-$HOME/.hermes/profiles/ttrpg/.env}"
FOUNDRY_URL="${FOUNDRY_URL:-http://localhost:30000}"
FOUNDRY_USERNAME="${FOUNDRY_USERNAME:-mcp-api}"
MCP_PACKAGE="${MCP_PACKAGE:-foundryvtt-mcp@1.5.2}"

# Run the vendored patched build when it exists (bash bridge/vendor/setup.sh),
# else fall back to the pinned npm package. MCP_CMD overrides both.
if [ -z "${MCP_CMD:-}" ]; then
  if [ -f "$HERE/vendor/foundryvtt-mcp/dist/index.js" ]; then
    MCP_CMD="node $HERE/vendor/foundryvtt-mcp/dist/index.js"
  else
    MCP_CMD="npx -y $MCP_PACKAGE"
  fi
fi
export MCP_CMD
# pages are uncapped by default; only export a cap if the operator set one
[ -n "${FOUNDRY_JOURNAL_TEXT_LIMIT:-}" ] && export FOUNDRY_JOURNAL_TEXT_LIMIT

# npx lives in a few common places depending on how node was installed.
# Availability only — never reorder: ~/.local/bin is the node the profile
# config pins, so it must stay ahead of /opt/homebrew/bin, whose node keg can
# go stale against a bumped Homebrew library (dyld: libsimdjson).
for d in /usr/local/bin /opt/homebrew/bin "$HOME/.local/bin"; do
  [ -d "$d" ] && PATH="$d:$PATH"
done
export PATH

pass() { printf '  \033[32mPASS\033[0m %s\n' "$1"; }
fail() { printf '  \033[31mFAIL\033[0m %s\n' "$1"; }
info() { printf '       %s\n' "$1"; }

echo "Foundry MCP bridge check"
echo "  url:      $FOUNDRY_URL"
echo "  user:     $FOUNDRY_USERNAME"
echo "  env file: $ENV_FILE"
echo "  server:   $MCP_CMD"
echo

# --- 1. Foundry reachable -----------------------------------------------------
code="$(curl -s -o /dev/null -w '%{http_code}' --max-time 8 "$FOUNDRY_URL/" 2>/dev/null || echo 000)"
if [ "$code" = "000" ]; then
  fail "Foundry not reachable at $FOUNDRY_URL"
  info "start it: launchctl kickstart -k gui/$(id -u)/com.hermes.foundryvtt"
  exit 1
fi
pass "Foundry responds (HTTP $code)"

# --- 2. Secret present --------------------------------------------------------
if [ ! -f "$ENV_FILE" ]; then
  fail "profile .env not found: $ENV_FILE"
  exit 1
fi
if ! grep -q '^MCP_FOUNDRY_PASSWORD=.\+' "$ENV_FILE"; then
  fail "MCP_FOUNDRY_PASSWORD missing or empty in $ENV_FILE"
  info "the MCP server will be launched with a literal \${MCP_FOUNDRY_PASSWORD} and auth will fail"
  exit 1
fi
pass "MCP_FOUNDRY_PASSWORD present"

# --- 2b. Journal text limit set (dossiers must not truncate) -------------------
# Pages are uncapped in the vendored build. A cap is opt-in and reported, not
# required.
if grep -q '^FOUNDRY_JOURNAL_TEXT_LIMIT=.\+' "$ENV_FILE"; then
  pass "operator journal cap set ($(grep '^FOUNDRY_JOURNAL_TEXT_LIMIT=' "$ENV_FILE" | cut -d= -f2))"
else
  pass "journal pages uncapped"
fi

# --- 3. Real launch: does the server register tools? --------------------------
FOUNDRY_URL="$FOUNDRY_URL" \
FOUNDRY_USERNAME="$FOUNDRY_USERNAME" \
ENV_FILE="$ENV_FILE" \
BRIDGE_CWD="$HERE" \
python3 - "$@" <<'PY'
import json, os, re, shlex, subprocess, sys, select, tempfile, time

url = os.environ["FOUNDRY_URL"]
bridge_cwd = os.environ["BRIDGE_CWD"]
user = os.environ["FOUNDRY_USERNAME"]
cmd = shlex.split(os.environ["MCP_CMD"])
env_file = os.environ["ENV_FILE"]
show_list = "--list" in sys.argv

pw = None
with open(env_file) as fh:
    for line in fh:
        m = re.match(r"^MCP_FOUNDRY_PASSWORD=(.*)$", line.rstrip("\n"))
        if m:
            pw = m.group(1).strip().strip('"').strip("'")
if not pw:
    print("  FAIL could not read MCP_FOUNDRY_PASSWORD")
    sys.exit(1)

env = dict(os.environ)
env.update({
    "FOUNDRY_URL": url,
    "FOUNDRY_USERNAME": user,
    "FOUNDRY_PASSWORD": pw,
    "FOUNDRY_WRITE_ENABLED": "true",
})

# The server calls dotenv.config(), which reads .env from its *working
# directory*. A stray .env there (e.g. LOG_LEVEL=INFO) kills it at startup
# with an opaque "Connection closed", so pin cwd to the bridge dir --
# exactly what mcp_servers.foundry does in the profile config.
errlog = tempfile.NamedTemporaryFile("w+", prefix="bridge-check-", suffix=".log", delete=False)
err_path = errlog.name
proc = subprocess.Popen(
    cmd,
    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=errlog,
    text=True, bufsize=1, env=env, cwd=bridge_cwd,
)

def dump_stderr():
    """Print the server's own error output -- the actual reason it died."""
    try:
        errlog.flush()
        with open(err_path) as fh:
            lines = [l.rstrip() for l in fh if l.strip()]
    except OSError:
        lines = []
    if lines:
        print("       --- server stderr (last 8) ---")
        for line in lines[-8:]:
            print(f"       {line}")

def send(obj):
    proc.stdin.write(json.dumps(obj) + "\n")
    proc.stdin.flush()

def read_until(pred, timeout=90):
    """Read newline-delimited JSON-RPC until pred(msg) is true or timeout."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        r, _, _ = select.select([proc.stdout], [], [], 1.0)
        if not r:
            if proc.poll() is not None:
                return None
            continue
        line = proc.stdout.readline()
        if not line:
            return None
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            continue
        if pred(msg):
            return msg
    return None

send({"jsonrpc": "2.0", "id": 1, "method": "initialize",
      "params": {"protocolVersion": "2024-11-05", "capabilities": {},
                 "clientInfo": {"name": "bridge-check", "version": "1.0"}}})
init = read_until(lambda m: m.get("id") == 1)
if not init or "result" not in init:
    print("  FAIL MCP server did not complete the initialize handshake")
    print("       it exits immediately when Foundry is unreachable, the")
    print("       credentials are wrong, or its cwd holds a bad .env")
    launcher = os.path.join(bridge_cwd, "..", "scripts", "install-foundry-host.sh")
    try:
        d = subprocess.run(["bash", launcher, "--check"], capture_output=True,
                           text=True, timeout=60)
        print("  ---- Foundry host job ----")
        print(d.stdout.rstrip())
    except Exception as exc:
        print(f"       could not check the Foundry host job: {exc}")
    proc.kill()
    dump_stderr()
    sys.exit(1)

send({"jsonrpc": "2.0", "method": "notifications/initialized"})
send({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
tl = read_until(lambda m: m.get("id") == 2)
if not tl or "result" not in tl:
    proc.kill()
    print("  FAIL no tool list returned")
    dump_stderr()
    sys.exit(1)

tools = [t["name"] for t in tl["result"].get("tools", [])]
if not tools:
    proc.kill()
    print("  FAIL server started but registered zero tools")
    sys.exit(1)

print(f"  PASS bridge live — {len(tools)} tools registered as mcp_foundry_*")
if show_list:
    for name in sorted(tools):
        print(f"       mcp_foundry_{name}")

# --- 4. Is the bridge module enabled in this world? --------------------------
# A module that is not enabled never runs, and every roll that depends on it
# degrades without saying so. The tool is idempotent: it turns the module on
# when it is off, writes nothing when it is already on, and re-reads the world
# setting either way, so this check both proves and repairs the state.
module_ok = False
module_text = ""
if "ensure_module_enabled" in tools:
    send({"jsonrpc": "2.0", "id": 3, "method": "tools/call",
          "params": {"name": "ensure_module_enabled", "arguments": {}}})
    mc = read_until(lambda m: m.get("id") == 3)
    if mc and "result" in mc:
        module_text = " ".join(
            part.get("text", "") for part in mc["result"].get("content", [])
        ).strip()
        module_ok = "— enabled in this world" in module_text
proc.kill()
if module_ok:
    first = module_text.splitlines()[0].replace("**", "").strip()
    print(f"  PASS module enabled in the world — {first}")
    if "Turned on now" in module_text:
        print("       it was off; it is on now (a reload of open clients picks it up)")
else:
    print("  FAIL the bridge module is NOT enabled in this world")
    print("       skill and stat rolls cannot run through the system without it")
    for line in (module_text or "no response from ensure_module_enabled").splitlines():
        print(f"       {line}")
    sys.exit(1)
PY
status=$?

echo
if [ $status -eq 0 ]; then
  echo "Bridge OK — the GM Bot will see Foundry tools."
else
  echo "Bridge DOWN — the GM Bot will have no mcp_foundry_* tools."
fi
exit $status
