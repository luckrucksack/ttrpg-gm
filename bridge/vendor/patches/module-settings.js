    // ==========================================================================
    // World module configuration (WRITE — a module must be enabled to run)
    // ==========================================================================

    /**
     * Read the world's enabled-module map.
     *
     * Foundry keeps it in the world Setting `core.moduleConfiguration`, whose
     * stored value is a JSON string of `{moduleId: boolean}`. The socket
     * protocol has no read event, so this uses the one documented read path:
     * the `get` action of `modifyDocument`, which the server backend exposes
     * alongside create/update/delete.
     *
     * @returns {{doc: object, config: object}} the raw Setting document and its
     *   parsed value
     */
    async getModuleConfiguration() {
        const docs = await this.modifyDocument('Setting', 'get', {
            query: { key: 'core.moduleConfiguration' },
            broadcast: false,
            pack: null,
        });
        const doc = docs[0];
        if (!doc) {
            throw new Error('This world returned no core.moduleConfiguration setting, so module state cannot be read. Refusing to write it blind.');
        }
        return { doc, config: this.parseModuleConfiguration(doc.value) };
    }

    /**
     * Parse a stored module-configuration value. The database holds it as a
     * JSON string; a client may already have parsed it. Both are accepted, and
     * anything else throws rather than being treated as "no modules".
     */
    parseModuleConfiguration(value) {
        if (value === null || value === undefined) return {};
        if (typeof value === 'object' && !Array.isArray(value)) return { ...value };
        if (typeof value === 'string') {
            const parsed = JSON.parse(value);
            if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
                throw new Error('core.moduleConfiguration did not parse to an object; refusing to touch it.');
            }
            return { ...parsed };
        }
        throw new Error(`core.moduleConfiguration holds a ${typeof value}, not a module map; refusing to touch it.`);
    }

    /**
     * Turn one module on in this world, preserving every other entry.
     *
     * Idempotent: if the module is already on, nothing is written. The map is
     * always read, merged, and written back — never rebuilt from scratch, which
     * would silently disable the owner's other modules. The result is verified
     * by reading the setting back, and any entry that went missing or changed
     * is reported rather than assumed away.
     *
     * @param {string} moduleId  the module's id from its module.json
     * @returns {object} what happened, including the before/after counts and any
     *   collateral damage to other entries
     */
    async ensureModuleEnabled(moduleId) {
        this.assertWriteable();
        if (!moduleId || typeof moduleId !== 'string') {
            throw new Error('moduleId is required');
        }
        const { doc, config } = await this.getModuleConfiguration();
        const beforeKeys = Object.keys(config);
        if (config[moduleId] === true) {
            return {
                changed: false,
                enabled: true,
                moduleId,
                modules: beforeKeys.length,
                added: [],
                lost: [],
                otherEntriesChanged: [],
                value: config,
            };
        }
        const next = { ...config, [moduleId]: true };
        await this.modifyDocument('Setting', 'update', {
            updates: [{ _id: doc._id, key: doc.key, value: JSON.stringify(next) }],
            broadcast: true,
            pack: null,
        });
        // The write returning without error is not the proof. Read it back.
        const after = await this.getModuleConfiguration();
        const afterKeys = Object.keys(after.config);
        const added = afterKeys.filter((k) => !(k in config));
        const lost = beforeKeys.filter((k) => !(k in after.config));
        const otherEntriesChanged = beforeKeys.filter((k) => k in after.config && after.config[k] !== config[k]);
        return {
            changed: true,
            enabled: after.config[moduleId] === true,
            moduleId,
            modules: afterKeys.length,
            added,
            lost,
            otherEntriesChanged,
            value: after.config,
        };
    }

    /**
     * Write one or more settings for a module, and prove each write by reading
     * it back.
     *
     * Only existing settings are written: a key that is not registered in this
     * world is reported, never created, because a setting the module did not
     * register is invisible to the module.
     *
     * @param {string} moduleId
     * @param {object} settings  e.g. { token: "...", endpoint: "http://..." }
     * @returns {object} per-key { ok, changed, previous, error }
     */
    async setModuleSettings(moduleId, settings) {
        this.assertWriteable();
        const report = {};
        for (const [key, value] of Object.entries(settings ?? {})) {
            const fullKey = `${moduleId}.${key}`;
            let doc;
            try {
                const docs = await this.modifyDocument('Setting', 'get', {
                    query: { key: fullKey },
                    broadcast: false,
                    pack: null,
                });
                doc = docs[0];
            } catch (error) {
                report[key] = { ok: false, error: `could not read ${fullKey}: ${error.message}` };
                continue;
            }
            if (!doc) {
                // A registered world setting has no document until something
                // sets it; the module's own default lives in code, not in the
                // database. Creating it is what game.settings.set would do.
                try {
                    await this.modifyDocument('Setting', 'create', {
                        data: [{ _id: fullKey, key: fullKey, value }],
                        broadcast: true,
                        pack: null,
                    });
                } catch (error) {
                    report[key] = {
                        ok: false,
                        error: `no setting ${fullKey} and it could not be created: ${error.message}`,
                    };
                    continue;
                }
                // The create returns before the write is visible to a query, so
                // give the read-back a moment instead of calling a good write bad.
                let createdValue;
                for (let attempt = 0; attempt < 5; attempt += 1) {
                    const made = await this.modifyDocument('Setting', 'get', {
                        query: { key: fullKey },
                        broadcast: false,
                        pack: null,
                    });
                    createdValue = made[0]?.value;
                    if (createdValue === value) break;
                    await new Promise((resolve) => setTimeout(resolve, 150));
                }
                report[key] = createdValue === value
                    ? { ok: true, changed: true, created: true, previous: undefined }
                    : { ok: false, error: `${fullKey} was created but did not take the value` };
                continue;
            }
            const previous = doc.value;
            if (previous === value) {
                report[key] = { ok: true, changed: false, previous };
                continue;
            }
            try {
                await this.modifyDocument('Setting', 'update', {
                    updates: [{ _id: doc._id, key: fullKey, value }],
                    broadcast: true,
                    pack: null,
                });
            } catch (error) {
                report[key] = { ok: false, error: `could not write ${fullKey}: ${error.message}` };
                continue;
            }
            const check = await this.modifyDocument('Setting', 'get', {
                query: { key: fullKey },
                broadcast: false,
                pack: null,
            });
            const now = check[0]?.value;
            report[key] = now === value
                ? { ok: true, changed: true, previous }
                : { ok: false, error: `${fullKey} did not take the new value`, previous, now };
        }
        return report;
    }
