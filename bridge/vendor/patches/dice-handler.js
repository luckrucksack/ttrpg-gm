/**
 * @fileoverview Dice rolling tool handlers
 *
 * A named check (`actor` + `check`) runs through the game system's own roll
 * entry point inside a Foundry client, so the system computes the target, the
 * system evaluates the dice, and the system posts its own chat card. A bare
 * formula is rolled as given and is for damage and tables only.
 *
 * Local patch. The rule this file exists to enforce: a number that did not come
 * back from a real roll is not reported as a roll. With no Foundry client
 * connected a check fails loudly instead of posting a bare die that looks like
 * a check.
 */
import { logger } from '../../utils/logger.js';
import { BaseTool } from '../base.js';
import { ROLL_DICE_DESCRIPTION } from '../definitions.js';
import { loadProfile } from '../../systems/resolver.mjs';
import { composeCheck, describeComposition, judge } from '../../systems/roll.mjs';
import { readFileSync } from 'node:fs';
import { homedir } from 'node:os';
import { join } from 'node:path';

const RECEIVER = process.env.TTRPG_EVENTS_URL || 'http://127.0.0.1:8765';

/** The feed's shared token: process env first, then the profile's env file. */
function receiverToken() {
    if (process.env.TTRPG_EVENTS_TOKEN) return process.env.TTRPG_EVENTS_TOKEN;
    const candidates = [
        process.env.TTRPG_ENV_FILE,
        join(homedir(), '.hermes', 'profiles', 'ttrpg', '.env'),
        join(process.cwd(), '.env'),
    ].filter(Boolean);
    for (const path of candidates) {
        try {
            const text = readFileSync(path, 'utf8');
            for (const line of text.split('\n')) {
                const match = line.match(/^\s*TTRPG_EVENTS_TOKEN\s*=\s*(.*)\s*$/);
                if (match) return match[1].replace(/^["']|["']$/g, '');
            }
        } catch {
            // try the next candidate
        }
    }
    return null;
}

/**
 * The key a system's roll factory wants is the entry's own name inside its
 * container, not the leaf value: `skills.alertness.proficiency` rolls
 * `alertness`, and `statistics.str.x5` rolls `str`.
 */
function keyFromPath(path) {
    const parts = String(path).split('.');
    return parts.length > 1 ? parts[1] : parts[0];
}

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
                description: 'Dice formula (e.g., "1d20+5", "3d6") for damage and tables. Omit when using actor + check.',
            },
            actor: {
                type: 'string',
                description: 'Actor name on the sheet to roll for (e.g., "Ghent"). Required with check.',
            },
            check: {
                type: 'string',
                description: 'The skill or attribute being tested, as the sheet names it (e.g., "Alertness", "STR"). The game system rolls it.',
            },
            modifier: {
                type: 'number',
                description: 'Situational adjustment the GM intends, e.g. -20 for darkness. The system applies it to the target.',
            },
            secret: {
                type: 'boolean',
                description: 'Hide the result from players (messageMode "gm"). Use ONLY when seeing the number would spoil the answer; GM rolls are public by default.',
            },
            post: {
                type: 'boolean',
                description: 'Post the result to Foundry chat (default true). Set false only for a bare formula used in prep.',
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
        return { ok: true, actor: match, raw, exact: Boolean(exact), id };
    }

    /**
     * Ask the Foundry client to run the system's own roll.
     *
     * Returns a tool response, or null when the system profile declares no roll
     * entry point and the caller should fall back to local composition.
     */
    async rollThroughModule({ client, profile, actor, composition, modifier, secret, reason, label }) {
        const spec = profile.roll.module;
        const rolltypes = spec.rolltypes ?? {};
        const top = String(composition.path).split('.')[0];
        const rolltype = rolltypes[top];
        if (!rolltype) {
            return this.createTextResponse(
                `No roll made: the system profile names no roll type for "${top}". ` +
                `Add it to roll.module.rolltypes in the ${profile.system} profile, or roll it as a bare formula.`
            );
        }
        const token = receiverToken();
        if (!token) {
            return this.createTextResponse(
                'No roll made: the feed token is missing, so the Foundry client cannot be asked to roll. ' +
                'Set TTRPG_EVENTS_TOKEN (the receiver needs the same value).'
            );
        }
        const request = {
            actorId: actor.id,
            modifier: Number(modifier) || 0,
            messageMode: secret ? 'gm' : 'public',
            reason: reason ?? null,
            check: { name: composition.path, path: composition.path },
            module: {
                import: spec.import,
                factory: spec.factory,
                process: spec.process,
                dataset: { rolltype, key: keyFromPath(composition.path) },
            },
        };

        let response;
        try {
            response = await fetch(`${RECEIVER}/roll/request`, {
                method: 'POST',
                headers: { 'content-type': 'application/json', authorization: `Bearer ${token}` },
                body: JSON.stringify(request),
            });
        } catch (error) {
            return this.createTextResponse(
                `No roll made: the GM receiver is not answering on ${RECEIVER} (${error.message}). ` +
                'Start it before asking for checks; nothing was rolled.'
            );
        }

        const payload = await response.json().catch(() => ({}));
        if (response.status === 503) {
            return this.createTextResponse(
                `No roll made: ${payload.error}. ` +
                'A skill or stat check needs a Foundry GM client open — that is where the game system computes and rolls it. ' +
                'Nothing was rolled and nothing was posted; open Foundry in a browser and ask again. ' +
                'For damage or a random table, pass a bare formula instead.'
            );
        }
        if (!response.ok) {
            return this.createTextResponse(`No roll made: ${payload.error ?? `the receiver returned ${response.status}`}.`);
        }
        if (!payload.ok) {
            return this.createTextResponse(
                `No roll made: Foundry could not run ${composition.path} — ${payload.error}. ` +
                'The system\'s own roll path failed, so there is no number to report.'
            );
        }

        const lines = [`🎲 **${actor.actor.name} — ${label ?? composition.path}**`];
        const shownModifier = Number(payload.modifier ?? 0);
        if (payload.target !== null && payload.target !== undefined) {
            const base = payload.baseTarget ?? composition.value;
            lines.push(`**Target:** ${payload.target}${shownModifier ? ` (base ${base}, ${shownModifier > 0 ? '+' : '−'}${Math.abs(shownModifier)} situational)` : ''}`);
        }
        lines.push(`**Roll:** ${payload.total}`);
        if (payload.formula) lines.push(`**Formula:** ${payload.formula}`);
        if (payload.target !== null && payload.target !== undefined) {
            const success = profile.roll.mode === 'under' ? payload.total <= payload.target : payload.total >= payload.target;
            lines.push(`**Outcome:** ${success ? 'success' : 'failure'}`);
        }
        if (reason) lines.push(`**Reason:** ${reason}`);
        lines.push(`**Engine:** ${profile.system} system, rolled in Foundry`);
        lines.push(`**Posted:** ${payload.messageMode === 'public' ? 'public chat' : `messageMode "${payload.messageMode}"`}${payload.chatMessageId ? ` (${payload.chatMessageId})` : ''}`);
        return this.createTextResponse(lines.join('\n'));
    }

    async executeValidated(args, context) {
        const { formula, reason, actor, check, modifier = 0, secret = false, post = true } = args;
        const client = context.foundryClient;

        if (!check) {
            if (!formula) {
                return this.createTextResponse('No roll made: give an `actor` and `check` for a check, or a bare `formula` for damage and tables.');
            }
            logger.info(`Rolling dice: ${formula}${reason ? ` (${reason})` : ''}${secret ? ' [secret]' : ''}`);
            const result = await client.rollDice(formula, reason, { secret, post });
            const lines = [
                '🎲 **Dice Roll Result**',
                `**Formula:** ${result.formula}`,
                `**Total:** ${result.total}`,
                `**Breakdown:** ${result.breakdown}`,
            ];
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

        if (!actor) {
            return this.createTextResponse('No roll made: a named check needs `actor` (whose sheet to read) as well as `check`. Give both, or pass a bare `formula`.');
        }
        const who = await this.resolveActor(client, actor);
        if (!who.ok) {
            return this.createTextResponse(`No roll made: ${who.reason}.`);
        }
        const systemId = client.worldData?.system?.id;
        const profile = loadProfile(systemId);
        const composition = composeCheck({ system: who.raw.system, profile, check, modifier: Number(modifier) || 0 });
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

        // The system owns the roll. Use its entry point when the profile names
        // one; otherwise compose locally and say so on the card.
        if (profile?.roll?.module) {
            const throughSystem = await this.rollThroughModule({
                client, profile, actor: who, composition, modifier: Number(modifier) || 0, secret, reason, label: check,
            });
            if (throughSystem) return throughSystem;
        }

        logger.info(`Rolling dice: ${composition.formula}${reason ? ` (${reason})` : ''}${secret ? ' [secret]' : ''}`);
        const result = await client.rollDice(composition.formula, reason, { secret, post });
        const outcome = judge(composition, result.total);
        const lines = [
            '🎲 **Dice Roll Result**',
            `**Formula:** ${result.formula}`,
            `**Total:** ${result.total}`,
            `**Breakdown:** ${result.breakdown}`,
            `**Check:** ${describeComposition(composition)}`,
        ];
        if (composition.note) lines.push(`**Note:** ${composition.note}`);
        if (outcome) lines.push(`**Outcome:** ${outcome.success ? 'success' : 'failure'} — ${outcome.text}`);
        if (result.reason) lines.push(`**Reason:** ${result.reason}`);
        lines.push('**Engine:** local evaluator — the system profile names no roll entry point, so the modifier was applied by the bridge, not by the game system');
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
