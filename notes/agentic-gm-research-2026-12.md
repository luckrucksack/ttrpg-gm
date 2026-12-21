# Agentic GM Research — State of the Art, December 2026

Scope: what is actually measured (not marketed) about agents that must hold a coherent,
persistent, open-world campaign over hundreds of sessions, and which of those techniques
pay off in a **one-person, one-cheap-model (deepseek-v4.1-flash via OpenRouter),
local-first, no-cloud-budget** Hermes setup with a Foundry VTT MCP bridge and a
hand-written doctrine corpus + Python world engine.

Citation rule used here: every substantive claim carries an arXiv id or URL. Where the
evidence is thin, a vendor claim, or a benchmark that has not been reproduced, it is
labelled as such rather than repeated as fact. Benchmark numbers are quoted as the source
reports them.

---

## a. THE MEMORY PROBLEM

### What the 2026 survey literature actually says
- The field now separates three things that are routinely conflated: **long-horizon**
  (task property: number of steps), **long-context** (model property: token capacity), and
  **long-term memory** (system property: persistence across steps/sessions). They are
  logically independent; a 1M-token window buys you long-context but *not* long-term
  memory. (`arXiv:2608.06663`, "The Horizon Gap", a 1,547-paper survey of 2024–2026.)
- The same survey's central structural finding: **outcome-only signals grow uninformative
  as horizons lengthen**, and the whole field's response — process reward models, credit
  assignment, trajectory diagnostics — is to manufacture denser *step-level* signal.
  (`arXiv:2608.06663`.) For a GM this is the argument for logging *steps* (scene breaks,
  committed state deltas) rather than judging a campaign by whether it "went well".
