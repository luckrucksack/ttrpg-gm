"""The Foundry host job must start the shim, not the app, or a renamed Mac opens no world.

Foundry refuses to open a world when the machine's hostname is not the one the
license was signed for, and this Mac is renamed (MacBookAir, against a license
signed for chriss-air.lan). So com.hermes.foundryvtt has to start
bridge/foundry/foundry-host-shim.mjs, which overrides os.hostname() inside its own
process. A plist pointed back at the app's main.js fails quietly: Foundry starts,
refuses the licence, and the bridge gate reports "getJoinData returned no users"
with nothing in it about the cause. This pins the launcher, and the two keys that
make it come back after a reboot.
"""
import plistlib
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
PLIST = REPO / "deploy" / "com.hermes.foundryvtt.plist"
SHIM = REPO / "bridge" / "foundry" / "foundry-host-shim.mjs"
INSTALLER = REPO / "scripts" / "install-foundry-host.sh"


def job() -> dict:
    with PLIST.open("rb") as fh:
        return plistlib.load(fh)


def test_the_job_starts_the_shim():
    args = job()["ProgramArguments"]
    assert Path(args[1]).resolve() == SHIM.resolve(), (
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
