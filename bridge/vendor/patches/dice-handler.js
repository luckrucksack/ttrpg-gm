/**
 * @fileoverview Dice rolling tool handlers
 *
 * Every die the table sees is rolled by Foundry. A named check (`actor` +
 * `check`) runs through the game system's own roll entry point inside a Foundry
 * client, so the system computes the target, the system evaluates the dice, and
 * the system posts its own chat card. A bare formula goes to the same client and
 * is evaluated with Foundry's Roll class — same random number generator, same
 * chat.
 *
 * Local patch. What this file is allowed to do is decided in
 * `systems/roll-request.mjs` (visibility, the request, the card), which is in
 * git and in CI. This file does the transport: find the actor, ask the receiver,
 * report the answer or the refusal. It never evaluates a die.
 */
import { logger } from '../../utils/logger.js';
import { BaseTool } from '../base.js';
import { ROLL_DICE_DESCRIPTION } from '../definitions.js';
import { loadProfile } from '../../systems/resolver.mjs';
import { composeCheck } from '../../systems/roll.mjs';
import { bareRollRequest, checkRollRequest, renderBareRoll, renderCheckRoll } from '../../systems/roll-request.mjs';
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

const NO_TOKEN = 'No roll made: the feed token is missing, so the Foundry client cannot be asked to roll. ' +
    'Set TTRPG_EVENTS_TOKEN (the receiver needs the same value).';
const NO_CLIENT = 'A roll needs a Foundry GM client open — that is where the dice are rolled. ' +
    'Nothing was rolled and nothing was posted; open Foundry in a browser and ask again.';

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
                description: 'Hide the result from players (messageMode "gm"). Use ONLY when seeing the number would spoil the answer; GM rolls are public by default, and a secret roll must give `reason`.',
            },
            post: {
                type: 'boolean',
                description: 'Post the result to Foundry chat (default true). Set false only for a bare formula used in prep.',
            },
            reason: {
                type: 'string',
                description: 'Why this roll is happening. Required when secret is true, so the log explains itself later.',
            },
            count: {
                type: 'number',
                description: 'Bare formula only: roll it this many times and return the totals (default 1). For statistical audits of the die, not for play.',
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

    /** Ask the receiver to carry a request, and say plainly if it could not. */
    async askFoundry(request) {
        const token = receiverToken();
        if (!token) return { ok: false, refusal: NO_TOKEN };
        let response;
        try {
            response = await fetch(`${RECEIVER}/roll/request`, {
                method: 'POST',
                headers: { 'content-type': 'application/json', authorization: `Bearer ${token}` },
                body: JSON.stringify(request),
            });
        } catch (error) {
            return {
                ok: false,
                refusal: `No roll made: the GM receiver is not answering on ${RECEIVER} (${error.message}). ` +
                    'Start it before rolling; nothing was rolled.',
            };
        }
        const payload = await response.json().catch(() => ({}));
        if (response.status === 503) {
            return { ok: false, refusal: `No roll made: ${payload.error}. ${NO_CLIENT}` };
        }
        if (!response.ok || !payload.ok) {
            return {
                ok: false,
                refusal: `No roll made: ${payload.error ?? `the receiver returned ${response.status}`}. ` +
                    'Foundry did not roll it, so there is no number to report.',
            };
        }
        return { ok: true, payload };
    }

    async executeValidated(args, context) {
        const { formula, reason, actor, check, modifier = 0, secret = false, post = true, count = 1 } = args;
        const client = context.foundryClient;

        if (!check) {
            const built = bareRollRequest({ formula, reason, secret, post, count });
            if (!built.ok) return this.createTextResponse(built.refusal);
            logger.info(`Rolling dice in Foundry: ${formula}${reason ? ` (${reason})` : ''}${secret ? ' [secret]' : ''}`);
            const asked = await this.askFoundry(built.request);
            if (!asked.ok) return this.createTextResponse(asked.refusal);
            return this.createTextResponse(renderBareRoll(asked.payload, { reason }));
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

        if (!profile?.roll?.module) {
            // There is no local evaluator to fall back on: a check without a
            // system roll entry point would have to be composed and rolled by
            // the bridge, and then the number on the table would not be the
            // system's. Refuse and say what is missing.
            return this.createTextResponse(
                `No roll made: the ${systemId} system profile names no roll entry point, so there is no honest way ` +
                `to roll ${composition.path} — the target would be computed by the bridge rather than the system. ` +
                `Add roll.module to bridge/systems/${systemId}.json (see node bridge/systems/cli.mjs show).`
            );
        }

        const built = checkRollRequest({
            actorId: who.id,
            path: composition.path,
            spec: profile.roll.module,
            modifier: Number(modifier) || 0,
            reason,
            secret,
        });
        if (!built.ok) return this.createTextResponse(built.refusal);

        logger.info(`Rolling ${composition.path} in Foundry${reason ? ` (${reason})` : ''}${secret ? ' [secret]' : ''}`);
        const asked = await this.askFoundry(built.request);
        if (!asked.ok) return this.createTextResponse(asked.refusal);

        return this.createTextResponse(renderCheckRoll({
            payload: { ...asked.payload, systemLabel: profile.title ?? profile.system ?? systemId },
            actorName: who.actor.name,
            label: check,
            mode: profile.roll.mode,
            reason,
        }));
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
