# Delta Green 2e Data Model (Foundry VTT)

System-specific appendix. The doctrine is system-agnostic; these paths are the
Delta Green 2.0.1 implementation and a template for adding another system's
paths.

## Stat paths (dot-paths under `actor.system`)

Use with `update_actor_attributes` bridge tool.

| Field | Dot-path | Notes |
|-------|----------|-------|
| Strength | `statistics.str.value` | 3d6×5 |
| Constitution | `statistics.con.value` | 3d6×5 |
| Dexterity | `statistics.dex.value` | 3d6×5 |
| Intelligence | `statistics.int.value` | (2d6+6)×5 |
| Power | `statistics.pow.value` | 3d6×5 |
| Charisma | `statistics.cha.value` | 3d6×5 |
| Hit Points | `health.value` / `health.max` | (STR+CON)/2 |
| Willpower | `wp.value` / `wp.max` | = POW |
| Sanity | `sanity.value` / `sanity.max` | = POW×5 |
| Breaking Point | `sanity.currentBreakingPoint` | = POW×5 − POW |
| Profession | `biography.profession` | Free text |

## Skill paths

`skills.<name>.proficiency` and `skills.<name>.failure`. Example:
`skills.alertness.proficiency: 40`.

Skill names (lowercase, snake_case): accounting, alertness, anthropology, archeology, artillery, athletics, bureaucracy, computer_science, craft, criminology, demolitions, disguise, dodge, drive, firearms, first_aid, forensics, heavy_machinery, heavy_weapons, history, humint, law, medicine, melee_weapons, military_science, navigate, occult, persuade, pharmacy, pilot, psychotherapy, ride, science, search, sigint, stealth, surgery, survival, swim, unarmed_combat, unnatural.

## Item types (via `create_actor_item`)

- `bond` — relationships. Fields: `name`, `system.score`, `system.notes`.
- `motivation` — drive/reason. Fields: `name`.
- `gear` — equipment. Fields: `name`, `system.notes`.
- `weapon` — attacks. Fields: `name`, `system` (damage, skill, etc.).
- `armor` — protection. Fields: `name`, `system`.

## Actor types

- `agent` — player character (Delta Green Agent)
- `npc` — non-player character
- `unnatural` — unnatural entities
- `vehicle` — vehicles

## Browser limitations

`game` and `Actor` are NOT accessible from `js()` evaluations — the browser tool runs in an isolated JS context that does not share globals with the Foundry application. Use the bridge tools (`update_actor_attributes`, `create_actor_item`, `create_journal_entry`) for all document mutations. DOM-only operations (clicking buttons, filling form fields) work normally.
