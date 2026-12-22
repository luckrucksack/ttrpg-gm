# Refactor closure: did the two reviews' complaints survive?

2026-12-21. This closes the T1 to T8 refactor and the extremophilia2 state repair
by measuring, from the tree, whether the two outside reviews still describe it,
and by handing the result to one more adversarial reader.

Every number below came from a command run against this repo, not from a note.
The before column is commit `5f21c36`, the tree as it stood before the first
commit of this work; it was measured in a throwaway `git worktree` so the two
sides are read the same way. The after column is `HEAD`.

## 1. Before and after

| measure | before | after | how it was counted |
|---|---|---|---|
| voice doctrine a scene opens | 4 files, 906 lines | 1 file, 535 lines | `wc -l` on the four against `ttrpg-voice.md` |
| bytes of that doctrine | 52,009 | 30,481 | `wc -c` |
| the part of it a scene actually needs (play message plus narration card) | 18,057 (the narrator file, read whole) | 4,516 (82 lines) | `awk` over the section |
| skill index entries | 22 | 12 | `grep '^name:'` over `bot/skills` |
| skill index bytes (name and description lines) | 2,048 | 1,161 | `grep` piped to `wc -c` |
| lines under `bot/skills/` including references | 7,179 | 6,748 | `find ... -exec cat +` |
| bytes under `bot/skills/` | 386,472 | 363,253 | same |
| bytes in the top-level doctrine files | 185,722 | 164,162 | `ls *.md | xargs cat | wc -c` |
| tests collected by the gate | 143 | 175 | `pytest --collect-only` |
| real-model eval | none existed | extract 8/8, enrich 4/4, render 4/4 | `python3 -m evals.score` |
| cost of the recorded run | none existed | $0.0046 extract, $0.0020 enrich, $0.0000 render, $0.0067 total | `adventurekit/fixtures/recorded/lantern-keepers/meta.json` |

The 22 index entries were 15 real skills and 7 reference files that each carried
skill frontmatter, so one reference set was listed as a skill seven times. The 12
are 12 skills.

## 2. Antigravity's verdict

Handed the four paths (`bot/skills/ttrpg-voice.md`, `adventurekit/systems.py`,
`adventurekit/ir.py`, `evals/`), read-only, with the question "what is still wrong
with this". Pasted verbatim:

```
Verdict: real-adventure bugs exist in `ir.py` merge logic, `systems.py` Delta Green parsing, `ttrpg-voice.md` internal contradictions and hardcoded campaign canon, and `evals/` drift blindness.

### 1. Faults (worst first)

**Hurts a real adventure (high/medium)**

1. **`adventurekit/ir.py:670-687` (high):** `_sequence_item_key` returns raw `item` when it is not a dataclass with `id`/`name`/`text`, so `_merge_sequence` raises `TypeError: unhashable type` on lists of dicts/lists (e.g., attack lists inside `StatBlock.fields`). When a dataclass key collides, `result[index[key]] = item` replaces the earlier record wholesale instead of merging it, letting a blank or inferred later `JournalPage` or `TableEntry` wipe populated fields; keying `TableEntry` by `text` also collapses distinct roll ranges sharing text. **Fix:** merge colliding dataclasses via `_merge_record`, handle unhashable items without using them as dict keys, and stop deduplicating `TableEntry` by `text` alone.
2. **`adventurekit/ir.py:723-730` (high):** `merge()` keys `by_id` only by `record.id`. If two records in different collections share an id, `type(existing[1]) is type(record)` is false and the `else` branch silently deletes the earlier record. **Fix:** key `by_id` by `(name, record.id)`.
3. **`adventurekit/ir.py:662-667` (high):** `_merge_provenance` checks `later.pages and not earlier.pages` before `kind`, so an `INFERRED` provenance with a page number overwrites a `PRINTED` provenance without one, and wholesale replacement drops `heading`, `quote`, or `pages` from the loser. **Fix:** keep `PRINTED` over `INFERRED` first, then fill missing fields from the other record.
4. **`bot/skills/ttrpg-voice.md:64-70, 382-395, 435` (high):** Campaign-specific canon ("The two leads are artists who like each other", "This campaign runs novel-style", "The player is learning the system") sits inside a general play-prose skill and leaks into any other adventure. **Fix:** remove campaign-specific assumptions from the generic skill.
5. **`bot/skills/ttrpg-voice.md:48-53, 61-62, 80-82, 416-418` (high):** Rule 3 puts mechanics inline in the play message; Rule 5 and the narration card exclude dice from scenes ("separate message"). Lines 80-82 say "First person, present tense. The player is 'you'", mixing grammatical persons without defining who "I" is. **Fix:** pick one rule for mechanics placement and fix person/tense to match play prose.
6. **`bot/skills/ttrpg-voice.md:21-26, 90-93, 214-225` (medium):** Line 23 assigns the registry to prep/critique, while line 26 requires reading it before every scene; the narration card omits hard bans 11, 19, 20, 21, and 22. Lines 90-93 permit plain statements of feeling that Registry 6 bans. Line 216 shows `C5 O4 E2 A3 N4` right above line 225 requiring `O C E A N`. **Fix:** align reading instructions, fix the card example order, and reconcile lines 90-93 with Registry 6 without touching verbatim items 11-22.
7. **`adventurekit/systems.py:105-137` (medium):** `DELTA_GREEN` omits specialty skill keys (`art`, `craft`, `foreign_language`, `military_science`, `pilot`, `science`) and alias `"archaeology"`; `skill_line_pattern` excludes `(` and `)`, so `Science (Chemistry) 60%` fails to match. `skill_aliases` lists `"first aid"` and `"computer science"` but omits `"heavy weapons"` and `"melee weapons"`. **Fix:** add the missing keys/aliases and allow parentheses in `skill_line_pattern`.
8. **`evals/score.py:30-35, 43-54, 133, 172-173` (medium):** `meta["sha256"]` is never verified, `Replay.__call__` never compares `call["user"]` (stale answers pass when user prompts or chunking change), unused recorded calls still exit 0, and hardcoded `TITLE`/`SCENES`/`PEOPLE`/`CHAPTERS` plus Foundry `statistics` and `levels[0].background.src` break `--recorded` on any other fixture. **Fix:** check fixture `sha256` and `user` prompts, fail when `replay.used != len(calls)`, and stop hardcoding one fixture's counts inside generic checks.
9. **`adventurekit/ir.py:586-625` (medium):** `validate()` never checks `Item.scene`, empty `Item.statblock.text`, or empty `id` on `NPC`, `JournalEntry`, `Item`, `RollTable`, and `Handout`. **Fix:** add those checks.
10. **`evals/record.py:47, 123-125` and `evals/cost.py:17-19` (medium):** `record.py` prints `$0.0000` per stage for unpriced models while printing `total: unpriced`, and stores `"usd": 0.0` beside `"priced": False`. `cost.tokens()` maps missing usage keys to `0`. `Recorder.__call__` discards `**_kwargs`, so recorder calls can diverge from live calls. **Fix:** emit `None`/`unpriced` for missing prices or usage, and forward/record kwargs.
11. **`evals/record.py:35-39` (low-medium):** `stage_of()` matches `"voice cards" in system_prompt.lower()`, misclassifying calls if prompt text shifts. **Fix:** pass stage explicitly or fail on unrecognized prompts.
12. **`adventurekit/ir.py:521-546, 732-740` (low-medium):** `merge()` treats whitespace-only `summary`/`description`/`slug`/`publisher` as populated and picks `base.authors or extra.authors` instead of unioning. `Adventure.to_dict()` emits `"slug": ""` when blank; `MapRef.to_dict()` and `StatBlock.to_dict()` emit dicts for empty records; `StatBlock.to_dict()` skips `_drop_absent`. **Fix:** test `.strip()`, union `authors`, and apply `_drop_absent` consistently.

**Cosmetic / minor**

13. `adventurekit/systems.py:184` (`resolve("   ")` raises `KeyError` instead of returning `GENERIC`); `SystemProfile` embeds mutable dicts inside a `frozen=True` dataclass; `evals/record.py:25` leaves `source_stage` unused; `evals/score.py:162` prints `"$0.0000 (no model call)"` for any missing stage key, not only `render`; `adventurekit/ir.py:763` deduplicates gaps via `to_dict().__repr__()`; `bot/skills/ttrpg-voice.md:340` cites an unnamed "Novelizer note", line 264 calls bans "examples", and line 425 ("not in a status line") reads ambiguously against the mandatory clock header.

### 2. Claims that are not true

- `adventurekit/systems.py:1-9`: Claims every system difference lives here with agnostic backends, yet `DND5E` omits `skill_keys`, `skill_aliases`, `stat_paths`, `stat_mirror`, `block_sections`, `role_field`, and `notes_field`.
- `adventurekit/ir.py:10-16, 42-44`: Claims empty strings and defaults are absent from serialized records, yet `_drop_absent` keeps `""` and defaults (`kind`, `ownership`, `sort`, `system`), `from_dict`/`to_dict` materializes absent `summary` as `""`, and no `keep_empty` parameter exists.
- `adventurekit/ir.py:715-719`: `merge()` claims populated fields never lose to empty values, sequences union, and `Provenance` prefers earlier unless `later` has pages or is printed; `_merge_sequence`, `_merge_provenance`, and `authors` violate this.
- `evals/score.py:80-81`: `"a printed stat block is kept verbatim"` only checks `"STR" in text and len(text) > 40`.
- `evals/score.py:7-9`: Claims prompt changes are measured against a real model's answer; system-prompt edits abort and user-prompt edits go unnoticed.
- `evals/cost.py:5-6`: Claims missing prices never report zero, yet `record.py:125` prints `$0.0000` per unpriced stage and `cost.tokens()` turns missing usage into `0`.

### 3. What I could not check

- Whether Foundry's `deltagreen` system actually expects `heavy_machiner` (`adventurekit/systems.py:107, 113-114`) and whether `stat_paths` matches its live schema.
- Whether `DND5E` conversions rely on renderer hardcoding or silently drop stats outside `systems.py`.
- Whether `llm.openrouter` accepts extra kwargs, populates `usage_sink`, or overrides `llm.model()`.
- Whether `scripts/voice-cards.py`, `references/big-five-voice-cards.md`, `notes/owner-directives-voice.md`, and `adventurekit convert --campaign` match `bot/skills/ttrpg-voice.md`.
- Whether `.githooks/ci-gate.conf` excludes `evals/` as `evals/__init__.py` states.
- Whether callers rely on `ir.py` emitting default fields or `score.py` assuming `lantern-keepers.md`.
```

