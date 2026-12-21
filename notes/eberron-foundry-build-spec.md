# Eberron Open-World — Foundry VTT v14 Build Spec

**Status:** research + build spec (not built). Target: self-hosted Foundry VTT v14, `dnd5e`
system, D&D 2024 rules, Eberron. One GM, no budget, disk-tight, mixed local + remote (Tailscale)
players including iPhone/iPad.

**Method note:** every module named below was confirmed on `foundryvtt.com/packages/...`, its
GitHub/GitLab repo, or Foundry's own docs. Where a maintenance status or capability could not be
confirmed, it is marked **UNVERIFIED**. Paid products appear only as *craft references* — never as
build requirements. No purchased 5e Eberron adventure exists or is required.

---

## a. ANATOMY OF A STORE-QUALITY MODULE

Craft standard per document type, with the source each standard is verified against. Premium D&D
references used only to read the craft bar: *Tomb of Annihilation* (paid, $29.99), *Phandelver and
Below* (paid, $29.99), and the third-party *Rise of the Drow* (paid) — all on `foundryvtt.com`.

### Scenes (the biggest differentiator)
Premium counts: *Tomb of Annihilation* ships **42 scenes**; *Phandelver* **38**; *Rise of the Drow*
**79**. (src: foundryvtt.com/packages/dnd-tomb-annihilation, dnd-phandelver-below, rise-of-the-drow)

- **Walls.** Foundry's own style guide is explicit: use **long wall segments, not many small ones**;
  do **not** wall every tree/rock/post — over-walling "will negatively impact the way players
  experience the map" and degrades performance; prefer long segments that roughly follow the art.
  (src: foundryvtt.com/article/content-creation-guide)
- **Grid.** Minimum **50 px**, ideal **100 px+**; bigger grids give finer wall snap precision —
  **50px = 1/4, 100px = 1/8, 200px = 1/16** of a square. (src: foundryvtt.com/article/walls,
  /article/scenes)
- **Doors + terrain walls.** Real doors (not gaps) and *terrain walls* for see-through blockers
  (statues, pillars, building exteriors). (src: foundryvtt.com/article/walls)
- **Lighting.** Ambient darkness + placed light sources (torch/brazier), Global Illumination OFF
  for interiors, purposeful color/intensity — not a flood. (src: foundryvtt.com/article/tutorial-two)
- **Fog of war + vision** enabled per scene; **v14 adds per-scene Fog exploration modes: Disabled /
  Individual / Shared**, where Shared reveals to the whole party (ideal for region maps/hexcrawl).
  (src: foundryvtt.com/releases/14.353, 14.359)
- **v14 Scene Levels** — multiple stacked images/elevations in one scene; use for multi-floor
  buildings/exteriors rather than splitting into separate scenes. (src: foundryvtt.com/releases/14.359)
- **Texture budget.** Premium modules use textures **up to 8192 px**, and *Phandelver* states players
  must have GPU Max Texture Size ≥ 8192. That is a real device constraint — see (d). (src:
  foundryvtt.com/packages/dnd-phandelver-below)

### Tiles
Used as layered map art (roofs, secrets, props, animated scenery). Craft standard: tiles for
revealable/animatable *overlays*, not as a substitute for the background; a lazy scene is a flat
background with tokens and nothing to interact with. (src: foundryvtt.com/article/scenes)

### Journals (organisation is the craft)
Premium counts: *Tomb of Annihilation* **79 entries / 864 pages**; *Phandelver* **56 / 550**;
*Rise of the Drow* **716 journals, "organized by chapter, and linked with previous, next, and
chapter navigation"**. (src: the three package pages above)

- Craft standard: **chapter folders + prev/next + chapter-nav links + tooltips (`@UUID` links)**,
  player-shareable pages, no wall-of-text dumps. Lazy = one giant journal or a pile of unlinked pages.
- Premium modules also ship a **custom journal sheet** styled to match the book. (src: same pages)

### Handouts
Player-facing, shareable assets: art, letters, maps, NPC portraits, puzzle pieces. *Tomb of
Annihilation*: **190+ handouts**; *Phandelver*: **159 portraits + 73 environmental/narrative art
pieces**. Craft = several handouts per key scene, delivered in-fiction. (src: same pages)

