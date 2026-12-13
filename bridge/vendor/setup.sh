#!/usr/bin/env bash
# bridge/vendor/setup.sh — build the patched foundryvtt-mcp that the GM runs.
#
# Why this exists
# ---------------
# Upstream (1.5.2 and 1.5.3) hard-codes the journal page text limit at 500
# characters in `handleGetJournal`, so long journal pages — the NPC dossiers —
# reach the GM Bot truncated mid-sentence. This script vendors the pinned
# package, applies the local delta (limit becomes configurable via
# FOUNDRY_JOURNAL_TEXT_LIMIT, and page text is rendered readably), and keeps a
# pristine copy of the touched files for diffing.
#
# Usage:   bash bridge/vendor/setup.sh [version]      # default: 1.5.2
# Output:  bridge/vendor/foundryvtt-mcp/              # gitignored, regenerate any time
#          bridge/vendor/foundryvtt-mcp/dist.pristine/  # pre-patch copy, for `diff -u`
#
# Re-run after any version bump, then `bash bridge/check.sh`.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VERSION="${1:-1.5.2}"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

for d in "$HOME/.local/bin" /opt/homebrew/bin /usr/local/bin; do
  [ -d "$d" ] && PATH="$d:$PATH"
done
export PATH

echo "vendoring foundryvtt-mcp@$VERSION"
( cd "$WORK" && npm pack "foundryvtt-mcp@$VERSION" --silent >/dev/null )
tar -xzf "$WORK/foundryvtt-mcp-$VERSION.tgz" -C "$WORK"

TARGET="$HERE/foundryvtt-mcp"
rm -rf "$TARGET"
mv "$WORK/package" "$TARGET"

# pre-patch copy of what we touch, for `diff -u`
cp "$TARGET/dist/tools/handlers/journals.js" "$TARGET/dist/tools/handlers/journals.js.pristine"
cp "$TARGET/dist/tools/definitions.js" "$TARGET/dist/tools/definitions.js.pristine"

python3 - "$TARGET" "$HERE/patches" "$HERE/../systems/resolver.mjs" <<'PY'
_DICE_TOOLS = """export const diceTools = [
    {
        name: 'roll_dice',
        description: ROLL_DICE_DESCRIPTION,
        inputSchema: {
            type: 'object',
            properties: {
                formula: {
                    type: 'string',
                    description: "Dice formula, e.g. 1d20+5. Omit when composing from a sheet with actor + check.",
                },
                actor: {
                    type: 'string',
                    description: "Actor name whose sheet the check is read from (e.g. Ghent). Required with check.",
                },
                check: {
                    type: 'string',
                    description: "Skill or attribute to test, as the sheet names it (e.g. Alertness, or statistics.str.x5). Composed from that actor sheet.",
                },
                modifier: {
                    type: 'number',
                    description: "Situational adjustment the GM intends, e.g. -20 for darkness.",
                },
                secret: {
                    type: 'boolean',
                    description: "Whisper to the GM only. Use ONLY when seeing the number would spoil the answer; rolls are public by default.",
                },
                post: {
                    type: 'boolean',
                    description: "Post to Foundry chat (default true). False rolls without posting, for prep and audits.",
                },
                reason: {
                    type: 'string',
                    description: "Short reason for the roll, shown in chat and the log.",
                },
                count: {
                    type: 'number',
                    description: "Bare formula only: roll it this many times and return the totals (default 1). For statistical audits of the die, not for play.",
                },
            },
            required: [],
        },
    },
];"""
_ROLL_DICE = (
    "Roll dice and return the total with a per-term breakdown, or compose a named check from an actor sheet. "
    "Bare formula: dice terms and whole numbers joined by + or -, e.g. 1d20+5 or 2d6 + 1d4; every term counts. "
    "Named check: pass actor and check (the skill or attribute as the sheet names it, e.g. Alertness or STR) and the value is read off that sheet and applied for you, with any situational modifier; the arithmetic is printed so a dropped adjustment is visible on the table. "
    "A named check that cannot be found on the sheet is refused with the fields that come close, never guessed. "
    "Every die is evaluated inside Foundry by Foundry's own random number generator, never in the bridge: a check runs through the game system's roll entry point, and a bare formula is rolled with Foundry's Roll class. "
    "Rolls post to Foundry chat publicly by default: a GM roll is the table to see. Set secret true ONLY when seeing the number would settle a question the players are meant to keep open, such as whether an NPC is lying or a hidden hazard triggered, and then give reason: a secret roll without a stated reason is refused. "
    "With no Foundry client connected nothing is rolled and the call says so; it never substitutes a number of its own. "
    "Set post false to roll without posting, for prep and audits. "
    "Use when: the user asks for a check, save, attack, damage, or any random result."
)
import sys

