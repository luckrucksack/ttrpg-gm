"""The Foundry host job must start the shim, not the app, or a renamed Mac opens no world.

Foundry refuses to open a world when the machine's hostname is not the one the
license was signed for, and this Mac is renamed (MacBookAir, against a license
signed for chriss-air.lan). So com.hermes.foundryvtt has to start
bridge/foundry/foundry-host-shim.mjs, which overrides os.hostname() inside its own
process. A plist pointed back at the app's main.js fails quietly: Foundry starts,
refuses the licence, and the bridge gate reports "getJoinData returned no users"
with nothing in it about the cause. This pins the launcher, and the two keys that
make it come back after a reboot.

The plist has to carry an absolute path: launchd runs no shell and expands
nothing, so the file names the shim under the root this repo lives at. That makes
the prefix a fact about one machine, so the assertion below compares the path
*inside* the repo (its filename and the directories it sits under) and never the
prefix. An earlier version compared the whole path against this checkout, which
passed here and failed on every other checkout.
"""
import plistlib
from pathlib import Path, PurePosixPath

REPO = Path(__file__).resolve().parent.parent
PLIST = REPO / "deploy" / "com.hermes.foundryvtt.plist"
SHIM = REPO / "bridge" / "foundry" / "foundry-host-shim.mjs"
INSTALLER = REPO / "scripts" / "install-foundry-host.sh"

# ('bridge', 'foundry', 'foundry-host-shim.mjs'), whatever root the repo is at.
LAUNCHER_TAIL = SHIM.relative_to(REPO).parts


def job() -> dict:
    with PLIST.open("rb") as fh:
        return plistlib.load(fh)


def test_the_job_starts_the_shim():
    args = job()["ProgramArguments"]
    launcher = PurePosixPath(args[1])
    assert launcher.is_absolute(), (
        f"com.hermes.foundryvtt starts {args[1]!r}, which is not an absolute path; "
        "launchd expands nothing, so the job would not start"
    )
    assert launcher.parts[-len(LAUNCHER_TAIL):] == LAUNCHER_TAIL, (
        f"com.hermes.foundryvtt starts {args[1]}; a renamed Mac then opens no world"
    )


def test_the_shim_still_does_its_one_job():
    body = SHIM.read_text()
    for needed in ("hostname", "license.json", "main.js"):
        assert needed in body, f"the shim no longer mentions {needed}"


def test_the_job_survives_a_reboot():
    keys = job()
    assert keys.get("RunAtLoad") is True, "the job will not start at login"
    assert keys.get("KeepAlive") is True, "the job will not come back if it dies"


def test_the_installer_is_present_and_runnable():
    assert INSTALLER.is_file(), "scripts/install-foundry-host.sh is missing"
    assert INSTALLER.stat().st_mode & 0o111, "scripts/install-foundry-host.sh is not executable"
