    /**
     * Posts a roll into Foundry's chat.
     *
     * Public by default: the GM's rolls belong to the table. The owner's rule is
     * that a GM roll is seen by the players, and only a roll whose number would
     * spoil an answer is secret. So `secret` is opt-in, per roll, and the caller
     * has to ask for it.
     *
     * When it is secret the recipients are the world's GAMEMASTER users. In a
     * browser they come from `ChatMessage.getWhisperRecipients("GM")`; the MCP
     * server is not a Foundry client and has no ChatMessage class, so the same
     * set is read from the world cache — users whose role is 4.
     *
     * The card names the engine that produced the numbers, so a roll made by the
     * local evaluator can never be mistaken for one Foundry made.
     *
     * A failure to post never fails the roll: the caller gets the numbers either
     * way, and `posted` says what happened and why.
     */
    async postRoll(result, reason, { secret = false } = {}) {
        if (!this.sessionUserId) {
            return { posted: false, error: 'no session user id (not connected over Socket.IO)' };
        }
        let whisper = [];
        if (secret) {
            whisper = (this.worldData?.users ?? [])
                .filter((u) => u.role === 4)
                .map((u) => u._id ?? u.id)
                .filter(Boolean);
            if (!whisper.length) {
                return { posted: false, error: 'secret roll requested, but this world has no GM user to whisper to' };
            }
        }
        const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
        const engine = result.engine === 'foundry' ? 'Foundry Roll engine' : 'local evaluator';
        const content =
            `<div class="ttrpg-gm-bridge-roll">` +
            `<p><strong>${esc(result.formula)}</strong> &rarr; <strong>${esc(result.total)}</strong></p>` +
            (result.breakdown ? `<p><small>${esc(result.breakdown)}</small></p>` : '') +
            (result.composition ? `<p><small>${esc(result.composition)}</small></p>` : '') +
            `<p><small>rolled by ${esc(engine)}</small></p>` +
            `</div>`;
        try {
            const created = await this.modifyDocument('ChatMessage', 'create', {
                data: [{ content, whisper, author: this.sessionUserId, speaker: { alias: 'GM' }, flavor: reason || '' }],
            });
            return { posted: true, messageId: created?.[0]?._id ?? null, whisper, secret };
        }
        catch (err) {
            return { posted: false, error: err?.message || String(err) };
        }
    }
