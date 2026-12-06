/**
 * Tool: ensure_module_enabled
 *
 * A module only runs in a world where it is enabled, and enabling it is a world
 * Setting (`core.moduleConfiguration`). This turns it on once, preserving every
 * other entry, and proves the result by reading the setting back.
 *
 * It refuses when the module is not installed on disk, because enabling a
 * module that does not exist is a silent no-op the caller would never see.
 */
import { existsSync, readFileSync } from 'node:fs';
import { homedir } from 'node:os';
import { join } from 'node:path';

const DEFAULT_MODULE_ID = 'ttrpg-gm-bridge';
const RECEIVER = process.env.TTRPG_EVENTS_URL || 'http://127.0.0.1:8765';

/**
 * The feed token the module must present. It is the same secret the receiver
 * checks, so it is read from the environment rather than asked for: a mismatch
 * here is a silent 401 the GM would never see.
 */
function receiverToken() {
    if (process.env.TTRPG_EVENTS_TOKEN) return process.env.TTRPG_EVENTS_TOKEN;
    const candidates = [
        process.env.TTRPG_ENV_FILE,
        join(homedir(), '.hermes', 'profiles', 'ttrpg', '.env'),
        join(process.cwd(), '.env'),
    ].filter(Boolean);
    for (const path of candidates) {
        try {
            for (const line of readFileSync(path, 'utf8').split('\n')) {
                const match = line.match(/^\s*TTRPG_EVENTS_TOKEN\s*=\s*(.*)\s*$/);
                if (match) return match[1].replace(/^["']|["']$/g, '');
            }
        } catch {
            // try the next candidate
        }
    }
    return null;
}

/** Foundry's Data directory, which holds modules/ and worlds/. */
function dataDir() {
    const explicit = process.env.FOUNDRY_DATA_PATH;
    if (explicit) return explicit;
    const home = process.env.HOME || '';
    return join(home, 'Library', 'Application Support', 'FoundryVTT', 'Data');
}

/** The module's manifest, if it is installed. */
function readManifest(moduleId) {
    const path = join(dataDir(), 'modules', moduleId, 'module.json');
    if (!existsSync(path)) return { path, manifest: null };
    return { path, manifest: JSON.parse(readFileSync(path, 'utf8')) };
}

export async function handleEnsureModuleEnabled(args, client) {
    const moduleId = args?.moduleId || DEFAULT_MODULE_ID;
    const { path, manifest } = readManifest(moduleId);
    if (!manifest) {
        return {
            content: [{
                type: 'text',
                text: `No module called "${moduleId}" is installed, so there is nothing to enable.\n` +
                    `Looked for: ${path}\n` +
                    'Install or symlink the module into Data/modules first; enabling an absent module does nothing.',
            }],
        };
    }

    let result;
    try {
        result = await client.ensureModuleEnabled(moduleId);
    } catch (error) {
        return {
            content: [{
                type: 'text',
                text: `Could not change the world's module setting: ${error instanceof Error ? error.message : String(error)}\n` +
                    `The module "${moduleId}" is installed (${manifest.title || moduleId} ${manifest.version || ''}) but the world setting was not touched.`,
            }],
        };
    }

    // The bridge module needs two world settings to talk to the receiver. They
    // are written here so enabling the module is the whole job: no one has to
    // open Foundry and paste a token into a settings form.
    const configured = [];
    if (moduleId === DEFAULT_MODULE_ID) {
        const wanted = { endpoint: `${RECEIVER}/events` };
        const token = receiverToken();
        if (token) wanted.token = token;
        try {
            const settingsReport = await client.setModuleSettings(moduleId, wanted);
            for (const [key, outcome] of Object.entries(settingsReport)) {
                if (outcome.ok) {
                    configured.push(`${key}: ${outcome.changed ? 'set' : 'already correct'}${key === 'token' ? ` (${String(wanted[key]).length} chars)` : ` (${wanted[key]})`}`);
                } else {
                    configured.push(`${key}: NOT set — ${outcome.error}`);
                }
            }
        } catch (error) {
            configured.push(`settings not written: ${error instanceof Error ? error.message : String(error)}`);
        }
    }

    const lines = [];
    const label = manifest.title || moduleId;
    const version = manifest.version ? ` v${manifest.version}` : '';
    lines.push(`**${label}**${version} — ${result.enabled ? 'enabled' : 'NOT enabled'} in this world`);
    if (!result.changed) {
        lines.push(`Already on, nothing written. ${result.modules} modules configured in this world.`);
    } else {
        const was = result.modules - result.added.length + result.lost.length;
        lines.push(`Turned on now. ${result.modules} modules configured in this world (was ${was}).`);
    }
    if (result.added.length) lines.push(`Added: ${result.added.join(', ')}`);
    if (result.lost.length) lines.push(`**LOST ENTRIES, tell the user:** ${result.lost.join(', ')}`);
    if (result.otherEntriesChanged.length) lines.push(`**CHANGED ENTRIES, tell the user:** ${result.otherEntriesChanged.join(', ')}`);
    if (!result.lost.length && !result.otherEntriesChanged.length) lines.push('Every other module entry is unchanged.');
    for (const line of configured) lines.push(`- ${line}`);
    lines.push('This is a world setting: it persists in the world. Open clients must reload before the module runs.');
    return { content: [{ type: 'text', text: lines.join('\n') }] };
}
