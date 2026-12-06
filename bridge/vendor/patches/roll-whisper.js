    /**
     * Posts a roll into Foundry's chat, whispered to the GM only.
     *
     * Local patch. A roll the GM makes through the bridge is the GM's side of
     * the table: posting it publicly would show every GM roll to the players.
     * In a browser the recipients come from
     * `ChatMessage.getWhisperRecipients("GM")`; the MCP server is not a Foundry
     * client and has no ChatMessage class, so the same set is read from the
     * world cache — the users whose role is GAMEMASTER (4).
     *
     * A failure to post never fails the roll: the caller gets the numbers
     * either way, and `posted` says what happened and why.
     */
    async postRollToGm(result, reason) {
        if (!this.sessionUserId) {
            return { posted: false, error: 'no session user id (not connected over Socket.IO)' };
        }
        const gmIds = (this.worldData?.users ?? [])
            .filter((u) => u.role === 4)
            .map((u) => u._id ?? u.id)
            .filter(Boolean);
        if (!gmIds.length) {
            return { posted: false, error: 'no GM user in this world' };
        }
        const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
        const content =
            `<div class="ttrpg-gm-bridge-roll">` +
            `<p><strong>${esc(result.formula)}</strong> &rarr; <strong>${esc(result.total)}</strong></p>` +
            (result.breakdown ? `<p><small>${esc(result.breakdown)}</small></p>` : '') +
            `</div>`;
        try {
            const created = await this.modifyDocument('ChatMessage', 'create', {
                data: [{ content, whisper: gmIds, author: this.sessionUserId, speaker: { alias: 'GM' }, flavor: reason || '' }],
            });
            return { posted: true, messageId: created?.[0]?._id ?? null, whisper: gmIds };
        }
        catch (err) {
            return { posted: false, error: err?.message || String(err) };
        }
    }