### Actors
Craft standard: **full statblocks, configured actions, special features, active effects**, and
**group actors for running random encounters** (*Tomb of Annihilation* ships 306 actors incl. group
actors; *Rise of the Drow* 381 actors incl. traps/plants). Lazy = bare statblocks with no actions.
(src: same pages)

### Roll Tables
Craft standard: **tables that output documents, not just text** — *Rise of the Drow* ships "random
encounter tables **linked to creature actors**"; *Tomb of Annihilation* 35 tables; *Phandelver* 13.
(src: same pages)

### Playlists / audio
Region- and mood-scoped ambient + combat **playlists** and **local sound sources**; premium uses a
composer (Michael Ghelfi Studios). Craft = atmosphere that changes with the scene; lazy = none, or
one track on a loop. Note: audio **streams from the host** — a bandwidth cost for remote players.
(src: foundryvtt.com/packages/pf2e-pfs06-year-of-immortal-influence)

### Macros
Craft standard: macros that **automate iconic moments and are linked from journal entries** —
*Phandelver* automates the Forge of Spells and the Labyrinth of Eyes; *Rise of the Drow* links 4
custom macros from journals. (src: dnd-phandelver-below, rise-of-the-drow)

### Compendium packs
Content is shipped in **module compendium packs** (one document type per pack — Actors, Items,
Journals, Scenes, Roll Tables, Macros, Playlists; the exception is the Adventure) so it is **not
loaded until needed**, reducing join-time load. (src: foundryvtt.com/article/compendium)

### The dnd5e Adventure document
The **Adventure** document bundles Actors/Items/Scenes/Roll Tables/Journal Entries/Cards/Playlists
with folder structure and working links preserved, distributed in a module pack and imported via
**Import Adventure**. In **v14** a module can register a **Quick Start Adventure** that appears on
the **World Creation screen**, so the GM initialises the world straight from the module.
(src: foundryvtt.com/article/adventure, /releases/14.353)

### Free content already in the system (very important)
The **dnd5e system integrates the full SRD 5.2** (the permissively-licensed 2024 subset: monsters,
items, spells, class options) inside the system's own compendium packs — usable in Foundry by any
creator for free. dnd5e **6.1.2** is the current v14 build (Foundry 14.367+). (src:
foundryvtt.com/packages/dnd5e, github.com/foundryvtt/dnd5e releases/tag/release-5.0.0,
.../wiki/Compendium-Browser)

---

## b. WHAT AN OPEN WORLD NEEDS THAT A LINEAR ADVENTURE DOES NOT

