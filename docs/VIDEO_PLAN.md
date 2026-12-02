# CollisionGuard — 5-minute oral-check video plan (lightning talk)

**Single narrator: Jash.** Other three members keep cameras ON and visible (the rubric
requires all members present/participating) — they don't need to speak. Hard 5:00 limit →
~750 words. Covers the four required aspects: Problem, Dataset, Metrics, Preliminary Results.
Every number is from the committed result files (`results/*.md`, `docs/RUN_FLASH50.md`) — don't
invent new ones.

## Slides / visuals (all in `results/teaser/`)
1. **Title + pipeline** — `collisionguard_teaser.png` (two agents, the note, the strict-success funnel). Carries Problem + Metrics.
2. **Dataset** — plain bullet slide (text below).
3. **Headline result** — `model_effects.png` (per-model note effect with CIs; the money shot).
4. **Mechanism** — the bottom strip of `collisionguard_teaser.png` (0% vs ~70% conflict by edit overlap).
5. **Method + next** — one bullet slide with the selector number.

~5 slides. Don't read tables aloud; point at the one number that matters. Advance the slide at each heading below.

---

## Script (one continuous narration by Jash; timings are targets)

### 0:00–0:45 — The Problem  [Slide 1]
"Teams are starting to run several coding agents in parallel on one codebase. We study the
hardest version: two agents each implement a different feature, in isolated containers, with
**no communication**. Their patches then have to merge and both still work — and today they
often don't: they edit the same code and conflict, or merge cleanly but break each other's
tests. Our question is whether a single **shared note of at most 150 words**, written by a
planner model *before* coding — telling each agent which files to own — makes both features
survive integration, and whether we can predict which task pairs that note will help."

### 0:45–1:30 — Dataset & Setup  [Slide 2]
"We use **CooperBench 0.0.29**, a benchmark of paired feature requests with hidden test
suites. From its 50-pair 'flash' subset we drop four Typst pairs that don't fit our container
memory, leaving **46 eligible pairs across 10 real repositories** — Flask's click and jinja,
Pillow, Outlines, and others. For each worker model we run **46 pairs × 2 conditions, note and
no-note, × 3 repetitions — 276 trials**. Agents run in isolated containers; all model
inference goes through **ASU's AI gateway**. We've run this across **five worker models**."

### 1:30–2:15 — Evaluation Metrics  [Slide 1, point at the funnel]
"Our primary metric is **strict joint success**: both patches apply, a plain merge is clean,
**and both hidden test suites pass** on the merged code — all four, or it's a zero. We report
the **paired effect**: per pair, success-with-note minus success-without, averaged, with a
**95% bootstrap interval that resamples whole repositories**. Infrastructure failures like
timeouts are counted as **missing, never as coding failures**. And we run each patch **alone**
on the base repo, so we can separate a real coordination failure from a model that just
couldn't write the feature."

### 2:15–3:30 — Preliminary Results: the effect  [Slide 3 = model_effects.png]
"Here's the headline, and it's the interesting part: the note's effect depends enormously on
the model. **DeepSeek gains +25 percentage points** in joint success, interval well above
zero. GLM **+8.7**, also significant. mimo and qwen3 are positive but noisy. And **Kimi — the
strongest coder — gets *worse*, −13 points**, significantly. One intervention, opposite signs."

### 3:30–4:15 — Preliminary Results: why  [Slide 4 = mechanism strip]
"Why? We traced it to **edit overlap**. When the two patches touch overlapping lines, about
70% of merges conflict; when they don't, **zero** — across 124 trials. The note helps exactly
as much as it pulls the agents' edits apart: DeepSeek's overlap drops 34 points; Kimi's barely
moves because it already stayed out of the way, and it even pays a **coordination tax** by
under-implementing to stay in bounds. Across all five models, a clean merge **never** breaks
correct code — every remaining failure is a capability failure, not an integration one."

### 4:15–5:00 — Our method & what's next  [Slide 5]
"So the right question isn't 'which pair is risky' but 'which pair would the note *change*.'
Our method, **CollisionGuard**, probes each agent's intended plan with and without the note,
before any code, and ranks pairs by the predicted change. Spending a note budget this way
beats random allocation by **+5.9 points on DeepSeek, with a confidence interval above zero,
and never picks a pair the note would hurt**. Next we extend the selector across all models
and add control conditions. Thanks."

---

## Cut these first if running long (in order)
1. The mimo/qwen3 sentence at 2:15 → "three more models span the middle."
2. The capability-vs-integration sentence at 3:30.
3. Compress 4:15 to: "CollisionGuard predicts, before coding, which pairs the note will help,
   and beats random note allocation by about 6 points on DeepSeek."

## Facts sheet (so no number is misquoted on camera)
- 46 pairs, 10 repos, 276 trials/model, 5 models run.
- Δ: DeepSeek +25.0 [16.1,36.2] · GLM +8.7 [2.7,13.3] · mimo +8.7 [−3.4,16.0] ·
  qwen3-6-35B +2.2 [−6.8,9.4] · Kimi −13.0 [−25.3,−1.8].
- Conflict: 0% with no overlapping hunks vs ~70% with (0/124).
- Selector (graded CPP, DeepSeek, 25% budget): **+5.9 pp vs random, CI [+0.7,+11.1], 0 harmed.**
- gpt-oss excluded (harness-incompatible), not a note result.
