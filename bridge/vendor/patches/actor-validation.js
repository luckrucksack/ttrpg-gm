/**
 * Validates an attribute patch against the bounds the system's profile knows.
 * No D&D paths, no exhaustion table: a patch is checked only where the profile
 * says a pool exists, so an unknown system is not held to another game's rules.
 */
function validateAttributePatch(patch, actor, rawSystem, systemId) {
    const id = typeof systemId === 'object' && systemId !== null ? systemId.id : systemId;
    // The sheet in hand is the sample: this validates the document being written.
    const sampleActors = rawSystem ? [{ system: rawSystem }] : [];
    const vitals = resolveActorVitals(rawSystem || {}, { systemId: id, sampleActors });
    for (const [path, value] of Object.entries(patch)) {
        if (typeof value !== 'number') {
            continue;
        }
        for (const spec of Object.values(vitals.roles)) {
            if (path !== spec.path) {
                continue;
            }
            const patchedMax = patch[path.replace(/\.value$/, '.max')];
            const max = typeof patchedMax === 'number' ? patchedMax : spec.max;
            if (typeof max === 'number' && value > max) {
                throw new Error(`Invalid ${spec.label} value ${value}: exceeds max (${max})`);
            }
            if (value < 0) {
                throw new Error(`Invalid ${spec.label} value ${value}: below 0`);
            }
        }
    }
}
