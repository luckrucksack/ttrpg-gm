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

# 9b. roll_dice — a GM roll is the GM's side of the table. The result is posted
#     into Foundry chat whispered to the GM, never publicly. In a browser the
#     recipients come from ChatMessage.getWhisperRecipients("GM"); the MCP server
#     has no ChatMessage class, so postRollToGm reads the world's GAMEMASTER users.
#     Posting is best-effort: the roll's numbers are returned either way.
s = swap(s, """            const onSession = (data) => {
                if (!data?.userId) {""",
"""            const onSession = (data) => {
                // local patch: remember who we are — a chat message needs an author
                this.sessionUserId = data?.userId ?? null;
                if (!data?.userId) {""",
    "session user id")

s = swap(s, """                if (reason) {
                    result.reason = reason;
                }
                return result;
            }""",
"""                if (reason) {
                    result.reason = reason;
                }
                result.posted = await this.postRollToGm(result, reason);
                return result;
            }""",
    "rest roll whisper")

s = swap(s, """        return this.fallbackDiceRoll(formula, reason);
    }""",
"""        const local = this.fallbackDiceRoll(formula, reason);
        local.posted = await this.postRollToGm(local, reason);
        return local;
    }
""" + open(_os.path.join(patches, "roll-whisper.js")).read().rstrip("\n"),
    "local roll whisper")

# the tool card says where the roll went, so a missing whisper is visible
_dice = sys.argv[1] + "/dist/tools/handlers/dice.js"
_d = open(_dice).read()
_d = swap(_d, "**Timestamp:** ${result.timestamp}`);",
"**Timestamp:** ${result.timestamp}\n"
"${result.posted?.posted ? `**Posted:** whispered to the GM (${result.posted.whisper.length} recipient${result.posted.whisper.length === 1 ? '' : 's'})` : `**Posted:** not in chat${result.posted?.error ? ` — ${result.posted.error}` : ''}`}`);",
    "dice card whisper")
open(_dice, "w").write(_d)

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

echo
echo "local delta:"
diff -u "$TARGET/dist/tools/handlers/journals.js.pristine" "$TARGET/dist/tools/handlers/journals.js" || true
echo
echo "next: bash bridge/check.sh   (should PASS and report the vendored server)"