| Need | How it is represented as Foundry documents |
|---|---|
| **Regional map** | One **Scene** with a hex or square grid, Fog-of-war mode = **Shared** (v14). Reveal by hand with a free hex module (World Explorer / Wayfinder's Atlas) or by native fog. Scene is the always-available spatial truth. |
| **Travel & exploration** | Grid distance × speed drives time; a **travel macro** + **Simple Calendar** to advance the clock; a per-terrain **Roll Table** for the encounter check on entering a hex. Premium automation (**Hexplorer**, Ripper93) does travel-time + encounter + journal in one — it is **paid**; the free path is World Explorer/Wayfinder's Atlas + Simple Calendar + a macro. |
| **Faction tracking** | One **Journal** per faction (goal, next move, resources, GM-only secrets) **plus** one **progress clock** per faction (Clocks module) rendered in the UI. A **"Faction Turn" macro** ticks clocks and posts a chat summary. |
| **Clocks / countdowns** | Clocks module: persistent **Actor-variant clocks** that survive scenes, for faction plans and the campaign's long timers (the Mourning, Prophecy threads). |
| **Encounter tables** | **Roll Tables** organised by region and terrain (road, wilderness, urban, ruins, rail, sea/air), results **linked to Actor** documents (drag a statblock in as a result). |
| **Rumour tables** | A **Roll Table** whose results are **journal links** to hooks, not prose — so a rumour produces a clickable lead. |
| **Downtime** | **Journals** (one per activity) + a **Roll Table** of complications + a **clock** for progress; per-character tracking via a clock or the actor sheet. A dedicated free module exists ("Downtime 5e") but its v14 status is **UNVERIFIED** — do not depend on it. |
| **Gazetteer players can always read** | A **player-visible Journal folder** (Observer/Owner permission), pinned from the region scene (map pins via Wayfinder's Atlas info windows or Augur: Nexus sites) so the world is browsable inside Foundry without the GM. |
| **Discoverable world state** | Wayfinder's Atlas **four states per marker** (unknown / rumor / known / visited) map exactly onto open-world "what do the players know" bookkeeping. |

---

## c. FREE MODULES WORTH INSTALLING (ten, judged harshly)

All free / open-source. "Maintenance" = last release as observed during this research (Dec 2026).

| # | Module id | What it changes | Maintenance | Verdict |
|---|---|---|---|---|
| 1 | **foundryvtt-simple-calendar** | Global time/calendar engine; **ships a built-in Eberron preset (Zarantyr 1, 998 YK, with preset holidays)**; advances world time, drives events. | MIT. Repo active-ish but ~145 open issues; core is V12-era (2.4.18). A community fork **Simple Calendar Reborn** (Fireblight-Studios) exists. | **NEEDED.** Nothing else free gives an Eberron calendar off the shelf. Watch for the Reborn fork if core stalls. |
| 2 | **world-explorer** | Manual hexcrawl fog: colour/image layer over the background; GM removes tiles to reveal as players scout/map. | Free, MIT (CarlosFdez); v14, 2.2.2, updated weeks ago. | **NEEDED** if you hexcrawl. Mature and boring — the safe choice. |
| 3 | **augur-nexus** | Turns separate maps into a connected, browsable world: Sites on a map link to scenes; a Nexus sidebar shows the hierarchy; per-site player-safe visibility. | Free (Augur Studios); v14, 1.5.14. | **NEEDED-ish** for an open world — it is the "world map that links to everything". |
| 4 | **clocks** | Blades-in-the-Dark style progress clocks; tile clocks (scene) and **actor clocks (persistent)**. | Free, MIT (troygoode/fvtt-clocks); small repo. | **NEEDED** for faction clocks. |
| 5 | **touch-vtt** | Touch support: pinch/pan, drag tokens, long-press for right-click, on-screen tools — for an in-room touchscreen and for tablets. | Free (Oromis); recommends libWrapper. | **NEEDED** given iPhone/iPad + in-room table. Without it the touch table is unusable. |
| 6 | **wayfinders-atlas** | Markers + cloud-fog reveal, four discovery states (unknown/rumor/known/visited), player pins, region/route labels; reveal as the party travels. | Free; but **young and single-author, v0.7.x (repo created Nov 2026), AI-assisted** — treat as unproven. | **NICE.** Does discovery bookkeeping no other free module does. Do **not** make it load-bearing; keep World Explorer as the fallback. |
| 7 | **quick-insert** | Universal Ctrl+Space search/insert across world + compendiums; roll tables, macros, scenes, chat commands. | Free (Sunspots, GitLab); v14 verified, 3.8.0. | **NICE.** Pure GM QoL; a big sandbox world is painful without a global search. |
| 8 | **better-rolltables** | Extends roll tables: reordering, weight normalisation, loot/harvest/story sheets, nested tables, outputs items/actors. **Requires item-piles.** | MIT; author states **"under maintenance, no new features"**, bug-fixes only; v14 (14.0.x). | **NICE, not needed.** Core roll tables do encounters/rumours already; install only if you build lots of loot/story tables. |
| 9 | **item-piles** (+ **itempilesdnd5e**) | Canvas item piles, containers/chests, merchants, player-to-player trading, loot splitting. Deps: socketlib, libwrapper. | Free (Wasp/fantasycalendar); v14, 3.4.0, updated days ago; 5e bridge 1.2.0. | **NICE.** Only pull in if you want physical loot/merchants (or as better-rolltables' dependency). |
| 10 | **monks-active-tiles** | Tile/region triggers: teleport, doors, messages, sounds, on token entry. | Free (ironmonk); updated for v14. | **NICE.** Good for interactive location setpieces; skippable. |

**Runner-ups deliberately rejected (judged harshly):**
- **polyglot** (MIT, v14) — nice Eberron flavour for its many languages, but pure chat-scramble; not worth a slot.
- **pin-cushion** — original archived; community fork maintained but v12-era id; Wayfinder's Atlas/Nexus already cover map pins.
- **forien-quest-log** — solid, but **has no native v14 release** (v13 = 0.9.*; community ports exist) — do not depend on it on v14.
- **dice-so-nice, FXMaster, etc.** — cosmetic; skip on a disk-tight machine.
- **Hexplorer (Ripper93)** — the best hexcrawl automation, but it is a **paid** Patreon module; **not** a requirement.

**"Is there a free module for X?" honest answers:**
- **Free Eberron adventure/setting module: NO.** There is no free 5e Eberron module on the store; the only official one (*Eberron: Forge of the Artificer*) and any adventures are paid. The GM builds this from the 3.5e ECS lore + SRD 5.2.
- **Free automated hexcrawl travel-time: partially.** Free modules reveal fog and track discovery; the *time+encounter+journal* pipeline is either hand-rolled (macro + Simple Calendar) or paid (Hexplorer).

---

## d. LOCAL PLUS REMOTE PLAY (one self-hosted Foundry, mixed table)

**The model.** Foundry has one **host** and several **clients**; the host need not be the GM. Only
the host needs a licence. A **self-hosted** instance runs on the GM's Mac. (src:
foundryvtt.com/article/hosting)

**Same room + remote, simultaneously:**
- **Local players** open the **LAN address** (`http://<lan-ip>:30000`) — stays on the LAN, no internet hop, lowest latency.
- **Remote players** open the **Tailscale tailnet address** (`http://100.x.x.x:30000`) or a tunnel URL.
- Foundry's **Invitation Links** expose both a local-network and an internet address; set the external hostname to whatever the remote players actually reach. Behind a proxy, set `hostname`, `proxyPort` (443) and `proxySSL` (true) in `options.json` so the links are correct. (src: foundryvtt.com/article/hosting; myvtt.games/blog/host-foundry-vtt-without-port-forwarding)

**Tailscale changes the calculus:**
- **Private tailnet:** each remote player installs Tailscale and joins your tailnet; traffic is encrypted and **no port forwarding, no firewall rule, and it beats CGNAT** (the common reason port-forwarding "does nothing"). (src: reddit.com/r/FoundryVTT threads; foundryvtt.wiki/en/setup/hosting/tailscale)
- **Free Personal plan covers a small group** — reported figures differ (one source: 3 users / 100 devices; another marketing line: "up to 6 users"). **Treat the exact cap as UNVERIFIED and confirm on tailscale.com before relying on it**; a normal 4–6 person table is within it.
- **Funnel** (optional) exposes one service publicly on ports **443 / 8443 / 10000**, so remote players need **no client at all** (a `.ts.net` URL). Caveats: it is **beta, has bandwidth limits**, and exposes your box to the internet like a port-forward — same risk profile. (src: foundryvtt.wiki/en/setup/hosting/tailscale; myvtt.games blog)
- **Cloudflare tunnel** is the other free, no-port-forward option (needs a domain, or a temporary random URL).

**Settings that matter:** external hostname/proxy settings (above); per-scene **Fog exploration mode**
(Shared for hexcrawl); **Global Illumination** off for interiors; **preload/type** of heavy scenes;
keep content in **compendium** (nothing loads until needed); cap **texture size**; keep the **module
count low**; push **A/V to Discord** (Foundry's built-in A/V is not the weak link you want to fight).

**What degrades first on a bad connection:**
1. **Initial join/load** — large scenes + textures + several modules; the host uploads assets (Foundry
   recommends ≥12 Mbps upload; as low as 6 Mbps only with heavy asset optimisation or S3). (src: foundryvtt.com/article/requirements)
2. **Dynamic lighting / field-of-view recompute** — many walls/lights cost more, especially on big maps.
3. **Streamed audio playlists** and **video/animated tiles** — heavy to push from the host.
4. **Canvas FPS** on the player's own device (this is client-side, not the host's).

**Mitigations (free):** WebP over PNG; keep battlemaps modest (see e); **≤4096 px textures**;
encounter scenes small; audio low-bitrate or via Discord; **share media via S3/CDN only if you accept
a paid service** — there is no free CDN leg.

**iPhone/iPad specifics (the constraint that bites):**
- Oversized textures fail on weaker GPUs — *Phandelver* itself requires **GPU Max Texture Size ≥ 8192**,
  which many iPads/older phones do not meet. **Keep textures ≤ 4096 px for cross-device safety.**
- **iOS limits memory per browser tab**, so a heavy world makes Safari **reload the page** repeatedly;
  aim for **world memory ≈ ≤ 400 MB**, keep content in compendium, and optimise scene images — this is
  the explicit warning from the mobile module **swipe-vtt** (crlngn/swipe-vtt; module-listing status
  **UNVERIFIED**, repo verified). Swipe VTT also offers a mobile sheet/companion mode.
- **touch-vtt** makes the canvas usable by finger; a touchscreen in the middle of the in-room table is
  a first-class supported use case.

**Accurate licence position (remote players):**
- **One licence = one hosted instance accessible to non-owners at a time.** You may install on several
  computers, but only **one** instance may be reachable by other users at once; a private prep copy is
  fine because nobody else can log into it. (src: foundryvtt.com/article/license, /article/faq)
- **Unlimited players; players buy nothing.** "Each license allows for hosting a single Foundry VTT
  game server for an unlimited number of players (who do not need to purchase the software)." (src:
  foundryvtt.com/article/faq)
- **Remote friends over Tailscale/Cloudflare are fine.** The licence forbids **leasing/selling the
  software or access to it**, but explicitly **permits accepting payment for services around it (e.g.
  running game sessions)**; you may also share the key with friends while upholding the other terms.
  (src: foundryvtt.com/article/license)
- The only line to not cross: **two servers your players can use *simultaneously* require two licences.**

---

## e. BUILD SPEC (ordered, checkable — execute one item at a time)

Built as a personal-use module, e.g. module id **`eberron-open-world`** (id is the GM's own; not on
the store). **Do not publish** any pack containing WoTC/Eberron printed text (3.5e ECS is copyrighted;
only SRD 5.2 is CC-licensed).

### Phase 0 — Foundations
- [ ] **E0.1** Confirm `dnd5e` installed and the world created with it; enable the SRD 5.2 content packs the system ships. *(Verified on the machine 2026-12-20. Two corrections to earlier drafts of this line. The installed core is Foundry **14.365**, not 14.367. The dnd5e **6.x** line declares `compatibility.minimum: 14.367`, so Foundry marks it REQUIRES_CORE_UPGRADE and it cannot load here; the newest release that reaches VERIFIED on 14.365 is **5.3.3**, which is what is installed and what the `eberron` world was created against. Take the version from `systems/dnd5e/system.json` and the core build from `GET /api/status`, never from this line.)*
- [ ] **E0.2** Install + enable: `foundryvtt-simple-calendar`, `world-explorer`, `clocks`, `touch-vtt` (and `lib-wrapper` if touch-vtt asks). Optionally enable `quick-insert`. *(Hold 6–10 for later.)*
- [ ] **E0.3** In Simple Calendar, run **Quick Setup → Eberron** preset (starts **Zarantyr 1, 998 YK**, holidays loaded). Set current date/time to the campaign start.
- [ ] **E0.4** Create the module folder skeleton: `packs/` (Actors, Items, Journals, Scenes, RollTables, Macros, Playlists, **Adventure**), `assets/maps`, `assets/handouts`, `assets/tokens`, `assets/audio`.
- [ ] **E0.5** Author `module.json` with a `packs[]` entry per pack (one document type each; the Adventure pack is the exception) and a **`quickstart`** block so the adventure appears on World Creation (v14). (src: foundryvtt.com/article/adventure)

### Phase 1 — Region & travel scenes (map dimensions are concrete)
- [ ] **E1.1** **Khorvaire Region scene** — hex grid, **~90 × 70 hexes**, grid **70 px**, image **≈ 6300 × 4900 px WebP**, **1 hex = 24 mi** (≈ 2160 × 1680 mi). Set **Fog exploration = Shared**. Enable **World Explorer** (or Wayfinder's Atlas) for reveal.
- [ ] **E1.2** **Regional "theatre" scene** — square grid, **60 × 45 tiles**, **100 px** grid, image **6000 × 4500 px WebP**, covering the starting nation and its neighbours; walls on the major landforms only.
- [ ] **E1.3** **Sharn overview scene** — square grid, **50 × 40 tiles**, **70 px**, image **3500 × 2800 px WebP**; map pins to city journals/districts.
- [ ] **E1.4** Mark the travelled-path truth: set the party token as the reveal token; note 1 hex / 24 mi and 1 hex / day by normal pace as the clock rule.

### Phase 2 — Reusable battle scenes (the workhorse; keep pop-small for remote)
- [ ] **E2.1** Build **8 reusable battlemaps** at **30 × 22 tiles, 100 px** (image **3000 × 2200 px WebP**): Roadside Ambush; Wilderness Camp; Ruin/Manor Interior; Tavern/Inn; Lightning Rail Car; Sewer/Under-city; Skybridge; Warehouse/Docks.
- [ ] **E2.2** Wall each with **long segments**, real **doors**, **terrain walls** for see-through blockers; ambient darkness + a few purposeful lights; **do not over-wall**.
- [ ] **E2.3** Build **3 setpiece scenes** at **40 × 30 tiles, 100 px** (image **4000 × 3000 px WebP**): a faction HQ, a Draconic-ruin vault, and one rail/airship crossing.
- [ ] **E2.4** For any multi-floor location, use one scene with **Scene Levels** instead of separate scenes (v14).

### Phase 3 — Journal hierarchy (folders; player-visible vs GM-only called out)
- [ ] **E3.1** `00 · Start Here` (public) — how to use the world, the table contract, links.
- [ ] **E3.2** `10 · Gazetteer` (public) — subfolders: **Khorvaire**, **The Five Nations**, **Sharn**, **Beyond** (Droaam, Darguun, Valenar, Q'barra, Talenta, Mror, Eldeen, Shadow Marches, Demon Wastes). One entry per region: geography, peoples, current tensions.
- [ ] **E3.3** `20 · Powers` (public index + GM depth) — **Dragonmarked Houses** (Cannith, Deneith, Jorasco, Kundarak, Lyrandar, Medani, Orien, Phiarlan/Thuranni, Sivis, Tharashk, Vadalis, Ghallanda), **Religions** (Sovereign Host, Silver Flame, Blood of Vol, Path of Light, Undying Court, Cults of the Dragon Below), **Nations/factions**.
- [ ] **E3.4** `30 · Timeline & Calendar` (public) — recent history, the Last War, the Mourning (public version), current date; links to Simple Calendar.
- [ ] **E3.5** `40 · Rumours & Hooks` (mixed) — one page per hook; **linked from the Rumour roll table**.
- [ ] **E3.6** `50 · Campaign Log` (public) — session-by-session.
- [ ] **E3.7** `60 · GM Only` (**GM eyes only**) — the true Mourning, Prophecy threads, faction secrets, NPC dossiers/voice cards, the offscreen world ledger (goal/move/trigger/state per faction).
- [ ] **E3.8** `70 · Handouts` (player-shareable) — letters, badges, wanted posters, maps; ~3–5 per major locale.
- [ ] **E3.9** Inter-link everything: **prev/next + chapter-nav + `@UUID` tooltips** on every entry (the store-quality standard).

### Phase 4 — Actors
- [ ] **E4.1** Import from the **SRD 5.2** packs the monsters/items/spells the campaign needs into world or module packs (free, permissively licensed).
- [ ] **E4.2** Create generic statblocks: House guard, thug, mage/artificer, warforged soldier, inquisitive, airship crew.
- [ ] **E4.3** Create **group actors** for every random-encounter result.
- [ ] **E4.4** Create named faction/House NPCs with full actions/effects (and a GM voice card per the campaign's voice doctrine).
- [ ] **E4.5** Give each NPC a portrait + token (≤ 4096 px).

### Phase 5 — Roll tables (≈ 25; results linked to documents, not prose)
- [ ] **E5.1** Encounter tables: Road, Wilderness, Urban/Sharn, Ruins, Rail, Sea/Airship (results → Actors).
- [ ] **E5.2** **Rumour** table(s) (results → `40 · Rumours & Hooks` journal pages).
- [ ] **E5.3** Weather (by region/season), Time-of-day flavour, "What's on the noticeboard".
- [ ] **E5.4** Treasure hoard + magic-item selection; NPC name generator (nation/House flavoured).
- [ ] **E5.5** Downtime complications; faction reaction; "what the war left behind".
- [ ] **E5.6** Mark every table's visibility; GM-only for secret tables.

### Phase 6 — Macros
- [ ] **E6.1** `Travel Day` — advance the Simple Calendar clock by distance/pace; post a summary.
- [ ] **E6.2** `Encounter Check` — roll the region's encounter table on entering a hex.
- [ ] **E6.3** `Faction Turn` — tick every faction clock; post a GM summary.
- [ ] **E6.4** `Reveal Region` — flip a hex's fog (World Explorer) and, if using Wayfinder's Atlas, set marker state to *known/visited*.
- [ ] **E6.5** Link relevant macros **from journal entries** (store-quality standard).

### Phase 7 — Playlists (light, because audio streams from the host)
- [ ] **E7.1** Four playlists: City/Sharn, Wilderness, Ruins, Combat. Low-bitrate, few tracks; or route audio to Discord.

### Phase 8 — Compendium + Adventure packaging
- [ ] **E8.1** Export world content into the module's packs (one document type per pack; folders preserved).
- [ ] **E8.2** Build the **Adventure** document bundling Journals, Scenes, Actors, Items, Roll Tables, Macros, Playlists.
- [ ] **E8.3** Register the Adventure in `module.json` **`quickstart`** so a fresh world can be created from it.
- [ ] **E8.4** Test: delete the world, recreate it from the Quick Start adventure, confirm folder structure and links survive.

### Phase 9 — Networking split (local + remote) & verification
- [ ] **E9.1** Configure `options.json` for the remote entry point (Tailscale IP or tunnel URL; `proxyPort`/`proxySSL` if behind a tunnel).
- [ ] **E9.2** Test a local client on the LAN address and a remote client on the Tailscale/tunnel address **in the same session**.
- [ ] **E9.3** Test on an iPad **and** an iPhone: confirm no page-reload loops (world memory ≤ ~400 MB), textures render, and touch controls work.
- [ ] **E9.4** Measure join time for a remote player on a weak link; reduce textures/preload if needed.

### Phase 10 — Quality gate (bar = store-quality)
- [ ] **E10.1** Every scene: real walls/doors, purposeful lighting, correct fog mode, grid ≥ 50 px (100 px preferred).
- [ ] **E10.2** Every journal entry: linked to prev/next/chapter and to any referenced doc by `@UUID`.
- [ ] **E10.3** Every NPC: statblock + actions + effects + portrait.
- [ ] **E10.4** Every table result that should be a document **is** a document.
- [ ] **E10.5** All textures ≤ 4096 px and WebP; battlemaps ≤ 3000 px wide.
- [ ] **E10.6** The Adventure imports cleanly into an empty world.

---

## Findings summary (for the parent agent)

- **Most important:** a fully free, 2024-rules Eberron open world is achievable with **zero paid
  modules**. The `dnd5e` 5.0+ system ships the **complete SRD 5.2** content, and Simple Calendar
  already contains an **Eberron calendar preset** — the two hardest "content gaps" are pre-solved for free.
- **Store-quality bar** (read off paid references, not required): scenes with real walls/doors/lights
  and correct fog; inter-linked chapter journals (hundreds of pages); doc-linked roll tables; group
  actors; packaged in compendium packs + an importable Adventure.
- **Contradicts common advice:**
  1. You do **not** need port-forwarding for remote players — a private Tailscale tailnet (or a tunnel)
     sidesteps CGNAT and the licence permits remote friends; one licence serves **unlimited** players.
  2. You do **not** need paid modules/systems or "buy the book" to run 2024 rules — SRD 5.2 is
     in-system and free.
  3. You do **not** need the paid Hexplorer to hexcrawl — free World Explorer / Wayfinder's Atlas plus
     v14's native **Shared Fog of War** cover it.
  4. Walling **more** is not better — Foundry's own style guide says over-walling hurts performance and
     the player experience; and 8192 px "premium" textures actively break weaker/iPad GPUs, so the
     craft advice is to stay ≤ 4096 px.
- **Unverified / do-not-depend:** Wayfinder's Atlas (v0.7.x, days old), "Downtime 5e" v14 support,
  swipe-vtt store listing, exact Tailscale free-plan user cap, Hexplorer being free (it is not).