target = sys.argv[1] + "/dist/tools/handlers/journals.js"
src = open(target).read()

def swap(text, old, new, label):
    n = text.count(old)
    assert n == 1, "expected 1 match for %s, found %d — upstream code changed; re-derive the patch" % (label, n)
    return text.replace(old, new)

# 1. no cap by default; FOUNDRY_JOURNAL_TEXT_LIMIT may still set one, 0 or
#    invalid means no cap
src = swap(src,
    "            const content = p.text?.content\n",
    "            const _n = Number.parseInt(process.env.FOUNDRY_JOURNAL_TEXT_LIMIT ?? '', 10);\n"
    "            const limit = Number.isFinite(_n) && _n > 0 ? _n : Infinity;\n"
    "            const content = p.text?.content\n",
    "limit const")

# 2. readable rendering: bullets and line breaks preserved, entities decoded
src = swap(src,
    "                ?.replace(/<[^>]+>/g, '')\n"
    "                .trim()\n"
    "                .slice(0, 500) || '';\n",
    "                ?.replace(/<li[^>]*>/gi, '\\n- ')\n"
    "                .replace(/<\\/li>|<\\/p>|<\\/h[1-6]>|<br\\s*\\/?>/gi, '\\n')\n"
    "                .replace(/<[^>]+>/g, '')\n"
    "                .replace(/&amp;/g, '&').replace(/&lt;/g, '<').replace(/&gt;/g, '>')\n"
    "                .replace(/&quot;/g, '\"').replace(/&#39;/g, \"'\")\n"
    "                .split('\\n').map((l) => l.trimEnd()).join('\\n')\n"
    "                .replace(/\\n{3,}/g, '\\n\\n').replace(/^\\n+|\\n+$/g, '')\n"
    "                .slice(0, limit) || '';\n",
    "content pipeline")

# 3. the truncation marker follows the configured limit
src = swap(src,
    "            return `### ${p.name}\\n${content}${content.length >= 500 ? '...' : ''}`;\n",
    "            return `### ${p.name}\\n${content}${content.length >= limit ? '...' : ''}`;\n",
    "truncation marker")

open(target, "w").write(src)

# 4. tool description reflects the new behavior (span-based: robust to quoting/escapes)
tdesc = sys.argv[1] + "/dist/tools/definitions.js"
txt = open(tdesc).read()
start = txt.find("Page bodies are HTML-stripped")
end = txt.find("so long pages come back partial.", start)
assert start != -1 and end != -1, "tool description not found — upstream wording changed; re-derive the patch"
end += len("so long pages come back partial.")
txt = txt[:start] + "Page bodies are rendered to plain text (bullets preserved), in full, with no length cap. FOUNDRY_JOURNAL_TEXT_LIMIT may impose a cap if the operator sets one." + txt[end:]
open(tdesc, "w").write(txt)

# 5. journal-mutations.js — add a delete handler (upstream ships create only)
jmut = sys.argv[1] + "/dist/tools/handlers/journal-mutations.js"
s = open(jmut).read()
assert "handleDeleteJournalEntry" not in s, "delete handler already present"
s = swap(s,
    "//# sourceMappingURL=journal-mutations.js.map",
    "\n/**\n"
    " * Handles deleting a journal entry by id.\n"
    " */\n"
    "export async function handleDeleteJournalEntry(args, foundryClient) {\n"
    "    const { journalId } = args;\n"
    "    if (!journalId || typeof journalId !== 'string') {\n"
    "        throw new McpError(ErrorCode.InvalidParams, 'journalId is required and must be a string');\n"
    "    }\n"
    "    return withToolError('delete journal entry', async () => {\n"
    "        await foundryClient.deleteJournalEntry(journalId);\n"
    "        return {\n"
    "            content: [\n"
    "                {\n"
    "                    type: 'text',\n"
    "                    text: `🗑️ **Journal Entry Deleted**\\n**ID:** ${journalId}`,\n"
    "                },\n"
    "            ],\n"
    "        };\n"
    "    });\n"
    "}\n"
    "//# sourceMappingURL=journal-mutations.js.map",
    "delete handler")
