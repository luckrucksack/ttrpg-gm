#!/usr/bin/env python3
"""no-local-dice.py — take the local dice out of the vendored MCP package.

`bridge/vendor/setup.sh` unpacks a pinned npm package and patches it. The
package ships its own dice: a formula evaluator that rolls with `Math.random`,
an initiative roll, a hit-point roll, and two content generators that invent
NPCs and loot with rolled stats. Any of those reaching a tool would put a
simulated number at the table, which is the one thing the owner has ruled out.

Deleting them from `dist/` by hand is pointless: the next vendor run restores
them. So this script does the removal, and setup.sh runs it every time. The
gate that holds it honest is `tests/test_no_local_dice.mjs`.

Three kinds of change, chosen by what the code is:

  refuse   the local evaluator stays as a tripwire that throws. Something might
           import it; a throw says why, in words, instead of returning a number.
  delete   dead modules and the two generator tools. Nothing imports the combat
           and character managers, so they are removed outright; the generators
           are unreachable once their tools are gone, and their output was
           filler with invented stats.
  unwire   the router cases and the tool definitions that offered them.

Usage: python3 bridge/vendor/no-local-dice.py <dist-dir>
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

REFUSAL = '''/**
 * The bridge does not roll dice. Foundry does.
 *
 * This function used to evaluate a formula with `Math.random` inside the MCP
 * process, which meant a number shown at the table could come from the bridge
 * rather than from the world. It is kept as a tripwire: anything that reaches
 * it now fails loudly instead of producing a plausible total.
 *
 * Roll through the receiver (`/roll/request`), which hands the formula to a
 * Foundry client and returns what Foundry rolled.
 */
export function evaluateDiceFormula(formula) {
    throw new Error(
        `the bridge does not roll dice: "${formula}" has to be rolled in Foundry. ` +
        'Nothing was rolled here, so there is no total to report.'
    );
}
'''

# Files that exist only to roll dice or invent content with them.
DEAD = [
    "combat/manager.js", "combat/manager.js.map", "combat/manager.d.ts",
    "character/manager.js", "character/manager.js.map", "character/manager.d.ts",
]

# Tools whose whole output was locally rolled or invented filler.
DEAD_TOOLS = ["generate_npc", "generate_loot", "lookup_rule"]


def top_level_span(text: str, header: str) -> tuple[int, int] | None:
    """Start and end offsets of a top-level function, by brace matching.

    The signature can span lines and can contain braces (`opts = {}`), so the
    parameter list is consumed first and the body starts at the next `{`.
    """
    start = text.find(header)
    if start < 0:
        return None
    i = text.index("(", start)
    depth = 0
    while i < len(text):
        if text[i] == "(":
            depth += 1
        elif text[i] == ")":
            depth -= 1
            if depth == 0:
                break
        i += 1
    brace = text.index("{", i)
    depth = 0
    for j in range(brace, len(text)):
        if text[j] == "{":
            depth += 1
        elif text[j] == "}":
            depth -= 1
            if depth == 0:
                return start, j + 1
    return None


def drop_function(text: str, header: str) -> str:
    span = top_level_span(text, header)
    if not span:
        return text
    start, end = span
    # eat the doc comment above it, if there is one
    above = text.rfind("/**", 0, start)
    if above >= 0 and text[above:start].count("*/") == 1 and "\n" not in text[above:start].strip("\n*/ \t"):
        start = above
    while end < len(text) and text[end] == "\n":
        end += 1
    return text[:start] + text[end:]


def unwire_tool(text: str, name: str) -> str:
    text = re.sub(rf"\n\s*case '{name}':\n\s*return handle\w+\(args, foundryClient\);", "", text)
    text = re.sub(rf"\n\s*case '{name}':\n\s*return handle\w+\(args, foundryClient\);", "", text)
    # drop the definition object
    marker = f"name: '{name}'"
    at = text.find(marker)
    if at >= 0:
        brace = text.rfind("{", 0, at)
        depth = 0
        for i in range(brace, len(text)):
            if text[i] == "{":
                depth += 1
            elif text[i] == "}":
                depth -= 1
                if depth == 0:
                    end = i + 1
                    while end < len(text) and text[end] in ",\n ":
                        end += 1
                    text = text[:brace] + text[end:]
                    break
    return text


def main(dist: Path) -> int:
    changed = []

    # 1. the local evaluator becomes a refusal
    formula = dist / "foundry" / "dice-formula.js"
    if formula.exists():
        src = formula.read_text()
        span = top_level_span(src, "export function evaluateDiceFormula(")
        if span:
            src = src[: span[0]] + REFUSAL + src[span[1] :]
            formula.write_text(src)
            changed.append("foundry/dice-formula.js: evaluateDiceFormula now refuses")

    # 2. dead modules that roll dice
    for rel in DEAD:
        path = dist / rel
        if path.exists():
            path.unlink()
            changed.append(f"{rel}: deleted (imported by nothing, rolled dice)")

    # 3. the generators: the whole file goes. `lookup_rule` lived here too and
    #    was a stub that returned templated text while claiming to look rules up
    #    — invented rules content is the same lie as an invented die.
    generation = dist / "tools" / "handlers" / "generation.js"
    if generation.exists():
        generation.unlink()
        changed.append("tools/handlers/generation.js: deleted (local dice, and a rule lookup that looked nothing up)")

    # 4. unwire the tools
    for rel in ("tools/router.js", "tools/new-router.js"):
        path = dist / rel
        if not path.exists():
            continue
        src = path.read_text()
        before = src
        for name in DEAD_TOOLS:
            src = unwire_tool(src, name)
        src = re.sub(
            r"import \{[^}]*\} from './handlers/generation\.js';\n",
            "",
            src,
        )
        if src != before:
            path.write_text(src)
            changed.append(f"{rel}: generate_npc / generate_loot / lookup_rule unwired")

    # the barrel re-export points at the file that is now gone
    barrel = dist / "tools" / "index.js"
    if barrel.exists():
        src = barrel.read_text()
        before = src
        src = re.sub(r"export \* from '\./handlers/generation\.js';\n", "", src)
        if src != before:
            barrel.write_text(src)
            changed.append("tools/index.js: generation barrel export removed")

    definitions = dist / "tools" / "definitions.js"
    if definitions.exists():
        src = definitions.read_text()
        before = src
        for name in DEAD_TOOLS:
            src = unwire_tool(src, name)
        if src != before:
            definitions.write_text(src)
            changed.append("tools/definitions.js: generate_npc / generate_loot removed from the schema")

    # 5. the health check stops pretending to roll
    diagnostics = dist / "utils" / "diagnostics.js"
    if diagnostics.exists():
        src = diagnostics.read_text()
        before = src
        src = drop_function(src, "async testDiceRolling()")
        src = re.sub(r"\n\s*report\.features\.diceRolling = await this\.testDiceRolling\(\);", "", src)
        if src != before:
            diagnostics.write_text(src)
            changed.append("utils/diagnostics.js: testDiceRolling removed (it rolled 1d20 locally)")

    # 6. the client's local dice entry point goes, import and all: its only
    #    caller was the health check, and leaving the door there invites a caller
    client = dist / "foundry" / "client.js"
    if client.exists():
        src = client.read_text()
        before = src
        src = drop_function(src, "async rollDice(formula, reason, opts = {})")
        # the helper rollDice fell back to is the actual evaluator door
        src = drop_function(src, "fallbackDiceRoll(formula, reason)")
        src = re.sub(r"import \{ evaluateDiceFormula \} from '\./dice-formula\.js';?\n", "", src)
        if src != before:
            client.write_text(src)
            changed.append("foundry/client.js: local rollDice removed")

    for line in changed:
        print(f"  no-local-dice: {line}")
    if not changed:
        print("  no-local-dice: nothing to remove")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__)
        raise SystemExit(2)
    raise SystemExit(main(Path(sys.argv[1])))
