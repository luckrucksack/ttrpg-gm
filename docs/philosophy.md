# Philosophy

Why this exists, and how it thinks.

---

## Published Adventures First

Human authors write the skeleton. AI fills the joints.

You buy the adventure (Delta Green: Extremophilia, Call of Cthulhu, D&D module). The AI reads it, preps it, and runs it. The creative core — the mystery, the characters, the horror — stays with the human author. The AI handles the joints: narration, NPC voices, mechanics, bookkeeping, offscreen simulation.

**We don't generate adventures.** We run yours.

---

## No SaaS, No Accounts, No Lock-In

You host it. Your machine. Your data.

- No cloud dependency for play
- No account required to play
- No subscription
- Campaign data never leaves your machine (gitignored)
- Model calls go through your API key (OpenRouter, Gemini, etc.)

If the project disappears tomorrow, you still have your campaigns, your VTT, your adventures.

---

## Verifiable Over Trusted

Every roll printed. Every tool call logged. No "trust me."

- Dice rolls are server-authoritative (via MCP)
- Every NPC decision traceable to an event or flag
- Every memory recorded with timestamp, type, consequence
- Every location card entry traceable to an event
- Doctor check validates the entire stack before play

You can audit the whole session. The GM doesn't cheat because it *can't* cheat without leaving evidence.

---

## Extensible By Design

Add a game system → drop in a JSON package (CozyVTT) or module (Foundry).

The doctrine skills are system-agnostic. They know how to *be a GM* — narration, pacing, NPC voice, memory, offscreen simulation. The game system is data: skills, attributes, dice mechanics, sheet layout.

| To Add | Do This |
|--------|---------|
| New system (CozyVTT) | Create `game-system.json`, import in Admin |
| New system (Foundry) | Install Foundry module |
| New VTT | Implement MCP bridge with standard tools |
| New model | Change `model.default` in config |

---

## Solo-First, Group-Ready

Built for one player + AI GM. Scales to groups.

The memory system tracks NPCs per-player. The offscreen ledger is the GM's private log. The worldengine advances time once per group. Multiple players just mean more voices at the table — the AI still runs the world.

---

## Published Adventure → Playable Game

The pipeline:

```
Published Module (Foundry/CozyVTT)
    ↓
GM Bot reads journals, actors, items, scenes
    ↓
Worldengine creates campaign scaffold
    ↓
Session 0: GM reads module end-to-end, creates NPC dossiers
    ↓
Play: GM narrates → Player acts → GM resolves → World ticks → Repeat
```

The GM *reads the module* before play. Not a summary — the actual text. Every room, every NPC, every handout. It preps like a human GM would.

---

## The GM Is the Bot

The Hermes bot *is* the Game Master. Not an assistant. Not a tool. The GM.

- It authors events
- It voices NPCs
- It rolls dice
- It tracks the clock
- It advances the offscreen world
- It remembers

You are the player. You make choices. The GM runs the world.

---

## Cost Consciousness

~$0.05–0.15 per 4-hour session (DeepSeek via OpenRouter).

The stack is free. You pay for:
- Foundry license ($50 one-time) *or* CozyVTT (free)
- Adventure modules ($15–50 each)
- Model API (~$5/mo typical)

No recurring platform fees. No per-seat licensing.

---

## Open Source, MIT

Do what you want. Attribution appreciated but not required.

The adventure modules you play are **not** included — you buy those from their publishers. This engine runs them; it doesn't redistribute them.

---

## What We Don't Do

- ❌ Generate adventures from scratch
- ❌ Replace human creativity
- ❌ Fudge dice
- ❌ Hide state
- ❌ Require cloud
- ❌ Lock you in
- ❌ Phone home
- ❌ Upsell

---

## What We Do

- ✅ Run published adventures faithfully
- ✅ Narrate with prose, not boxed text
- ✅ Voice NPCs with distinct personalities
- ✅ Track mechanics honestly
- ✅ Simulate the world offscreen
- ✅ Remember everything
- ✅ Run on your hardware
- ✅ Cost pennies per session
- ✅ Let you audit everything