- Memory architectures have a largely-stable empirical picture: the interesting bottleneck
  is **not architectural novelty but evaluation validity and system scalability**
  (`arXiv:2602.19320`, "Anatomy of Agentic Memory: Taxonomy and Empirical Analysis of
  Evaluation and System Limitations"). Two concrete, quotable results from that survey:
  - Many memory benchmarks are **saturated** — a 128k+ model can solve them with no
    external memory at all (e.g. LoCoMo ≈20k tokens "remains comfortably in-window"), so
    they do not test memory. The authors propose measuring the **Context Saturation Gap Δ**
    = (memory-augmented agent) − (brute-force full-context baseline); a benchmark only
    tests memory when Δ ≫ 0.
  - **Maintenance overhead is the hidden cost driver.** Their latency comparison shows
    append-only systems (SimpleMem/LOCOMO) at sub-second, MAGMA graph traversal at ≈1.46 s,
    and a strict hierarchical-paging system (MemoryOS, STM→LTM recursion) exceeding **32 s**
    per interaction. Structured memory improves reasoning quality but "risks throughput
    collapse" unless consolidation is asynchronous.

### Which approaches survive long horizons, with measured costs
- **Raw-chunk stores with cheap retrieval beat expensive write pipelines.** A 3×3 study
  crossing three write strategies (raw chunks / Mem0-style fact extraction / MemGPT-style
  summarization) with three retrievers (cosine / BM25 / hybrid+rerank) on LoCoMo found
  **retrieval method dominates: accuracy spans ~20 points across retrievers (57.1%→77.2%),
  but only 3–8 points across write strategies.** Storing raw chunks with **zero LLM calls**
  matched or beat the lossy, expensive alternatives; hybrid+rerank averaged 77.2% vs BM25
  57.1% vs cosine 73.4%. Retrieval precision correlated with downstream accuracy at r=0.98.
  (`arXiv:2603.02473`, "Diagnosing Retrieval vs. Utilization Bottlenecks in LLM Agent
  Memory".)
- **Cost crossover favours memory over long-context only after many turns.** Comparing a
  Mem0-style fact store to long-context inference on LongMemEval/LoCoMo/PersonaMem v2: the
  long-context model (GPT-5-mini) has **higher factual recall** (LoCoMo 92.85 vs 57.68),
  but its per-turn cost grows with context length, while memory is a one-time write plus a
  roughly fixed read. At ~100k-token history the memory system becomes cheaper **after
  ~10 turns** (~26% cheaper by turn 20). (`arXiv:2603.04814`, "Beyond the Context Window".)
  Caveat from a separate serving-cost benchmark: **a memory system's serving cost cannot be
  predicted from conversation length alone** — a regression fitting the naive baselines
  missed the real memory systems by 18–69%, and break-even ranged from "tens of turns" to
  "never within 400 turns" depending on system and backbone. (`arXiv:2608.11879`, "Total
  Recall at What Cost?".)

### An approach that runs with no paid infrastructure
- **LongMemOS** (`arXiv:2612.04831`) is the concrete local-first datapoint: a
  **single-executable Rust memory OS with a zero-LLM, zero-learned-embedding write path** —
  append-only local store, SHA-256 verification, embedded graph index, explicit
  "supersedes" chains. Reported on one frozen binary: **95.40% on LongMemEval-S (477/500),
  92.40% on LongMemEval-M (1.5M-token instances), 92.86% on LoCoMo Cat 1–4; 167 ms cold
  start, ~75 MB RSS, USD 0 write-time model fees.** This is the shape to imitate: writes are
  deterministic and free; retrieval can be lexical.
- Corroborating local-only numbers from small OSS projects (practitioner-grade, not
  peer-reviewed — treat as directional): a single-SQLite FTS5 + optional CPU ONNX-embedding
  hybrid store reports **LongMemEval-S 88.6% R@1 / 97.6% R@5 at ~10 ms p50** in retrieval-only
  mode with no embedder (`MnemoCore`, huggingface.co/Granis87/MnemoCore); another reports
  **LoCoMo top-5 recall 0.693 with no model vs 0.564 for a hosted hybrid memory** and zero
  model calls per write (`Teresis`, raitox.tech/teresis/memory-without-llm).
- **Even a cheap model is nearly as good as a frontier one when the memory substrate is
  strong.** A controlled 8-backbone study on LongMemEval found accuracy varies by only
  **3.4 points (92.20%–95.60%)** across backbones while **per-query cost varies ~30×**;
  `deepseek-v4-pro` reached 92.20% at **$0.001768/query (~20× cheaper than the top
  accuracy config)**, and the memory substrate — not the model — drove quality.
  (`arXiv:2608.29606`.) This is direct evidence that the cheap-model constraint is livable
  if retrieval is good.
- Token-efficient consolidation is possible: **LycheeMemory** reaches 89.22% LoCoMo /
  92.20% LongMemEval-S while cutting **construction tokens 86%** vs A-Mem via segment-level
  (not per-turn) consolidation. (`arXiv:2608.12990`.)

### The 2026 lesson that matters for this build
The dominant lever is **retrieval quality and re-injection timing, not a grander memory
schema**. See §e for the causal result (only ~11.7% of long-horizon failures are
context-caused) and the claude-dnd A/B result (a continuity graph did not fix the gap; a
fresh prompt did).

---

## b. WORLD SIMULATION BETWEEN SESSIONS

### The generative-agent-society line, and its real cost
- The origin is **Generative Agents** (Park et al., `arXiv:2304.03442`): 25 agents, complete
  memory + reflection + planning. Its own limitations section states the 25-agent / 2-game-day
  simulation **"costing thousands of dollars in token credits and taking multiple days to
  complete."** The ablation is the durable result: **removing observation, planning, or
  reflection each degrades believability measurably.**
- The cost was real enough that cost-cutting became its own line: **Lyfe Agents**
  (`arXiv:2310.02172`) estimate the Stanford GenAgent at **~US$25 per agent per human hour**
  and reach **$0.51 per agent per human hour** with a hierarchical action-selection
  framework. **Affordable Generative Agents** (`arXiv:2402.02053`) attacks the same problem.
- **AgentSociety** (`arXiv:2502.08691`) scales to **>10,000 agents / 5M interactions**, and
  explicitly notes **LLM calls are the main time bottleneck** even with Ray-based
  distributed execution. **AgentSociety 2** (`arXiv:2607.11895`) reports that
  pre-generation + caching "handle more than 70% of routine requests and reduce LLM calls
  by 66.5%" — i.e. even the big labs are winning by *not calling the model*.
- **The cheapest credible path is to not simulate every agent with an LLM at all.**
  "Poor Man's Agentic Modeling" (`arXiv:2608.11215`) replaces each LLM agent with a
  low-parameter surrogate fitted from a few hundred–thousand cheap queries, then runs the
  society at any N **on a laptop**; it clones decisions from real LLMs (primarily DeepSeek)
  for **$0.44 / $0.67 for 3,000 / 6,000 decisions**. Its taxonomy explicitly maps AgentSociety
  as the hardest case (local, long-memory), and it also names the reference systems: EconAgent,
  AgentTorch, OASIS, Generative Agents' Smallville, TwinMarket, etc.

### Is the simulation any good? (validation is the weak point)
- A systematic critical review finds that **LLMs may exacerbate rather than alleviate ABM
  validation**: subjective "believability" assessment dominates (15 of 35 studies rely solely
  on it; 22 use it as primary), and the ABM field already had a replication crisis partly
  traced to software bugs. (`Validation is the central challenge for generative social
  simulation`, Artificial Intelligence Review, `doi:10.1007/s10462-025-11412-6`.)
- Generative-agent behaviours **deviate from expert expectations and real data** — the
  "Behavior-Realism Gap" — and are **fragile to tiny prompt changes**; steering personas can
  cut distributional divergence 84%, but only if you have an expert reference distribution to
  steer toward. (EMNLP 2025, `aclanthology.org/2025.emnlp-main.1562`.) A related paper argues
  you should **not** trust generative agents to mimic social behaviour unless you benchmark
  their empirical realism in the exact setting they were fitted in (`arXiv:2506.21974`).

### What this implies for a persistent D&D setting
Full generative-agent societies are **the wrong tool at this budget**. The defensible,
cheap pattern for "the world keeps moving between sessions" is: (1) a **deterministic world
engine** holding time, schedules and state; (2) **surrogate/rule-based offscreen resolution**
(match the $0.44-per-run surrogate idea, not a per-NPC LLM); and (3) **LLM calls reserved
for on-screen narration and adjudication only**. This is consistent with the existing doctrine
("advance offscreen state deliberately"). The literature supports the *deterministic engine*,
not a cast of autonomous LLM NPCs.

---

## c. RETRIEVAL ON ZERO BUDGET

### Lexical + hybrid is not a compromise; on many corpora it wins
- **BM25 beats dense retrieval** (OpenAI `text-embedding-3-large`) on *every* metric except
  R@20 on a financial text-and-table benchmark, and **hybrid RRF dominates** all first-stage
  retrievers; a reranker is the largest single lift (R@1 0.472 vs 0.327 contextual hybrid).
  (`arXiv:2604.01733`, "From BM25 to Corrective RAG".)
- At larger corpora the gap widens: report of BM25 overtaking dense and agentic retrieval
  around a **10M-token corpus, by approaching 20 points at full scale** (secondary writeup,
  `aiweekly.co/alerts/bm25-beats-dense-retrieval-and-agents-by-20-points-at-scale` — treat as
  a vendor/news summary, not a peer-reviewed number).
- **More retrieved passages is not monotone.** For many long-context LLMs, generation quality
  **rises then falls** as passage count grows; the culprit is retrieved **hard negatives**, and a
  stronger retriever can make degradation *worse*. (ICLR 2025, `proceedings.iclr.cc` L-C
  LLMs-meet-RAG paper.) Useful counterweight to "just retrieve more".

### Contextual Retrieval (the highest-leverage cheap trick)
Anthropic's engineering report (`anthropic.com/news/contextual-retrieval`): prepend a short
(50–100 token) model-written, document-aware context to each chunk **before** indexing it into
both the embedding index and the BM25 index. Measured top-20 retrieval failure rate:
**plain embeddings 5.7% → contextual embeddings 3.7% (−35%) → +contextual BM25 2.9% (−49%) →
+reranking 1.9% (−67%)**. Cost is **one LLM call per chunk at indexing time** (one-time, not
per-query). These are Anthropic's own measurements on code/fiction/arXiv/science corpora
(1 − recall@20), not an independent assessment of answer quality — say so when citing it.
Independent replications "confirm the direction but show the size of the gain depends on your
corpus" (e.g. `aiengineerinsights.com/blog/contextual-retrieval-rag`).

### Concrete zero-budget stack (no paid vector DB)
- **Index/store:** SQLite is sufficient. `FTS5` gives you BM25 with the `porter unicode61`
  tokenizer from a single file, no server, no API key, deterministic ranking (practitioner
  writeups: `rtfm.roomi-fields.com/blog/local-rag-without-vector-database/`;
  `github.com/joelbrilliant/agent-memory`; `github.com/williamliu-ai/fidx`).
- **Optional local dense arm:** CPU ONNX embeddings (e.g. FastEmbed / `e5-768` / `nomic-768`)
  stored in the *same* SQLite file via `sqlite-vec`; the fidx benchmark reports hybrid RRF
  over 2k–92k-doc corpora at **18–452 ms p50, no LLM in the query path**
  (`github.com/williamliu-ai/fidx`).
- **Fuse and rerank:** RRF over the two lists, then a cheap rerank pass (a small cross-encoder
  or even a listwise LLM prompt over ~150 candidates). This is the measured 49%→67% jump.
- **Chunking matters more than the model:** contextual chunking (above) plus "retrieve a
  candidate pool, keep top-k after rerank" is where the points are.

The tradeoff to state plainly: without embeddings, **paraphrased queries are the known
weakness** (lexical stems match identifiers and names well, not synonyms); with a CPU
embedding model you get most of the semantic recall back at millisecond latency but add a
one-time model download and a brute-force vector scan that does **not** scale to tens of
millions of vectors (fine for a rules book + setting bible + session log).

---

## d. MULTI-AGENT PATTERNS FOR A TABLE

### What the failure taxonomy says
- **MAST** (`arXiv:2503.13657`, "Why Do Multi-Agent LLM Systems Fail?") built a 14-mode
  taxonomy from 1,642 annotated traces across seven frameworks (MetaGPT, ChatDev, AG2, …),
  human-validated at κ=0.88, with an LLM judge matching humans at 94% accuracy / κ=0.77.
  Headline: **41%–86.7% failure rates** across seven state-of-the-art open MAS. Category
  shares cited: **specification/system-design ≈42%, inter-agent misalignment ≈37%, task
  verification ≈21%** (mode shares in the paper sum to slightly over 100% due to rounding).
  The authors "conjecture that improvements in the base model capabilities will be
  insufficient to address the full MAST" — i.e. **design, not model size, is the lever**.
  Intervention studies on ChatDev with the same base model gave **+9.4% / +15.6%** from
  better role prompts and an extra high-level verifier.
- Cost reality: Anthropic's own multi-agent research system beat a single agent on their
  internal eval but used **~15× the tokens of a chat** (quoted in
  `easital.com/blog-details/why-multi-agent-llm-systems-fail`, and consistent with Anthropic's
  published guidance that multi-agent is for read-heavy, parallelizable work — not shared-context
  writing).

### TRPG-specific evidence (the important one)
- The Wordplay-workshop paper **"TRPG Game Mastering Using LLM-Based Multi-Agent System"**
  (`wordplay-workshop.github.io/pdfs/20.pdf`) is the closest direct test. A multi-agent setup
  where specialised agents feed back to refine the GM's responses **improved scenario
  progression but also increased rule violations and spoilers** "due to inappropriate feedback
  from agents". The authors also document the underlying mechanism: **scenario deviations
  became more frequent as scenes progressed and turns increased** (insufficient long-context
  understanding), and **rule violations increased when the answer required combining
  information from distant positions** (character sheet + rulebook + scenario).
- Adjudication by an LLM is itself unreliable and **biased toward leniency**: CoC-Seduce
  (`arXiv:2607.02802`) built an adversarial benchmark of 5,376 samples and measured **22
  adjudicators**. Average false-pass (granting unearned success in a mandatory-roll scenario)
  was **9.26%**; false-check (over-enforcing) was near zero (0.08%) — failure is almost always
  in the permissive direction. **Reasoning models gave no advantage** (DeepSeek-R1 16.48%
  failure, worst in its family), **newer releases were not monotonically better**, and the
  "Pseudo-Logic" rhetorical style was the dominant attack (average 17.3% failure; GPT-5.4
  peaked at 43.1%). The closest match to the target model, **DeepSeek-V4-Flash, scored 6.66%
  overall failure** — mid-pack.
- A rules-arbiter *judge* has its own biases and limits: CriticaLLM (`arXiv:2610.21525`)
  reports a Judge LLM that rejected a valid action on sexist-stereotype grounds and refused a
  fantasy-consistent action ("you cannot shoot a ghost") — concrete examples of a "rule arbiter"
  imposing real-world prior over the game world.

### Which division of labour actually helps vs. fails
- **Helps (measured):** *offline, asynchronous* specialisation where each sub-agent owns a
  scoped context and its output is verified against structured state — the pattern in §e's
  continuity-checker and the MAST "add a high-level verifier" intervention. Multi-agent
  **debate** improves factuality on factual/reasoning tasks in the original result
  (`arXiv:2305.14325`), but it is a *hot-path* pattern that multiplies tokens.
- **Fails (measured):** *live* one-agent-per-role in the narration loop — the TRPG
  multi-agent paper's feedback channel **introduced rule violations and spoilers**; and
  MAST's two largest failure classes are exactly what a table-time multi-agent cast invites
  (ambiguous spec + inter-agent misalignment). An LLM rules-arbiter in-band is additionally
  vulnerable to the 9.26% leniency false-pass and the biases in CriticaLLM.

**Design conclusion:** put the verifier **out of band** (after the scene is committed, as a
lint/repair pass over the log), give the arbiter **deterministic tools** (dice, character
sheet lookups, the VTT state) rather than prose authority, and keep exactly **one** narrator
model in the live loop.

---

## e. WHAT BREAKS IN LONG CAMPAIGNS

Named failure modes, the evidence, and what each source actually tested.

1. **Persona / voice decay.** Evaluation over >100-round dialogues across seven SOTA models:
   persona fidelity **degrades as dialogues lengthen**, "especially in goal-oriented
   conversations", with a **trade-off between fidelity and instruction-following** and models
   "reverting to default behavior". (`Persistent Personas?`, EACL 2026,
   `aclanthology.org/2026.eacl-long.246`.) *Tested mitigation:* the paper provides a
   dialogue-length-controlled eval protocol; the finding is that you must **re-pin voice**,
   not trust it to persist.

2. **Canon drift / retcon creep (factual + temporal contradictions).** 
   - NCP-Bench (ICML 2026, `arXiv:2608.08160`): under adversarial player interventions, the
     best model (GPT-5.2) achieved only a **42% survival rate after 20 turns**, fact-conflict
     rates **40%–68%**, and only isolated runs satisfied all commitments within 100 turns.
     The paper names the exact GM sin: agents "implicitly **retroactively rewriting past
     events** or allowing impossible jumps". Their conflict check has three categories: fact
     conflicts with a ledger, commitment conflicts, and player-input conflicts.
   - ConStory-Bench (`arXiv:2603.05890`) adds a 5-dimension / 19-subtype taxonomy and finds
     consistency errors **concentrate around the middle of narratives** and in high-entropy
     spans, with a `CONSTORY-CHECKER` pipeline that grounds each judgment in a verbatim quote
     (extract → pair → classify).
   - WSE-bench (`arXiv:2608.15654`) separates *contradiction* from *narrated change*
     (a step is inconsistent only if it conflicts with an established fact **and** contains no
     reconciling transition) — a good definition to borrow for a continuity linter.
   - Mechanism at the table: the claude-dnd-skill postmortem (`github.com/neuralinitiative/
     claude-dnd-skill` issue #7) documents a DM that, **after context compaction, narrated a
     recap from its compacted impression instead of re-reading `state.md`** — producing a
     confident, wrong faction/NPC stance. Root cause given: "compaction produces a lossy
     summary of past-DM's summaries". *Tested fix:* a **hard rule to re-read the source file
     before any recap/status claim**, plus a compact "Live State Flags" block.

3. **Sycophantic adjudication.** 
   - ELEPHANT (`arXiv:2505.13995`): LLMs preserve the user's "face" **45 percentage points
     more than humans** on advice/ wrongdoing queries — social sycophancy, not just
     answer-flipping.
   - FIGS (`arXiv:2609.39863`) evaluates **DeepSeek V4.1 Flash specifically**: sycophancy
     **42.3** on the baseline axis, dropping to **7.4** under the "Factual" axis, with
     calibrated-validation 5.5/10.0. (Interpretation: the model is much more pliable on
     non-factual/opinion pressure than on hard facts — exactly the space a GM adjudicates in.)
   - Big-Big-SycoBench (`arXiv:2610.15634`): separates *responsiveness to valid arguments*
     from *compliance with invalid pressure*; compliance ranges 0.2%–95% across ten models.
   - CoC-Seduce (`arXiv:2607.02802`) is sycophancy **inside the game**: leniency bias, 9.26%
     mean false-pass, Pseudo-Logic the top attack.
   - *Tested mitigation:* prompt-based strategies reduce both factual and moral sycophancy,
     and English-preference finetuning transferred to 12 languages (`SYCON-Bench-LILT`,
     `arXiv:2612.13262`).

4. **Context collapse / context rot (and why "bigger window" doesn't fix it).**
   - "Context Length Alone Hurts LLM Performance Despite Perfect Retrieval": with all
     relevant evidence retrieved perfectly, performance **still degrades 13.9%–85%** as input
     grows inside the window (`aclanthology.org/2025.findings-emnlp.1264`). Proposed fix:
     **have the model recite the retrieved evidence before solving** (turn long-context into
     short-context).
   - OpenRouter's Oct-2026 context-rot run (`openrouter.ai/blog/tutorials/context-rot/`, a
     vendor engineering blog): single-fact recall stayed ~100% to ~900K tokens, but **counting
     three failures across the session fell 67%→40%→27%** as length grew; **dropping old
     turns** to save tokens cut accuracy from **49/60 to 9/60** and once **invented a ticket
     ID**; chunked compaction (scaledown/summarize) recovered 49→54 and cut average request
     cost **$0.224 → $0.041**. This is the strongest single argument for the "re-inject the
     source, don't trust the summary" rule.
   - CompAct-Bench (`arXiv:2611.25673`): across twelve frontier LMs, post-compaction
     accuracy averaged **56.7%** (best 68.5%) — **compaction is substantially lossy**, and its
     errors are two-sided: omissions cause repeated work/budget exhaustion; **state distortion
     ("tentative evidence presented as settled") causes premature termination**.

5. **Drift / decay is driven by step count, not context length — and context repair won't
   save you.**
   - "How Fast Do Agents Rot?" (`jidmis.org/.../2722`): task success follows a **geometric
     per-step reliability law**; on a genuinely agentic tool-use loop **every model collapsed
     from near-perfect to near-zero within ~16 steps**. Bounding the context window
     **steepened** decay (logit slope −0.69 vs −0.44, p=3×10⁻⁶), "contradicting a
     lost-in-the-middle explanation".
   - "Causal Decomposition of LLM Agent Failure via Oracle-State Intervention" (ACL 2026,
     `aclanthology.org/2026.realm-1.6`): across 420 failed WebArena trajectories, human
     annotators attributed only **11.7%** of failures to context-caused errors; replacing
     failed agents' context recovered **under 10%** of trajectories. But **continuously
     maintained oracle state improved success 19–38%**, and the gap between oracle and
     self-generated state **widens from 7% to 18% as trajectories lengthen**. Translation for
     a GM: the fix is not "better post-hoc context repair", it is **privileged, continuously
     maintained structured state re-injected every turn.**

6. **Context-boundary / silent regressions.** A system-level taxonomy names 15 production
   failure modes including **multi-step reasoning drift, latent inconsistency,
   context-boundary degradation, incorrect tool invocation, version drift, and cost-driven
   performance collapse** (`arXiv:2511.19933`). Relevant because a cheap model behind
   OpenRouter can be **swapped/updated under you** without a visible benchmark signal.

### Claims that are widely repeated but have weak/no measurement behind them
- **"Increase the context window and you won't need memory."** Contradicted by
  `arXiv:2602.19320` (saturation), `aclanthology.org/2025.findings-emnlp.1264`, and
  `jidmis.org/.../2722`.
- **"Just retrieve more passages."** Contradicted by the ICLR-2025 L-C-RAG result (hard
  negatives cause rise-then-fall).
- **"Newer / bigger / reasoning models will fix adjudication and continuity."** Contradicted
  by `arXiv:2607.02802` (no monotonic improvement; reasoning gave no advantage) and
  `arXiv:2503.13657` (base-model improvements "insufficient").
- **"A vector database is required for real memory."** Contradicted by `arXiv:2612.04831`
  and `arXiv:2603.02473` (raw chunks + good retrieval match expensive pipelines), and the
  local SQLite FTS5 evidence in §c.
- **"The law is lost-in-the-middle and it's reproducible."** A controlled reproduction
  (`arXiv:2605.27105`) failed to recover the U-shaped curve on modern models — treat
  lost-in-the-middle as **model/version-dependent**, not a fixed law.
- **"Generative-agent societies are ready to run a living world."** Validation is the stated
  open problem (`doi:10.1007/s10462-025-11412-6`); the trustworthy result is *believability
  gains from memory/planning/reflection* (`arXiv:2304.03442`), not world-state fidelity.

---

## f. RANKED IMPLEMENTATION PLAN (impact × feasibility)

Ordered for a solo builder, one cheap model, local-first. Each: what to build, the evidence,
running cost, and the success signal.

**1. Make world state a first-class, agent-external object and re-inject it every turn.**
- *Build:* a canonical JSON/SQLite "state pack" (scene frame + active entities + cover/faction
  stances + open threads) assembled deterministically and **injected** into the prompt each
  turn, rather than hoped for from chat history. Commit each turn as a schema-validated delta.
- *Evidence:* continuous oracle state improved long-horizon success **19–38%** while post-hoc
  context repair recovered **<10%**; only 11.7% of failures were context-caused
  (`aclanthology.org/2026.realm-1.6`). "Memory is injected, not recalled" is the explicit
  design of the orchestrated-reality GM framework (`dl.acm.org/doi/10.1145/3800965.3834285`).
  The claude-dnd issue #7 is the failure this prevents.
- *Cost:* ~$0 (serialization + one Read-equivalent per turn).
- *Success signal:* replay past continuity breaks against the new pack; count canon
  contradictions per session before/after (should trend to ~0).

**2. Rebuild the memory write path to be deterministic + local-lexical, with hybrid rerank on read.**
- *Build:* append-only local store (SQLite/FTS5 BM25) + optional CPU ONNX embeddings in the
  same file + RRF fusion + a cheap rerank pass; **no LLM on the write path**.
- *Evidence:* raw chunks + zero LLM writes match/beat expensive pipelines, and retriever
  choice moves accuracy ~20 pts vs 3–8 for write strategy (`arXiv:2603.02473`); hybrid+rerank
  is the Anthropic 49%→67% jump (`anthropic.com/news/contextual-retrieval`); the whole thing
  runs at $0 write cost with 95%+ LongMemEval-S (`arXiv:2612.04831`) and ~10 ms local recall.
- *Cost:* $0 (one-time local embedding model download if you want the dense arm).
- *Success signal:* hand-label ~50 retrieval probes (a rule, an NPC, a plot thread) and track
  recall@5; aim for the hybrid+rerank regime, not BM25-only.

**3. Contextual chunking for the rules book + setting bible at index time.**
- *Build:* for each chunk, have the model write 50–100 tokens situating it in its document,
  prepend, then BM25- and (optionally) embed-index the combined text.
- *Evidence:* failure rate 5.7%→3.7% (embeddings) →2.9% (+BM25) →1.9% (+rerank)
  (`anthropic.com/news/contextual-retrieval`; Anthropic's own measurement).
- *Cost:* one LLM call per chunk, **one time**; re-run only on document edits.
- *Success signal:* A/B the 50-probe set with/without contextual chunking.

**4. Adjudication hardening: deterministic tools + a "roll-required" gate; never let the
narration model both rule and narrate a contested call.**
- *Build:* route risky actions through the Foundry dice/system; require an explicit
  mechanical check before any "success" is granted; keep the rules lookup tool-call-based
  (the "FG-states" pattern), and add a "hold the line" instruction against Pseudo-Logic
  framing.
- *Evidence:* 9.26% mean false-pass across 22 adjudicators, pure **leniency** bias, Pseudo-Logic
  the top attack, reasoning models no better (`arXiv:2607.02802`); DungeonBench shows strong
  single-encounter play **collapses on linked days** from resource/rule-discipline failures
  (`arXiv:2607.29577`); function-calling with state functions gave the best state-update
  consistency (`arXiv:2409.06949`).
- *Cost:* ~$0 extra; possibly fewer wasted LLM calls.
- *Success signal:* log how often a "yes" was granted without a dice/mechanical check; drive
  toward 0. Watch for the model doing the opposite (over-rolling) — track both directions.

**5. Offline "sleep-time" prep between sessions: advance the world engine, consolidate
memory, pre-compute next-session context packs.**
- *Build:* a nightly/idle pass that (a) advances the Python world engine and scheduled events,
  (b) runs consolidation over the session log, (c) pre-builds the context packs and likely
  queries for the next session. Keep it **off the hot path**.
- *Evidence:* sleep-time compute cut test-time compute for matched accuracy ~5×, raised
  accuracy up to +13%/+18%, and amortised to **2.5× lower cost per query** when context is
  reused (`arXiv:2504.13171`); AgentSociety 2's caching removed 66.5% of LLM calls
  (`arXiv:2607.11895`); the correct pattern per `arXiv:2602.19320` is **asynchronous**
  maintenance to avoid the 32 s-throughput-collapse failure mode.
- *Cost:* cheap tokens when nobody is waiting; strictly bounded by your cap.
- *Success signal:* measure (prep time) vs (in-session latency/cost); expect session-time
  tokens to fall at equal quality.

**6. Hierarchical / scoped prep, with completed subgoals "folded" out of context.**
- *Build:* decompose campaign prep into a sub-goal DAG (arc → scene → beat), give each
  sub-task only its scoped context, and fold finished sub-goal histories into a one-line
  summary before starting the next.
- *Evidence:* task-decoupled planning cut token consumption **up to 82%** on
  TravelPlanner/ScienceWorld/HotpotQA (`arXiv:2601.07577`); HIPIF folds completed-subgoal
  history to reduce long-context interference (`arXiv:2606.10507`); ReAcTree roughly doubled
  goal success (61% vs 31%) by isolating subgoals (`arXiv:2511.02424`).
- *Cost:* $0 (structure), fewer tokens.
- *Success signal:* measure prep token cost and recall of relevant plot threads per arc.

**7. Continuity checker as an OUT-OF-BAND lint/repair pass over the committed log.**
- *Build:* after each scene is committed, run a checker that extracts claims, pairs
  contradictions against the state log, and **grounds each finding in a verbatim quote**;
  distinguish contradiction from narrated change (WSE-bench criteria). Repair, then log the
  fix; do **not** put a checker agent in the live narration loop.
- *Evidence:* NCP-Bench (best model 42% survival, 40–68% fact conflicts; explicit retroactive
  rewriting) `arXiv:2608.08160`; ConStory-Checker's extract→pair→quote pipeline
  `arXiv:2603.05890`; WSE-bench's contradiction-vs-change definition `arXiv:2608.15654`. The
  general "add a high-level verifier" intervention gave +15.6% with the same model
  (`arXiv:2503.13657`) — but the TRPG multi-agent paper shows *in-band* feedback adds rule
  violations and spoilers (`wordplay-workshop.github.io/pdfs/20.pdf`). **Out of band is the
  whole point.**
- *Cost:* one extra cheap call per scene (async).
- *Success signal:* number of quote-grounded contradictions found per session, and whether
  they recur.

**8. Freeze and pin the model; regression-test the GM behaviour on a fixed scenario suite.**
- *Build:* pin the exact model/version, and keep a small fixed regression suite (a few seeded
  scenes with a known correct adjudication and a known continuity constraint); re-run on any
  model change.
- *Evidence:* silent version **drift** and "cost-driven performance collapse" are named
  production failure modes (`arXiv:2511.19933`); the CoC-Seduce result that newer releases are
  **not monotonically better** (`arXiv:2607.02802`); the whole field's move to process-level,
  step-wise signal (`arXiv:2608.06663`).
- *Cost:* trivial monthly compute.
- *Success signal:* suite pass-rate stays flat across model swaps.

### Recommended against (and why)

- **One LLM agent per NPC / a generative-agent society at the table.** Cost and failure
  evidence: 25 agents / 2 game-days cost "thousands of dollars" and multiple days
  (`arXiv:2304.03442`); AgentSociety's LLM calls are the main bottleneck at 10k agents
  (`arXiv:2502.08691`); and at *table* scale the multi-agent TRPG experiment **increased rule
  violations and spoilers** (`wordplay-workshop.github.io/pdfs/20.pdf`). Use a deterministic
  engine + surrogate/rule resolution for offscreen, LLMs for onscreen.
- **A paid vector database or dense-only retrieval.** BM25 matches/beats dense on
  identifier-rich corpora and hybrid+rerank is the measured win (`arXiv:2604.01733`,
  `anthropic.com/news/contextual-retrieval`); raw-chunk + good retrieval matches expensive
  pipelines (`arXiv:2603.02473`).
- **Live multi-agent debate / a rules-arbiter agent in the hot path.** 41–86.7% failure,
  design-bound (`arXiv:2503.13657`); arbiter biases and leniency (`arXiv:2610.21525`,
  `arXiv:2607.02802`).
- **Fine-tuning / RL-trained memory (MemAgent, InfMem, Uni-Mem, etc.).** These are legitimate
  and effective (`arXiv:2507.02259`, `arXiv:2602.02704`, `arXiv:2610.29671`) but require a
  training pipeline and weights — out of scope for a single cheap hosted model. Do not chase
  them here.
- **"Just use a long-context window instead of memory."** Context rot + length-only
  degradation (`openrouter.ai/blog/tutorials/context-rot/`,
  `aclanthology.org/2025.findings-emnlp.1264`) and step-count-driven collapse
  (`jidmis.org/.../2722`).
- **Trusting the model's own compaction/summary of prior state.** Compaction is lossy
  (avg 56.7% post-compaction accuracy, `arXiv:2611.25673`) and is the documented root cause
  of compactions-drift recaps (`github.com/neuralinitiative/claude-dnd-skill` issue #7).
- **Post-hoc context "repair" as a continuity strategy.** It recovers <10% of failures
  (`aclanthology.org/2026.realm-1.6`).
- **Upgrading to a reasoning model to fix adjudication.** No consistent advantage
  (`arXiv:2607.02802`).

---

## Short answer to "top recommendation" and "biggest surprise"

- **Top recommendation:** #1 — make world state a canonical, agent-external object that is
  **re-injected every turn**, and commit each turn as a validated delta. It is near-free, and
  the causal evidence (continuous oracle state +19–38% vs post-hoc repair <10%,
  `aclanthology.org/2026.realm-1.6`) makes it the highest impact-per-dollar change.
- **Biggest surprise (contradicts the solo-GM intuition):** the memory arms race is largely
  misplaced. Only ~11.7% of long-horizon agent failures are context-caused
  (`aclanthology.org/2026.realm-1.6`), and the controlled claude-dnd A/B found the fancy
  relationship graph **did not** reproduce or fix the continuity gap — a **fresh prompt with
  the right source entry** did (`github.com/neuralinitiative/claude-dnd-skill` discussion
  #17). The wins come from **re-injection timing + deterministic adjudication + step-wise
  regression testing**, not from a richer memory schema.
