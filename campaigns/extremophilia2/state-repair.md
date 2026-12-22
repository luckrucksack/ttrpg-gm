# State repair, 2026-12-21

What was wrong with this campaign's two state files, what was changed, and why.
A copy of the three files as they were before the repair is in
`backups/extremophilia2-pre-state-repair-2026-12-21.tgz`.

## What was wrong

**Two clocks, seven hours apart.** `play-state.json` said `day 2, 15:20,
2026-12-16`; `engine.json` said `2026-12-16T08:45`. The play-state log runs to
15:10 that day (the Younkin house), so the engine was the one that was behind:
it still held two events the table had already played past as `pending`.

**Visited ids that are not node ids.** `visited` held `green-box` and
`motel-great-falls`. The declaration calls the node `greenbox`, so the Green Box
counted as unplayed for the rest of the campaign; `motel-great-falls` is not a
node at all and never was.

**Facts the nodes already yielded.** `briefing` had yielded `briefed`, but
`body` and `greenbox` had been played without their yields (`saw_body`,
`has_tape`) ever reaching `facts`, so every node gated on `saw_body` stayed shut:
the coroner, the widow and child, Benthic.

## What changed

`play-state.json`:

- `visited`: `green-box` → `greenbox` (the declaration's id); `motel-great-falls`
  removed. The motel night is still recorded in the log, which is where a thing
  that has no node belongs. Final list: `body`, `briefing`, `greenbox`.
- `facts`: added `saw_body` and `has_tape`, the yields of the two nodes that were
  played without them.

`engine.json`:

- clock `2026-12-16T08:45` → `2026-12-16T15:20` (the table's own last time),
  scene breaks 2 → 3, and the two events that were pending fired as a result:
  `ev-0002` McCaslan leaves for the tape, `ev-0003` Hayes is assigned to escort
  the agents. The engine log carries the reason as a note.

No fiction was added. Every value above was already in the campaign's own log.

## Why the files, and not the code

The code was right about ids: `visited` holds node ids from `scenario.yaml`, and
two of the entries were not. It was wrong in three ways the repair exposed, and
those are fixed in `playkit` with tests:

- `available()` listed nodes already played, so a finished node stayed "open"
  forever. A visited node is now not open.
- `brief` printed a second, derived list of declared ticks as "due now" that
  nothing could ever clear. The declared ticks are canon; `worldengine status`
  reports what is pending from the event table that fires. The brief no longer
  keeps a copy.
- `visit` marked a node visited without learning what the node declares it
  yields, so playing a scene left the scenes behind it locked.

## Left alone, on purpose

`resolved` is empty and stays empty: it is the record of clues and nodes being
spent, and nothing has been spent.

`t_d3` onward (the declared ticks from day 3) are still unresolved, which is
correct: the clock has not reached them. They are canon for seeding the engine's
event table when their day arrives, not a to-do list.
