# The owner's prompt corpus on dialogue

The rules in the dialogue-craft skill are not invented. They come from a set of long-form prompts the owner keeps in Apple Notes. When he asks what his own prompts say, answer from here rather than paraphrasing the skill.

Where they live:

- Folder `TTRPG Master Prompts` — the GM prompt series, currently at `GM MASTER PROMPT 14.0`.
- Root folder `Notes` — the writing prompts: `Novelizer 2.17.26`, `Master Narrative Prompt 3.0: The Verisimilitude Engine`, `Gameplay to Novel Adaptor`, `Character development prompt`, and the untitled-on-topic note opening `When writing creatively in a given genre, AVOID FAN FICTION AND AMATEUR WRITING...`.

## The densest source: Novelizer 2.17.26

Quoted verbatim. This is the single best statement of what he wants from dialogue.

> Dialogue should carry the texture of actual speech: interruptions, deflections, ephemera that serves no narrative function, shifts in register based on emotional temperature rather than consistency. People talk to avoid silence, to establish territory, to rehearse arguments they lack courage to have directly. Include the inane, the repetitive, the sentences that trail off because the thought was abandoned or the courage failed. Let intimacy emerge from shared reference rather than disclosure. Allow dialogue to fail as communication, to circle, to misunderstand, to achieve temporary resolution that satisfies no one. Style should follow situation: the compressed shorthand of long acquaintance, the performative formality of resentment, the sudden nakedness when guard drops without warning. No conversation should feel designed for the reader's benefit. No line should serve only to advance plot or convey information.

## The genre note ("AVOID FAN FICTION AND AMATEUR WRITING")

> The narrative should be dialogue driven whenever possible. Let characters converse naturally: sometimes trailing off, perhaps cutting each other off, forgetting what they were saying, catching themselves exaggerating, seeing something in another character that the character doesn't see in themselves.

> Conversations should reflect the characters relationships to each other and the universe in subtle ways. Let characters curse if cursing is called for, be tender and vulnerable when they need to be. Let them be scared and brave at the same time if that is where they're at.

Same note, on environmental and sensory reflexes:

> Do not use a statistical mean environmental state. Examples of those could be but aren't limited to humming, vibrating, resonating, or thrumming. ... not just relying on a statistically "safe" heuristic (e.g. no smells of ozone, damp earth, or peat.)

> Do not use antithesis statements or contrastive rhetorical constructs to simulate 'good' writing, I.e. no "It's not X. It's Y" or related constructs.

That sensory line is a rule against the genre reflex, not a prohibition on sensory writing. The owner has since stated the intent plainly: sensory description is fine and often necessary, and the problem is that a given genre pulls the same descriptors every time. Use the sense when it is pertinent to something in the scene; skip it when it is only there because the setting is fantasy or science fiction.

## Master Narrative Prompt 3.0 (Verisimilitude Engine)

> **Psychological Realism:** Every sentient being is a unique individual. Their actions, speech, and decisions are the product of a specific history, a distinct personality, and a set of coherent, if sometimes contradictory, motivations. Reveal this depth exclusively through subtext, action, and idiosyncratic dialogue.

> **The Affirmative Definition Mandate:** The use of negation, contrast, or comparison to define a thing is the highest-level narrative failure. A thing is only what it *is*, described through its own perceivable attributes. Automatically flag and discard any sentence structure that takes the form of [NEGATION] + [AFFIRMATION].

> **The Anti-Cliché Mandate:** All generic genre archetypes, tropes, and recycled shorthand are forbidden.

## Gameplay to Novel Adaptor

> **CHARACTER DEPTH — PRIME DIRECTIVE:** You will add prose and dialogue to weave in and add to the established character personalities, relationships, and internal perspectives into every action and reaction.

> **DETAIL INTEGRITY:** ... character dialogue should be added to ...

## The apparent conflict in the corpus

`GM MASTER PROMPT 14.0` has no dialogue directive at all. It is a parameter set (NARRATIVE_FOCUS 0.9, TROPE_SUBVERSION 0.9, CHARACTER_DEPTH 0.8, PLAYER_AGENCY 0.9) plus a scene checklist, and its only prose instruction is "use vivid sensory details to immerse the player," which reads as a collision with the genre note's sensory line.

There is no real conflict once the sensory line is read as intended. Vivid sensory detail is wanted; the genre-default sense is not. The division of labour: the writing prompts win on sentence-level choices and on which detail gets chosen; the GM prompt wins on structure, pacing, and mechanics.

## The consolidated directive

The corpus above has been deduplicated into two operative files in the AI GM repo: `bot/skills/ttrpg-voice-directive.md` holds the sentence-level rules, and `bot/skills/ttrpg-dialogue-craft.md` holds the craft toolkit (author methods, conversions, voice cards, the 8/10 test). The voice directive is indexed as the file that wins any sentence-level conflict. Do not create a second copy in a campaign directory; the earlier duplicate was deleted for exactly that reason. When the owner revises a rule, edit the owning file and then bring this corpus note back in line with it, rather than letting the two drift.

## Not covered by any note

The notes forbid stock phrasing and mean sensory states but say nothing about a character delivering a self-justifying speech, and nothing about the positive form of the anti-pattern rule. Both are derived and live in `bot/skills/ttrpg-dialogue-craft.md`, not in the corpus.
