"""Every bridge tool that derives the repo root from its own location must get the repo root.

Moving a tool between bridge/ subdirectories silently repoints every path built
from that root: when bridge/events.py became bridge/foundry/events.py the events
daemon started writing campaigns/active/events.jsonl under bridge/. Nothing fails
loudly, the daemon just logs the wrong file. This pins the invariant.
"""
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
TOOLS = ["bridge/foundry/events.py", "bridge/foundry/vtt.py"]


def repo_root_seen_by(rel: str) -> Path:
    code = (
        "import importlib.util;"
        f"spec = importlib.util.spec_from_file_location('m', {str(REPO / rel)!r});"
        "m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m);"
        "print(m.REPO)"
    )
    proc = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, proc.stderr[-1000:]
    return Path(proc.stdout.strip()).resolve()


def test_bridge_tools_resolve_the_repo_root():
    for rel in TOOLS:
        assert repo_root_seen_by(rel) == REPO, f"{rel} resolves the repo root as something else"
