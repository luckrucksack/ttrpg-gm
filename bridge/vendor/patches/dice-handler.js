/**
 * @fileoverview Dice rolling tool handlers
 *
 * Handles dice rolling operations. A bare formula is rolled as given; a named
 * check (`actor` + `check`) is composed from the actor's own sheet first, so the
 * skill value and any situational modifier are in the formula instead of in the
 * GM's head.
 *
 * Local patch. The composed roll exists because a bare die is the bug the owner
 * keeps hitting: the number on the table was the die alone, and the adjustment
 * lived only in the GM's memory. Now every part of the arithmetic is printed.
 */
import { logger } from '../../utils/logger.js';
import { BaseTool } from '../base.js';
import { ROLL_DICE_DESCRIPTION } from '../definitions.js';
import { loadProfile } from '../../systems/resolver.mjs';
import { composeCheck, describeComposition, judge } from '../../systems/roll.mjs';
/**
 * Dice rolling tool implementation
 */
export class RollDiceTool extends BaseTool {
    name = 'roll_dice';
    description = ROLL_DICE_DESCRIPTION;
    inputSchema = {
        type: 'object',
        properties: {
            formula: {
                type: 'string',
                description: 'Dice formula (e.g., "1d20+5", "3d6"). Omit when using actor + check.',
            },
            actor: {
                type: 'string',
                description: 'Actor name on the sheet to compose the roll from (e.g., "Ghent"). Required with check.',
            },
            check: {
                type: 'string',
                description: 'The skill or attribute being tested, as the sheet names it (e.g., "Alertness", "STR"). Composed from the sheet.',
            },
            modifier: {
                type: 'number',
                description: 'Situational adjustment the GM intends, e.g. -20 for darkness. Applied to the target (roll-under) or the bonus (roll-over).',
            },
            secret: {
                type: 'boolean',
                description: 'Whisper to the GM only. Use ONLY when seeing the number would spoil the answer; GM rolls are public by default.',
            },
            post: {
                type: 'boolean',
                description: 'Post the result to Foundry chat (default true). Set false to roll without posting, for prep and audits.',
            },
            reason: {
                type: 'string',
                description: 'Optional reason for the roll',
            },
        },
    };
    /**
     * Find one actor by name, or explain why not.
     * Exact name first, then the closest case-insensitive match.
     */
    async resolveActor(client, name) {
        const found = await client.searchActors({ query: name, limit: 10 });
        const actors = found?.actors ?? [];
        if (!actors.length) {
            return { ok: false, reason: `no actor named "${name}" in this world` };
        }
        const exact = actors.find((a) => a.name.toLowerCase() === String(name).toLowerCase());
        const match = exact ?? actors[0];
        // the mapped actor carries Foundry's `_id`; the raw lookup wants that
        const id = match._id ?? match.id;
        const raw = client.getRawActor(id);
        if (!raw?.system) {
            return { ok: false, reason: `actor "${match.name}" has no readable sheet data` };
        }
        return { ok: true, actor: match, raw, exact: Boolean(exact) };
    }
    async executeValidated(args, context) {
        const { formula, reason, actor, check, modifier = 0, secret = false, post = true } = args;
        const client = context.foundryClient;
        let composition = null;
        let resolvedFormula = formula;
        if (check) {
            if (!actor) {
                return this.createTextResponse('No roll made: a named check needs `actor` (whose sheet to read) as well as `check`. Give both, or pass a bare `formula`.');
            }
            const who = await this.resolveActor(client, actor);
            if (!who.ok) {
                return this.createTextResponse(`No roll made: ${who.reason}.`);
            }
            const systemId = client.worldData?.system?.id;
            const profile = loadProfile(systemId);
            composition = composeCheck({ system: who.raw.system, profile, check, modifier: Number(modifier) || 0 });
            if (!composition.ok) {
                // Say one thing, plainly. A refusal is either "this field is
                // empty", "several fields match, here they are", or "nothing
                // matches" — never a stack of all three.
                let message;
                if (composition.blank?.length) {
                    message = `${composition.blank.join(', ')} is on the sheet but holds no number — fill it in, or test something else.`;
                } else if (composition.candidates?.length) {
                    const list = composition.candidates.map((c) => `${c.path} = ${c.value}`).join(', ');
                    message = `${composition.reason}. Candidates: ${list}. Pass one of those paths as check.`;
                } else {
                    const needs = composition.needs ? ` ${composition.needs.charAt(0).toUpperCase()}${composition.needs.slice(1)}.` : '';
                    message = `${composition.reason}.${needs}`;
                }
                return this.createTextResponse(`No roll made: ${message}`);
            }
            resolvedFormula = composition.formula;
        }
        if (!resolvedFormula) {
            return this.createTextResponse('No roll made: give a `formula`, or an `actor` and `check` to compose one from the sheet.');
        }
        logger.info(`Rolling dice: ${resolvedFormula}${reason ? ` (${reason})` : ''}${secret ? ' [secret]' : ''}`);
        const result = await client.rollDice(resolvedFormula, reason, { secret, post });
        const outcome = composition ? judge(composition, result.total) : null;
        const lines = [
            '🎲 **Dice Roll Result**',
            `**Formula:** ${result.formula}`,
            `**Total:** ${result.total}`,
            `**Breakdown:** ${result.breakdown}`,
        ];
        if (composition) {
            lines.push(`**Check:** ${describeComposition(composition)}`);
            if (composition.note) lines.push(`**Note:** ${composition.note}`);
            if (outcome) lines.push(`**Outcome:** ${outcome.success ? 'success' : 'failure'} — ${outcome.text}`);
        }
        if (result.reason) lines.push(`**Reason:** ${result.reason}`);
        lines.push(`**Engine:** ${result.engine === 'foundry' ? 'Foundry Roll engine' : 'local evaluator (Foundry did not roll this)'}`);
        lines.push(`**Timestamp:** ${result.timestamp}`);
        lines.push(post
            ? (result.posted?.posted
                ? `**Posted:** ${result.posted.secret ? `whispered to the GM (${result.posted.whisper.length} recipient${result.posted.whisper.length === 1 ? '' : 's'})` : 'public chat'}`
                : `**Posted:** not in chat${result.posted?.error ? ` — ${result.posted.error}` : ''}`)
            : '**Posted:** no (post=false)');
        return this.createTextResponse(lines.join('\n'));
    }
}
/**
 * Legacy function for backward compatibility
 * @deprecated Use RollDiceTool class instead
 */
export async function handleRollDice(args, foundryClient) {
    const tool = new RollDiceTool();
    const context = {
        foundryClient,
    };
    return tool.execute(args, context);
}
