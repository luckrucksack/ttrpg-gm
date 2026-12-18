# Quick Start — CozyVTT Path (Free VTT)

No Foundry license? Use CozyVTT — free, open-source, self-hosted. ~25 minutes to playing.

---

## Prerequisites

- **Docker & Docker Compose** (Docker Desktop on Mac/Windows)
- **OpenRouter account** with API key (free tier works)
- **Node 18+**, **Python 3.11+**, **Git**
- **Gemini API key** (free at [aistudio.google.com](https://aistudio.google.com))

---

## One-Time Setup

```bash
# 1. Clone both repos
git clone https://github.com/luckrucksack/ttrpg-gm.git ~/ttrpg-gm
git clone https://github.com/CheekyChinchilla/CozyVTT.git ~/CozyVTT

# 2. Configure CozyVTT
cd ~/CozyVTT
cp .env.example .env
# Edit .env and set:
#   DATABASE_PASSWORD=<openssl rand -hex 16>
#   SESSION_SECRET=<openssl rand -hex 32>
#   CORS_ORIGIN=http://localhost:8080
#   HTTP_PORT=8080
#   HTTPS_PORT=8443

# 3. Start CozyVTT
docker compose up -d
```

Wait ~30 seconds, then open **http://localhost:8080** in your browser.

---

## CozyVTT First Run

1. **Setup wizard** → create your admin account (email + password)
2. **Admin → Game Systems** → "Import Game System"
3. Upload `~/ttrpg-gm/templates/cozyvtt/game-systems/delta-green.json`
4. **Create Campaign** → name it, select **Delta Green** as game system
5. Open the campaign, copy the **UUID** from the URL:
   ```
   http://localhost:8080/campaign/<COPY-THIS-UUID>/table
   ```

---

## Configure Hermes

```bash
# Create dedicated profile for CozyVTT play
hermes profile create bugbear-rodeo

# Set your Gemini API key (get it free at https://aistudio.google.com)
hermes -p bugbear-rodeo config set env.GEMINI_API_KEY "YOUR_GEMINI_API_KEY"

# Set CozyVTT connection (replace with your values)
hermes -p bugbear-rodeo config set mcp_servers.cozyvtt.env.COZYVTT_URL "http://localhost:8080"
hermes -p bugbear-rodeo config set mcp_servers.cozyvtt.env.COZYVTT_EMAIL "your-admin@email.com"
hermes -p bugbear-rodeo config set mcp_servers.cozyvtt.env.COZYVTT_PASSWORD "your-cozyvtt-password"
hermes -p bugbear-rodeo config set mcp_servers.cozyvtt.env.COZYVTT_CAMPAIGN_ID "YOUR_CAMPAIGN_UUID"
```

---

## Create Campaign Scaffold

```bash
cd ~/ttrpg-gm
./scripts/sync-skills.sh --profile bugbear-rodeo
./scripts/new-campaign-cozyvtt.sh my-campaign delta-green
./scripts/doctor-cozyvtt.sh my-campaign bugbear-rodeo
```

All checks should PASS.

---

## Start Playing

```bash
hermes -p bugbear-rodeo
```

First thing to say:
> "I'm ready to start. Run the opening scene."

---

## Between Sessions

```bash
# Advance the world clock
python3 -m worldengine tick my-campaign --by 4h --label "Day 1, evening" --append-ledger

# Check world state
python3 -m worldengine status my-campaign --npc-memory --location "Benthic Morgue"

# Health check
./scripts/doctor-cozyvtt.sh my-campaign bugbear-rodeo
```

---

## Getting a Free Gemini API Key

1. Open https://aistudio.google.com/
2. Sign in with Google account
3. Click **"Get API key"** → **"Create API key in new project"**
4. Copy the key (starts with `AIza...`)
5. Paste it in the Hermes config step above

Free tier: ~1,500 requests/day. Plenty for solo play.

---

## Interactive Wizard

Open `docs/setup-wizard.html` in your browser — it walks you through every step with live verification buttons.

---

## Troubleshooting

| Problem | Fix |
|---------|-----|
| CozyVTT not loading | `docker compose logs -f` in `~/CozyVTT` |
| "Game system not found" | Re-import `delta-green.json` in Admin → Game Systems |
| "Campaign UUID invalid" | Copy the full UUID from the campaign URL |
| MCP bridge fails | Check `COZYVTT_URL` is `http://localhost:8080`, not `http://localhost` |
| Doctor fails | Read the FAIL output — it tells you exactly what to fix |

---

## Cost Comparison

| Item | Foundry Path | CozyVTT Path |
|------|--------------|--------------|
| VTT License | $50 one-time | **Free** |
| Game System | Official module ($15–50) | JSON file (free) |
| Hosting | Your machine | Your machine |
| Model API | ~$5/mo | ~$5/mo |
| **Total** | **$50 + modules** | **Free + modules** |

---

## Next Steps

- [Architecture Overview](architecture/overview.md)
- [Campaign Management](ops/campaigns.md)
- [Worldengine CLI Reference](reference/worldengine-cli.md)