open(jmut, "w").write(s)

# 6. router.js — route the new tool
router = sys.argv[1] + "/dist/tools/router.js"
s = open(router).read()
s = swap(s,
    "import { handleCreateJournalEntry } from './handlers/journal-mutations.js';",
    "import { handleCreateJournalEntry, handleDeleteJournalEntry } from './handlers/journal-mutations.js';",
    "router import")
s = swap(s,
    "            return handleCreateJournalEntry(args, foundryClient);\n",
    "            return handleCreateJournalEntry(args, foundryClient);\n"
    "        case 'delete_journal_entry':\n"
    "            if (!('journalId' in args) || typeof args.journalId !== 'string') {\n"
    "                throw new Error('Missing required parameter: journalId');\n"
    "            }\n"
    "            return handleDeleteJournalEntry(args, foundryClient);\n",
    "router case")
open(router, "w").write(s)

# 7. client.js — the socket call (modifyDocument delete)
client = sys.argv[1] + "/dist/foundry/client.js"
s = open(client).read()
anchor = ("        const result = await this.modifyDocument('JournalEntry', 'create', {\n"
          "            data: [data],\n"
          "        });\n"
          "        return result[0];\n"
          "    }\n")
method = anchor + (
    "    /**\n"
    "     * Deletes a journal entry by id via the `modifyDocument` socket protocol.\n"
    "     * Local patch: upstream ships create/search/read only — there is no\n"
    "     * journal update or delete (an edit is delete + recreate).\n"
    "     *\n"
    "     * @param journalId - 16-char alphanumeric journal document id\n"
    "     * @returns the ids the server reports as deleted\n"
    "     */\n"
    "    async deleteJournalEntry(journalId) {\n"
    "        this.assertWriteable();\n"
    "        if (!FOUNDRY_ID_PATTERN.test(journalId)) {\n"
    "            throw new Error(`Invalid journalId format: ${journalId}`);\n"
    "        }\n"
    "        return this.modifyDocument('JournalEntry', 'delete', {\n"
    "            ids: [journalId],\n"
    "        });\n"
    "    }\n")
s = swap(s, anchor, method, "client delete method")
open(client, "w").write(s)

# 8. definitions.js — register the tool
tdef = sys.argv[1] + "/dist/tools/definitions.js"
s = open(tdef).read()
anchor = "            required: ['name', 'pages'],\n        },\n    },\n];\n"
newdef = ("            required: ['name', 'pages'],\n        },\n    },\n"
          "    {\n"
          "        name: 'delete_journal_entry',\n"
          "        description: 'Delete a journal entry by id. Destructive — there is no restore and no update path; an edit is delete + recreate. Use when: replacing an entry wholesale, or removing a mistaken duplicate. Do not use when: you only need to read or search - use get_journal / search_journals. ' +\n"
          "            WRITE_GATE,\n"
          "        inputSchema: {\n"
          "            type: 'object',\n"
          "            properties: {\n"
          "                journalId: {\n"
          "                    type: 'string',\n"
          "                    description: 'The ID of the journal entry to delete',\n"
          "                },\n"
          "            },\n"
          "            required: ['journalId'],\n"
          "        },\n"
          "    },\n"
          "];\n")
s = swap(s, anchor, newdef, "delete tool definition")
open(tdef, "w").write(s)

# 9. client.js — actor vitals, for any game system.
#    Upstream maps D&D's system.attributes.hp and nothing else, so every other
#    world reads "HP: Unknown". Rather than add a branch per system, the build
#    ships one resolver (bridge/systems/resolver.mjs) that reads a sheet's
#    fields, decides what they mean, and caches the mapping as a profile keyed
#    by system id. No system name appears in this patch or in the resolver.
import os as _os, shutil as _shutil
_sys_dir = sys.argv[1] + "/dist/systems"
_os.makedirs(_sys_dir, exist_ok=True)
_shutil.copy(sys.argv[3], _os.path.join(_sys_dir, "resolver.mjs"))

patches = sys.argv[2]
client = sys.argv[1] + "/dist/foundry/client.js"
s = open(client).read()

