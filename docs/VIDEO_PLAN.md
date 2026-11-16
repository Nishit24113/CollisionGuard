# CollisionGuard — 5-minute oral-check video plan (lightning talk)

Four speakers, cameras on. Hard 5:00 limit → ~750 words total. Covers the four required
aspects: Problem, Dataset, Metrics, Preliminary Results. Every number here is from the
committed result files (`results/*.md`, `docs/RUN_FLASH50.md`); don't invent new ones.

## Slides / visuals to show (all in `results/teaser/`)
1. **Title + pipeline** — `collisionguard_teaser.png` (two agents, the note, the strict-success funnel). One figure carries Problem + Metrics.
2. **Dataset** — a plain bullet slide (text below).
3. **Headline result** — `model_effects.png` (per-model note effect with CIs; the money shot).
4. **Mechanism** — reuse the bottom strip of `collisionguard_teaser.png` (0% vs 70% conflict by edit overlap).
5. **Method + next** — one bullet slide with the selector number (text below).

Keep it to ~5 slides. Do NOT read tables aloud; point at the one number that matters.

---

## Script (timings are targets)

### 0:00–0:45 — The Problem  *(Rhythm)*  [Slide 1]
"Teams are starting to run several coding agents in parallel on one codebase. We study the
hardest version: two agents each implement a different feature, in isolated containers, with
**no communication**. Their patches then have to merge and both still work. Today they often
don't — they edit the same code and conflict, or merge cleanly but break each other's tests.
Our question: does one **shared note of at most 150 words**, written by a planner model
*before* coding — telling each agent which files to own — make both features survive
integration? And can we predict which task pairs that note will actually help?"

### 0:45–1:30 — Dataset & Setup  *(Nishit)*  [Slide 2]
"We use **CooperBench 0.0.29**, a benchmark of paired feature requests with hidden test
suites. We take its 50-pair 'flash' subset; four Typst pairs don't fit our container memory,
so **46 eligible pairs across 10 real repositories** — Flask's click and jinja, Pillow,
Outlines, and others. For each worker model we run **46 pairs × 2 conditions (no note / note)
× 3 repetitions = 276 trials**. Agents run in isolated Docker or Apptainer containers; all
model inference is served through **ASU's AI gateway**. We've run this across **five worker
models** so far."

### 1:30–2:15 — Evaluation Metrics  *(Krish)*  [Slide 1, point at the funnel]
"Our primary metric is **strict joint success**: both patches apply, a plain `git merge` is
clean, **and both hidden test suites pass** on the merged code — all four, or it's a zero.
We report it as a **paired effect**: for each pair, success-with-note minus success-without,
averaged, with a **95% bootstrap confidence interval that resamples whole repositories**.
Crucially, infrastructure failures like timeouts are counted as **missing, never as coding
failures**. And we run each patch **alone** on the base repo, so we can tell a true
coordination failure from a model that just couldn't write the feature."

### 2:15–3:30 — Preliminary Results: the effect  *(Rhythm)*  [Slide 3 = model_effects.png]
"Here's the headline. The note's effect depends enormously on the model.
**DeepSeek-V4.1-Flash gains +25 percentage points** in joint success, interval well above
zero. GLM-5.3-Flash **+8.7**, also significant. mimo +8.7 and qwen3 +2.2 are positive but
noisy. And **Kimi — the strongest coder — gets *worse*, −13 points**, significantly. One
intervention, opposite signs. That variation is the interesting finding."

### 3:30–4:15 — Preliminary Results: why  *(Jash)*  [Slide 4 = mechanism strip]
"Why? We traced it to **edit overlap**. When the two patches touch overlapping lines, ~70% of
merges conflict; when they don't, **zero** — across 124 trials. The note helps exactly as much
as it pulls the agents' edits apart: DeepSeek's overlap drops 34 points, Kimi's barely moves
because it already stayed out of the way. And a model like Kimi pays a **coordination tax** —
it under-implements to stay in bounds. We also confirmed across all five models that a clean
merge **never** breaks correct code: every remaining failure is a capability failure, not an
integration one."

### 4:15–5:00 — Our method & what's next  *(Jash)*  [Slide 5]
"So the right question isn't 'which pair is risky' but 'which pair would the note *change*.'
Our method, **CollisionGuard**, probes each agent's intended plan with and without the note —
before any code — and ranks pairs by the predicted change. Spending a note budget this way
beats random allocation by **+5.9 points on DeepSeek, with a confidence interval above zero,
and never picks a pair the note would hurt**. Next we extend that selector across all models
and add control conditions. Thanks."

---

## One-line fallbacks if running long (cut in this order)
1. Drop the mimo/qwen3 sentence in 2:15 (just say "three more models span the middle").
2. Drop the capability-vs-integration sentence in 3:30.
3. Merge 4:15 into one sentence: "CollisionGuard predicts, before coding, which pairs the
   note will help, and beats random note allocation by ~6 points on DeepSeek."

## Facts sheet (so nobody misquotes on camera)
- 46 pairs, 10 repos, 276 trials/model, 5 models run.
- Δ: DeepSeek +25.0 [16.1,36.2] · GLM +8.7 [2.7,13.3] · mimo +8.7 [−3.4,16.0] ·
  qwen3-6-35B +2.2 [−6.8,9.4] · Kimi −13.0 [−25.3,−1.8] (Kimi interim→final, J).
- Conflict: 0% with no overlapping hunks vs ~70% with (0/124).
- Selector (graded CPP, DeepSeek, 25% budget): **+5.9 pp vs random, CI [+0.7,+11.1], 0 harmed.**
- gpt-oss excluded (harness-incompatible), not a note result.
