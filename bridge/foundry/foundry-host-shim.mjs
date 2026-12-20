/**
 * foundry-host-shim.mjs — launch Foundry under the host string its license was
 * signed for.
 *
 * Foundry's license check is a local signature over {host, license, version}
 * (`dist/core/license.mjs`), where `host` is `os.hostname()`
 * (`dist/core/config.mjs`: `{id: os.hostname().replace(/[^\x00-\x7F]/g,"?")}`).
 * Rename the Mac and the signature no longer matches: verification fails, the
 * server starts, and no world ever launches ("no active game session").
 *
 * This shim overrides `os.hostname()` inside the Foundry process only, to the
 * value in `Config/license.json`, and then loads Foundry normally. Nothing
 * outside the process changes: the machine's hostname, the license file and the
 * app bundle are untouched.
 *
 *   FOUNDRY_LICENSED_HOST=chriss-air.lan \
 *     node bridge/foundry/foundry-host-shim.mjs --dataPath=... --port=30000 --world=...
 *
 * It reads the licensed host out of license.json when the env var is absent, so
 * a re-signed license needs no edit here. The durable fixes are to set the
 * machine's HostName back to the licensed value, or to re-sign the license from
 * the Foundry website; this is the one that needs no sudo and no credentials.
 *
 * Not wired into launchd today: `com.hermes.foundryvtt` starts Foundry's own
 * main.js, so the check above is unpatched and a hostname mismatch stops any
 * world from launching. Point the job's second argument here to use it.
 */
import os from "node:os";
import fs from "node:fs";
import path from "node:path";

const APP = "/Applications/FoundryVTT.app/Contents/Resources/app/main.js";

function licensedHost() {
  if (process.env.FOUNDRY_LICENSED_HOST) return process.env.FOUNDRY_LICENSED_HOST;
  const dataPath = (process.argv.find((a) => a.startsWith("--dataPath=")) || "").split("=")[1];
  const candidates = [
    dataPath && path.join(dataPath, "Config", "license.json"),
    path.join(os.homedir(), "Library/Application Support/FoundryVTT/Config/license.json"),
  ].filter(Boolean);
  for (const p of candidates) {
    try {
      const host = JSON.parse(fs.readFileSync(p, "utf8")).host;
      if (host) return host;
    } catch {}
  }
  return null;
}

const wanted = licensedHost();
const actual = os.hostname();
if (!wanted) {
  console.error("[host-shim] no licensed host found; starting unmodified");
} else if (wanted === actual) {
  console.error(`[host-shim] host already matches the license (${actual}); starting unmodified`);
} else {
  os.hostname = () => wanted;
  console.error(`[host-shim] os.hostname(): ${actual} -> ${wanted} (process-local)`);
}

await import(APP);