s = swap(s,
    "import { VISIBILITY_LEVELS } from './types.js';",
    "import { VISIBILITY_LEVELS } from './types.js';\n"
    "// local patch: one resolver decides what an actor's vitals mean, for any system\n"
    "import { resolveActorVitals } from '../systems/resolver.mjs';",
    "resolver import")

s = swap(s,
    "const actors = results.slice(0, limit).map(worldActorToFoundry);",
    "const actors = results.slice(0, limit).map((a) => worldActorToFoundry(a, this.worldData?.system, this.worldData?.actors));",
    "search actors map")

s = swap(s,
    "        return worldActorToFoundry(actor);",
    "        return worldActorToFoundry(actor, this.worldData.system, this.worldData.actors);",
    "get actor map")

s = swap(s,
    "        validateAttributePatch(patch, actor, rawSystem);",
    "        validateAttributePatch(patch, actor, rawSystem, this.worldData?.system);",
    "validate call")

s = swap(s, """     * Client-side validation, using the actor's current data, rejects:
     *  - HP value exceeding `max + temp`,
     *  - spell-slot value exceeding its `max`,
     *  - exhaustion outside `0–10` (2024 rules) or `0–6` (2014 rules).""",
"""     * Client-side validation, using the actor's current data, rejects any write
     * above a pool's maximum or below zero — for whatever pools the system's
     * profile resolved (health, willpower, sanity, armor). It holds no rules for
     * any particular game: an unknown system is not judged by another's rules.""",
    "validator doc")

# 9b. roll_dice — public by default; secret only when the caller asks; the card
#     names the engine that produced the numbers. A named check is composed from
#     the actor's own sheet (bridge/systems/roll.mjs) so the skill value and any
#     situational modifier are in the formula instead of in the GM's head.
_shutil.copy(_os.path.join(_os.path.dirname(sys.argv[3]), "roll.mjs"),
             _os.path.join(_sys_dir, "roll.mjs"))
# the rules the dice handler is held to (visibility, request, card) live in git
# so they can be tested without a world; the handler only does the transport
_shutil.copy(_os.path.join(_os.path.dirname(sys.argv[3]), "roll-request.mjs"),
             _os.path.join(_sys_dir, "roll-request.mjs"))

s = swap(s, """            const onSession = (data) => {
                if (!data?.userId) {""",
"""            const onSession = (data) => {
                // local patch: remember who we are — a chat message needs an author
                this.sessionUserId = data?.userId ?? null;
                if (!data?.userId) {""",
    "session user id")

s = swap(s, "    async rollDice(formula, reason) {",
"""    async rollDice(formula, reason, opts = {}) {
        const { secret = false, post = true } = opts;""",
    "roll dice signature")

s = swap(s, """                if (reason) {
                    result.reason = reason;
                }
                return result;
            }""",
"""                if (reason) {
                    result.reason = reason;
                }
                result.engine = 'foundry';
                if (post) {
                    result.posted = await this.postRoll(result, reason, { secret });
                }
                return result;
            }""",
    "rest roll post")

s = swap(s, """    fallbackDiceRoll(formula, reason) {""",
"""    // --- world module configuration (patched in; see patches/module-settings.js)
""" + open(_os.path.join(patches, "module-settings.js")).read().rstrip() + """

    fallbackDiceRoll(formula, reason) {""",
    "module settings methods")

s = swap(s, """        return this.fallbackDiceRoll(formula, reason);
    }""",
"""        const local = this.fallbackDiceRoll(formula, reason);
        local.engine = 'local';
        if (post) {
            local.posted = await this.postRoll(local, reason, { secret });
        }
        return local;
    }
""" + open(_os.path.join(patches, "roll-post.js")).read().rstrip(),
    "local roll post")

# the tool card is replaced wholesale: composition, engine, and where it posted
_shutil.copy(_os.path.join(patches, "dice-handler.js"),
             sys.argv[1] + "/dist/tools/handlers/dice.js")

# module settings: a module only runs where it is enabled, and that is a world
# setting. One tool turns it on without touching any other entry.
_shutil.copy(_os.path.join(patches, "settings-handler.js"),
             sys.argv[1] + "/dist/tools/handlers/module-settings.js")

