#!/usr/bin/env python3
"""Launch CozyVTT MCP bridge with proper environment for Hermes profile."""

import os
import sys
import subprocess
from pathlib import Path

BRIDGE_DIR = Path(__file__).parent
VENV_DIR = BRIDGE_DIR / ".venv"

def ensure_venv():
    """Create venv and install dependencies if needed."""
    if not VENV_DIR.exists():
        print(f"Creating venv at {VENV_DIR}")
        subprocess.run([sys.executable, "-m", "venv", VENV_DIR], check=True)
    
    pip = VENV_DIR / "bin" / "pip"
    print("Installing dependencies...")
    subprocess.run([str(pip), "install", "-e", "."], cwd=BRIDGE_DIR, check=True)

def main():
    # Load environment from profile .env if it exists
    env_file = Path.home() / ".hermes" / "profiles" / "bugbear-rodeo" / ".env"
    if env_file.exists():
        for line in env_file.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, val = line.split("=", 1)
                os.environ[key] = val
    
    # Required env vars (will be set via profile .env)
    required = ["COZYVTT_URL", "COZYVTT_EMAIL", "COZYVTT_PASSWORD", "COZYVTT_CAMPAIGN_ID"]
    missing = [v for v in required if not os.environ.get(v)]
    if missing:
        print(f"Missing required env vars: {missing}")
        print(f"Set them in ~/.hermes/profiles/bugbear-rodeo/.env")
        sys.exit(1)
    
    ensure_venv()
    
    python = VENV_DIR / "bin" / "python"
    os.execv(str(python), [str(python), "-m", "cozyvtt_mcp"])

if __name__ == "__main__":
    main()