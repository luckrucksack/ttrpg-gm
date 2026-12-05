# Quick start

The path from a clean Hermes install to a GM that runs a published adventure in
Foundry. About fifteen minutes, most of it waiting on installs.

## Before you start

- Hermes Agent installed and able to complete a turn.
- Foundry VTT running, with a world created and the game system installed.
- Node 18 or newer on the PATH. Foundry's bridge is a Node program.
- A model provider key. OpenRouter is the default.
- A published adventure you own, ideally as a Foundry module. Buying the module
  is what makes the text readable to the GM.

## Step 1: clone and install

```bash
git clone https://github.com/luckrucksack/ttrpg-gm.git
cd ttrpg-gm
scripts/install.sh --profile ttrpg --campaign my-campaign
```

What it asks for:

- The Foundry bridge password. That is the password of the `mcp-api` user you
  create in step 2, not your Foundry account password. It goes into the profile
  `.env`, never into the repository.

What it does:

1. Creates the Hermes profile if it does not exist.
2. Installs eleven skills: eight doctrine files plus three runtime skills.
3. Sets the profile's model and provider.
4. Writes the bridge settings and the journal text limit.
5. Seeds `campaigns/my-campaign/` from `templates/campaign/`.
6. Runs `scripts/doctor.sh` and prints the result.

Useful options: `--foundry-url`, `--foundry-user`, `--model`, `--provider`,
`--skip-model`, `--skip-bridge-build`, `--skip-doctor`, `--non-interactive`.
In non-interactive mode, set `MCP_FOUNDRY_PASSWORD` and optionally
`OPENROUTER_API_KEY` in the environment.

## Step 2: create the Foundry bridge user

1. Open Foundry in a browser and launch your world.
2. Configuration, User Management, Create User.
3. Name it `mcp-api`, role Assistant GM, set a strong password.
4. Use that password when the installer asks.

The bridge needs Assistant GM, not Gamemaster, so it can read the world but not
change settings.

## Step 3: install your adventure

1. Buy the module on Foundry or from the publisher and redeem any content key on
   the Foundry site, under Purchased Content.
2. Foundry Setup, Add-on Modules, Install, filter Premium Content, install it.
3. Launch the world and enable the module in Manage Modules.
4. Confirm the module added a journal with readable pages. That journal is what
   the GM reads. See `docs/adventure-support.md`.

## Step 4: start the GM

```bash
hermes -p ttrpg
```

First message to send:

> Read `START-HERE.md` in the repo, then run the pre-game protocol for
> campaigns/my-campaign. Tell me what you need from me before the first scene.

The GM should read the doctrine, inspect the module, and ask for the missing
prep rather than inventing it.

## Step 5: verify

```bash
scripts/doctor.sh --profile ttrpg --campaign my-campaign
```

Every line should say PASS. The two that matter most are the bridge check
(thirty-odd tools registered) and the campaign scaffold.

## Troubleshooting

**The bridge check fails with "no tools".** The `mcp-api` user does not exist,
the password is wrong, or Foundry is not running. Check the user first, then
rerun `bash bridge/check.sh`.

**Foundry responds, but the GM cannot read journals.** Journals are truncated
to 500 characters unless `FOUNDRY_JOURNAL_TEXT_LIMIT` is set. The installer
sets it to 20000. Confirm it is in the profile `.env`.

**The GM answers like a generic assistant.** The doctrine skills did not load.
Check `hermes -p ttrpg skills list` for `ttrpg-*` entries and re-run
`scripts/install.sh`.

**No model, or an authentication error.** Run `hermes -p ttrpg setup` and add
the provider key, or add `OPENROUTER_API_KEY` to the profile `.env`.

**The module has no readable text.** Some modules are image-only or carry the
text only in a PDF. The GM cannot read those without the ingestion pipeline;
see `docs/adventure-support.md` for the fallback.