_rt = sys.argv[1] + "/dist/tools/router.js"
_r = open(_rt).read()
_r = swap(_r, "import { handleRollDice } from './handlers/dice.js';",
    "import { handleRollDice } from './handlers/dice.js';\nimport { handleEnsureModuleEnabled } from './handlers/module-settings.js';",
    "router import")
_r = swap(_r, """        case 'roll_dice':""",
    """        case 'ensure_module_enabled':
            return handleEnsureModuleEnabled(args, foundryClient);
        case 'roll_dice':""",
    "router case")
open(_rt, "w").write(_r)

_d = sys.argv[1] + "/dist/tools/definitions.js"
_dt = open(_d).read()
_dt = _dt.replace("""export function getAllTools() {""",
"""export const moduleTools = [
    {
        name: 'ensure_module_enabled',
        description: "Turn a Foundry module on in the active world. Enabling is a world setting (core.moduleConfiguration): it persists, needs no repeat per session, and open clients must reload before the module runs. Idempotent, and it reads the setting, merges, writes back and re-reads it, so every other module entry is preserved; the response reports anything that was lost or changed. Use when: a module-dependent feature reports that the module is not loaded.",
        inputSchema: {
            type: 'object',
            properties: {
                moduleId: {
                    type: 'string',
                    description: "Module id from its module.json (default ttrpg-gm-bridge).",
                },
            },
            required: [],
        },
    },
];
export function getAllTools() {""", 1)
_dt = _dt.replace("        ...diceTools,", "        ...diceTools,\n        ...moduleTools,", 1)
open(_d, "w").write(_dt)

# the description the model reads: public by default, secret on request, and the
# truth about which engine rolls (this transport evaluates in the bridge)
_tdef = sys.argv[1] + "/dist/tools/definitions.js"
_t = open(_tdef).read()
_i = _t.index("export const ROLL_DICE_DESCRIPTION = '")
_j = _t.index("';", _i)
_t = _t[:_i] + "export const ROLL_DICE_DESCRIPTION = '" + _ROLL_DICE.replace("\\", "\\\\").replace("'", "\\'") + "';" + _t[_j + 2:]

# the schema the model reads: actor/check/modifier/secret/post are part of the
# tool, and formula is no longer required (a composed check supplies it).
# Replaced as a whole array so the build cannot depend on upstream whitespace.
_di = _t.index("export const diceTools = [")
_dj = _t.index("];", _di) + 2
_t = _t[:_di] + _DICE_TOOLS + _t[_dj:]
open(_tdef, "w").write(_t)

def replace_span(text, start_marker, end_marker, new_text, label):
    i = text.index(start_marker)
    j = text.index(end_marker, i)
    return text[:i] + new_text + text[j:]

s = replace_span(s,
    "function worldActorToFoundry(a) {",
    "\nfunction worldSceneToFoundry(s) {",
    open(_os.path.join(patches, "actor-mapping.js")).read(),
    "actor mapping")

# the D&D-only validator (and its exhaustion clamp) go away entirely: bounds now
# come from whatever pools the profile resolved.
_v = s.index("/**\n * Reads the actor's game-system id from raw world data, when available.")
s = s[:_v] + open(_os.path.join(patches, "actor-validation.js")).read()
open(client, "w").write(s)

# 10. actors.js — the card renders resolved roles, not HP/AC/Level by name
_act = sys.argv[1] + "/dist/tools/handlers/actors.js"
_shutil.copy(_os.path.join(patches, "actors-handlers.js"), _act)

print("patched OK")
PY

echo
echo "installing runtime deps (npx would normally do this)"
( cd "$TARGET" && npm install --omit=dev --ignore-scripts --no-audit --no-fund --silent )

# The package ships its own dice: a local formula evaluator, an initiative roll,
# a hit-point roll, and two generators that invent NPCs and loot with rolled
# stats. They are removed here, every time, because the table's numbers come from
# Foundry. `tests/test_no_local_dice.mjs` is the gate that holds this honest.
echo
echo "removing local dice from the package:"
python3 "$HERE/no-local-dice.py" "$TARGET/dist"
node "$HERE/../../tests/test_no_local_dice.mjs"

echo
echo "local delta:"
diff -u "$TARGET/dist/tools/handlers/journals.js.pristine" "$TARGET/dist/tools/handlers/journals.js" || true
echo
echo "next: bash bridge/check.sh   (should PASS and report the vendored server)"
