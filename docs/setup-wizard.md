# Interactive setup wizard

`docs/setup-wizard.html` is one web page that walks you through setup and checks
each step against your machine as you go. Open it in a browser:

- macOS: `open docs/setup-wizard.html`
- Linux: `xdg-open docs/setup-wizard.html`
- Windows: `start docs/setup-wizard.html`

It follows the CozyVTT path. If you are setting up Foundry instead, use
[the setup guide](quickstart.md); the wizard's CozyVTT steps do not apply to you.

Each step has a button that runs a real check. Opened straight from disk (a
`file://` address) the page cannot run checks, so it shows you the command to run
by hand. To let the checks run, serve the repo first:

```bash
python3 -m http.server 8000
```

Then open <http://localhost:8000/docs/setup-wizard.html>.