### What was done about it

Fixed, with tests, in `926189b` and `ad1156e`:

- **Roll table rows collapsed** (fault 1, the part that is real): two rows sharing
  text at different starts merged into one. A row is now keyed by its text and
  where it starts. A sequence item with no key of its own is appended rather than
  used as a dict key, so the unhashable case cannot crash.
- **Provenance lost the loser's half** (fault 3): the merge now keeps the earlier
  pages, heading and quote, fills what is missing from the later record, and lets
  a printed location outrank an inferred one whichever has the page number.
- **Authors took one chunk's list** (fault 12): they union in reading order.
- **Doctrine contradictions** (faults 4, 5, 6): mechanics had two rules and now
  have one; the registry is prep reading, not a second thing to hold mid-sentence;
  the card no longer permits "a plain statement of what somebody feels", which
  registry 6 bans; the card template's axis line is in O C E A N order. The
  owner's warmth correction, which names this campaign's two leads, moved to
  `campaigns/extremophilia2/ai-gm-craft.md`.
- **The eval trusted a stale recording** (faults 8, 10, 11): the fixture's numbers
  live in `expectations.json` beside the recording, a fixture whose sha256 no
  longer matches stops with "cannot check", the replay compares the user prompt as
  well as the system prompt, recorded calls the pipeline no longer asks for fail
  the run, an unpriced stage prints unpriced rather than $0.0000, and stage
  detection reads the two prompts' own openings and raises on anything else.

Checked by hand after the fixes: a tampered fixture exits 2 and names the hash
change; a recording with one extra call exits 1 and names it; the recorded run
still scores 8/8, 4/4, 4/4.

Named and not fixed, with the reason:

- **`by_id` keyed by id only** (fault 2): extraction namespaces ids by collection
  (`npc:`, `scene:`, `chapter:`), so a cross-collection collision would be a bug in
  id derivation, and `validate()` already reports duplicate ids. Making the key a
  tuple would hide that instead of showing it.
- **Missing Delta Green specialty skill keys and aliases** (fault 7): the key list
  came verbatim out of the renderer and there is no evidence in this repo of the
  installed system's full key set. Adding names I cannot check would be invention.
  What would settle it: reading the skill keys off a live Delta Green actor.
- **`skill_line_pattern` excluding parentheses** (fault 7): deliberate. A printed
  `Science (Chemistry) 60%` stays in the verbatim block rather than being guessed
  at, and the gap report names what was not placed.
- **`validate()` gaps and the cosmetic list** (faults 9, 13): real, low value, not
  touched here.

## 3. Do the two original critiques still hold?

**The doctrine load was 173KB of mandatory pre-turn reading.** The 173KB figure
matches the doctrine set: the top-level skills under `bot/skills/` were 185,722
bytes at the baseline commit and are 164,162 now, a 12 percent cut. But the set was
never loaded before a turn. What is loaded before every turn is the skill index,
2,048 bytes then and 1,161 bytes now, and a scene then opened the narrator file
whole (18,057 bytes) and the prohibitions file when checking it (10,811 bytes).
So the complaint as stated, that 173KB was mandatory, does not hold and did not
hold then. As a complaint about a bloated doctrine set it does hold, and this
work only moved it 12 percent. The part that improved most is the part a scene
opens: 52,009 bytes of overlapping doctrine became 30,481, and the scene-critical
section is 4,516.

**The state had two clocks.** It has one. `play-state.json` carries no `day`,
`clock` or `date` key (checked after the repair, and the keys were dropped by a
rewrite through `playkit.state`); `engine.json` holds `2026-12-16T15:20` and is
the only clock, and `playkit brief` reads it, which is why the brief now says
`day 2, 2026-12-16T15:20`. That critique is closed.

## 4. What survives

- **The doctrine corpus is still 363,253 bytes**, and the largest and
  most-opened file is `ttrpg-campaign-tools.md`: 670 lines, 36,426 bytes, opened
  64 times in the profile's own session history. That is the next real lever, and
  T7 did not touch it.
- **The declared ticks from day 3 onward are not in the engine's event table**,
  so nothing fires them until they are seeded. Canon waiting for its day.
- **`bridge/cozyvtt`'s eleven test modules still cannot run** here: they import
  `responses`, which is in neither the system Python nor that subproject's
  `.venv`. The gate does not run that tree, so this hides nothing, but those tests
  have not run on this machine.
- **The eval covers one fixture.** The checks are now data, so a second adventure
  is a file plus a recording, not a code change, but only one is recorded.
