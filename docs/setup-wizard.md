# Interactive Setup Wizard

A browser-based step-by-step guide that verifies each step before you continue.

---

## Open the Wizard

**File:** `docs/setup-wizard.html`

Open it directly in your browser:
- **macOS:** `open docs/setup-wizard.html`
- **Linux:** `xdg-open docs/setup-wizard.html`
- **Windows:** `start docs/setup-wizard.html`

Or drag the file onto any browser window.

---

## What It Does

The wizard walks you through 9 steps:

| Step | What Happens | Verification |
|------|--------------|--------------|
| 0 | Check prerequisites (Git, Docker, Node, Python) | Runs version commands |
| 1 | Get free Gemini API key | Links to Google AI Studio |
| 2 | Install Hermes Agent | Runs install script, checks `hermes --version` |
| 3 | Start CozyVTT | Clones repo, generates `.env`, runs `docker compose up -d`, polls `/health` |
| 4 | Import Delta Green game system | Manual step in CozyVTT Admin |
| 5 | Create campaign in CozyVTT | Manual step, copy UUID |
| 6 | Configure Hermes profile | Runs `hermes config set` commands |
| 7 | Create campaign scaffold | Runs `new-campaign-cozyvtt.sh` |
| 8 | Run doctor check | Runs `doctor-cozyvtt.sh`, all checks must PASS |
| 9 | Start playing | Launches `hermes -p bugbear-rodeo` |

Each step has a **Verify** button that runs a real check against your system. You can't advance until the check passes (or you manually mark it done).

---

## Why Use It

- **No missed steps** — every prerequisite is checked
- **Live feedback** — sees your actual system, not assumptions
- **Copy-paste commands** — exact commands for your platform
- **Works offline** — single HTML file, no server needed
- **Mobile-friendly** — read on phone while typing at computer

---

## For the Foundry Path

The wizard defaults to the CozyVTT (free) path. For Foundry VTT:

1. Skip steps 3–5 (CozyVTT setup)
2. In step 6, use the Foundry profile config:
   ```bash
   hermes profile create ttrpg
   ./scripts/install.sh --profile ttrpg
   ```
3. Step 7 uses `new-campaign.sh` instead
4. Step 8 uses `doctor.sh` instead

---

## Technical Notes

- The wizard uses `fetch()` to a local API endpoint for verification commands
- If running purely as a file:// URL, verification buttons show the command to run manually
- For full auto-verification, serve via `python3 -m http.server 8000` in the repo root
- All commands are macOS/Linux/WSL compatible

---

## Source

The wizard is generated from the repo's setup scripts. To regenerate:

```bash
# (Not yet automated — edit docs/setup-wizard.html directly)
```

---

## Next Steps

After the wizard completes, you're at the GM prompt. Say:

> "I'm ready to start. Run the opening scene."

Then play. The GM narrates, you respond, the game begins.