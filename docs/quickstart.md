# Set up the AI game master

Two parts. First you install the engine on your computer, then you connect it to
your table. After that you can play.

Foundry VTT and CozyVTT each have their own four or five steps. Pick one and
follow it to the end. You do not need to read the other.

Things you need before you start:

- Hermes Agent installed, and able to answer a message.
- Node 18 or newer.
- An OpenRouter account. The key goes into the setup below.
- An adventure you own.

---

## Foundry VTT

### 1. Get the repo

```bash
git clone https://github.com/luckrucksack/ttrpg-gm.git
cd ttrpg-gm
```

### 2. Create the bridge user in Foundry

The AI reads Foundry through a user account you make for it. Do this before the
next step, because the installer will ask for the password.

1. Open Foundry in a browser and launch your world.
2. **Configuration → User Management → Create User**.
3. Name it `mcp-api`, set the role to **Assistant GM**, and give it a strong
   password.

Assistant GM is the right role. It can read the world and change the things a
game needs, but it cannot touch your settings.

### 3. Run the installer

```bash
scripts/install.sh --profile ttrpg
```

It asks for the password you just set, then sets everything up and finishes with
a health check. Nothing it writes goes into the repository. Your key and the
password land in the profile's private settings file.

The installer does not make a campaign. That comes in step 5, once you have an
adventure.

### 4. Install your adventure in Foundry

1. Buy the module on the Foundry site or from the publisher, and redeem any
   content key under **Purchased Content**.
2. **Foundry Setup → Add-on Modules → Install**, filter by Premium Content,
   install it.
3. Launch the world and enable the module under **Manage Modules**.
4. Open the module's journal and check that the pages have readable text. That
   text is what the game master reads.

### 5. Make a campaign

One campaign per adventure:

```bash
scripts/new-campaign.sh my-campaign
```

This copies a starting folder into `campaigns/my-campaign/`. Fill it in before
the first scene; the game master will tell you what it still needs.

### 6. Start playing

```bash
hermes -p ttrpg
```

Send this as your first message:

> Read `docs/ops/session-start.md` in the repo, then run the pre-game protocol for
> campaigns/my-campaign. Tell me what you need from me before the first scene.

It reads its rules, inspects the module, and asks for anything missing instead of
making it up. Once it says it is ready, tell it to run the opening scene.

### 7. Check it any time

```bash
scripts/doctor.sh --profile ttrpg --campaign my-campaign
```

Every line should say PASS. If the bridge line fails, the bridge user or its
password is wrong, or Foundry is not running.

---

## CozyVTT (free)

### 1. Get the repo and install

```bash
git clone https://github.com/luckrucksack/ttrpg-gm.git
cd ttrpg-gm
scripts/install-cozyvtt.sh
```

This installs CozyVTT (Docker), starts it, and creates the game master's Hermes
profile. The first run pulls the container images, so give it a few minutes. When
it finishes it prints the next steps, which are the rest of this page.

You need Docker installed first. If you do not have it, install Docker Desktop.

### 2. Set up CozyVTT in the browser

1. Open <http://localhost:8080>.
2. Complete the setup wizard and create your admin account. Remember the email
   and password; the AI uses them too.
3. **Admin → Game Systems → Import**, and upload
   `templates/cozyvtt/game-systems/delta-green.json` from the repo. Use the full
   path the installer printed.
4. Create a campaign, open it, and copy the UUID out of the address bar. It looks
   like `http://localhost:8080/campaign/<UUID>/table`.

### 3. Point Hermes at it

Replace the placeholders with your own key, your CozyVTT login, and the UUID:

```bash
hermes -p bugbear-rodeo config set env.OPENROUTER_API_KEY "YOUR_KEY"
hermes -p bugbear-rodeo config set mcp_servers.cozyvtt.env.COZYVTT_URL "http://localhost:8080"
hermes -p bugbear-rodeo config set mcp_servers.cozyvtt.env.COZYVTT_EMAIL "your@email.com"
hermes -p bugbear-rodeo config set mcp_servers.cozyvtt.env.COZYVTT_PASSWORD "your-password"
hermes -p bugbear-rodeo config set mcp_servers.cozyvtt.env.COZYVTT_CAMPAIGN_ID "YOUR_UUID"
```

An OpenRouter key is free to get at <https://openrouter.ai/keys>. The model runs
there.

### 4. Make a campaign and check it

```bash
./scripts/sync-skills.sh --profile bugbear-rodeo
./scripts/new-campaign-cozyvtt.sh my-campaign delta-green
./scripts/doctor-cozyvtt.sh my-campaign bugbear-rodeo
```

Every line of the doctor should say PASS.

### 5. Start playing

```bash
hermes -p bugbear-rodeo
```

Send this as your first message:

> Read `docs/ops/session-start.md` in the repo, then run the pre-game protocol for
> campaigns/my-campaign. Tell me what you need from me before the first scene.

---

## When something goes wrong

- **The bridge check fails with "no tools".** The `mcp-api` user does not exist,
  its password is wrong, or Foundry is not running. Fix the user first, then run
  `bash bridge/check.sh`.
- **The game master answers like a plain assistant.** Its rules did not load. Run
  `hermes -p ttrpg skills list` and look for `ttrpg-` entries, then re-run the
  installer.
- **A model or login error.** Add your OpenRouter key to the profile with the
  `config set` line above.
- **The module has no readable text.** Some modules ship as pictures only, or as
  a PDF. Those need the [adventure pipeline](adventure-pipeline.md) first.

More in [troubleshooting](reference/troubleshooting.md).
