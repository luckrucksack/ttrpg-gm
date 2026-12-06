/**
 * @fileoverview Actor management tool handlers
 *
 * Handles searching for actors and retrieving detailed actor information.
 *
 * local patch: nothing here names a game system. The actor arrives with
 * `vitals` already resolved by bridge/systems/resolver.mjs — which roles exist,
 * what this sheet calls them, and what could not be resolved — so the same
 * renderer serves Delta Green, 5e, Call of Cthulhu or a system nobody has
 * written a profile for yet.
 */
import { ErrorCode, McpError } from '@modelcontextprotocol/sdk/types.js';
import { withToolError } from './utils.js';

/** "HP 15/15", or "Sanity 50" when the sheet has no maximum. */
function vitalsLine(actor) {
    const roles = Object.values(actor.vitals?.roles || {});
    return roles
        .map((r) => `${r.label} ${r.value}${typeof r.max === 'number' ? '/' + r.max : ''}`)
        .join(' · ');
}

/**
 * Handles actor search requests
 */
export async function handleSearchActors(args, foundryClient) {
    const { query, type, limit = 10 } = args;
    return withToolError('search actors', async () => {
        const searchParams = {
            query: query || '',
            limit,
        };
        if (type) {
            searchParams.type = type;
        }
        const result = await foundryClient.searchActors(searchParams);
        const actorList = result.actors
            .map((actor) => `- **${actor.name}** (${actor.type}) - ${vitalsLine(actor) || 'no vitals resolved'}`)
            .join('\n');
        return {
            content: [
                {
                    type: 'text',
                    text: `🎭 **Actor Search Results**
**Query:** ${query || 'All actors'}
**Type Filter:** ${type || 'All types'}
**Results:** ${result.actors.length}/${result.total} total

${actorList || 'No actors found matching the criteria.'}

**Page:** ${result.page} | **Limit:** ${result.limit}`,
                },
            ],
        };
    });
}
/**
 * Handles detailed actor information requests
 */
export async function handleGetActorDetails(args, foundryClient) {
    const { actorId } = args;
    if (!actorId || typeof actorId !== 'string') {
        throw new McpError(ErrorCode.InvalidParams, 'Actor ID is required and must be a string');
    }
    return withToolError('get actor details', async () => {
        const actor = await foundryClient.getActor(actorId);
        const v = actor.vitals || { roles: {}, unresolved: [], stats: [], profile: 'unknown', method: 'none' };
        const lines = Object.values(v.roles).map(
            (r) => `**${r.label}:** ${r.value}${typeof r.max === 'number' ? '/' + r.max : ''}`
        );
        // Say what could not be resolved, and what the sheet does have, instead
        // of printing "Unknown" and letting the caller guess.
        if (v.unresolved?.length) {
            const present = (v.stats || []).slice(0, 6).map((s) => `${s.path} (${s.shape})`).join(', ');
            lines.push(`**Unresolved:** ${v.unresolved.join(', ')}${present ? ` — sheet has: ${present}` : ''}`);
        }
        const extras = (v.stats || [])
            .filter((s) => s.value !== undefined)
            .slice(0, 8)
            .map((s) => `${s.label} ${s.value}`)
            .join(' · ');
        if (extras) lines.push(`**Other stats:** ${extras}`);
        const provenance = `*system ${v.profile}${v.method && v.method !== 'none' ? `, resolved by ${v.method}` : ''}*`;
        return {
            content: [
                {
                    type: 'text',
                    text: `🎭 **Actor Details: ${actor.name}**
**Type:** ${actor.type}
${lines.join('\n')}
${v.hint ? `\n⚠️ ${v.hint}` : ''}

**Description:** ${actor.biography || 'No description available.'}

${provenance}`,
                },
            ],
        };
    });
}
//# sourceMappingURL=actors.js.map
