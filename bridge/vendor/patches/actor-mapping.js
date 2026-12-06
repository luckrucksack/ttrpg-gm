function worldActorToFoundry(a, systemId, sampleActors) {
    const sys = a.system || {};
    // Callers pass the world's system record; only its id means anything here.
    const id = typeof systemId === 'object' && systemId !== null ? systemId.id : systemId;
    const details = isRecord(sys.details) ? sys.details : {};
    // local patch: vitals come from the resolver, not from D&D paths and not
    // from Delta Green paths. The profile for `systemId` decides what
    // health/willpower/sanity/armor/level are called on this sheet; anything it
    // cannot resolve is reported, never invented.
    const vitals = resolveActorVitals(sys, { systemId: id, sampleActors });
    const actor = {
        _id: a._id,
        name: a.name,
        type: a.type,
    };
    if (a.img) {
        actor.img = a.img;
    }
    actor.vitals = vitals;
    // Kept for callers written against the old shape; both are projections of
    // the resolved roles, not independent guesses.
    if (vitals.roles.health) {
        actor.hp = { value: vitals.roles.health.value, max: vitals.roles.health.max ?? 0 };
    }
    if (vitals.roles.armor) {
        actor.ac = { value: vitals.roles.armor.value };
    }
    if (vitals.roles.level) {
        actor.level = vitals.roles.level.value;
    }
    const bio = extractString(details, 'biography', 'value') || extractString(details, 'biography');
    if (bio) {
        actor.biography = bio;
    }
    return actor;
}
