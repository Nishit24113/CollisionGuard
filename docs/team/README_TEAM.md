# CollisionGuard — team briefing (read this first)

_Last updated 2026-11-12. Your own tasks are in `TASKS_<initial>.md` next to this file._

## 1. The problem in one paragraph

Two coding agents implement two different features in the same repository at the same time,
in separate containers, without talking to each other. When their patches are merged, the
result often fails: either a textual **merge conflict**, or a clean merge whose code fails one
of the two **hidden test suites**. We study the smallest coordination fix that fits this
setting: a single **shared note** of at most 150 words, written by a planner model *before*
coding, that tells each agent which files/regions it owns. Both agents get the same note;
nothing else changes. The benchmark is CooperBench (50 "flash" task pairs; we use the 46
that fit in our containers), evaluated with a strict endpoint: **both patches apply, raw
`git merge` is clean, and both hidden suites pass on the merged tree.**

Design: 46 pairs × {no note, note} × 3 repetitions per worker model, paired within pair,
inference clustered by repository. Infrastructure failures (time-outs, evaluator crashes) are
recorded as *missing*, never as coding failures. Every decision is in `docs/RUN_FLASH50.md`.

## 2. What the baselines found (complete models)

| Model | Strict success no note → note | Paired Δ (95% CI) | Pairs improved / worse |
|---|---|---|---|
| GLM-5.3-Flash (276/276) | 17.4 → 26.1 % | **+8.7** [+2.7, +13.3] | 10 / 4 |
| DeepSeek-V4.1-Flash (257 valid, 19 missing) | 18.3 → 46.8 % | **+25.0** [+16.1, +36.2] | 16 / 0 |
| mimo-v2-6-flash (finishing) | 16.5 → 30.2 % (interim) | +8 (interim) | 12 / 4 |
| Kimi-K2.7-Code (J, interim 132/276) | 44.1 → 31.2 % | −8.7 (interim) | 3 / 9 |
| MiniMax-M3 (K, partial 88/276) | 9.1 → 9.1 % | 0.0 | 1 / 1 |
| devstral2-123b (N, interim 100/276) | 16.1 → 7.9 % | −4.4 (15 pairs) | 1 / 2 |

Three findings from the GLM and DeepSeek trajectories (scripts `scripts/adherence.py`,
`scripts/bothalone.py`, results in `results/adherence_*.md`, `results/bothalone_*.md`):

1. **Conflicts are decided by edit overlap.** When the two patches touch *overlapping hunks*,
   ~70 % of merges conflict; when they don't, **0 %** do (0/124). The note helps exactly as much
   as it reduces that overlap: GLM −16 pp overlap → +8.7 success; DeepSeek −34 pp → +25.0.
   File-level "stay in your files" adherence is >88 % for both models, so the difference
   between models is *how precisely they localise edits inside shared files*.
2. **There is no "integration loss".** Running each patch *alone* on the base repo shows that
   every clean-merge-but-tests-fail trial (57 for GLM, 51 for DeepSeek) had at least one
   feature wrong on its own. Correct code never broke by merging. The note's only mechanism is
   conflict avoidance; success given both-features-correct goes 33→53 % (GLM) and 29→80 %
   (DeepSeek).
3. **The coordination tax is real.** The note raises "neither feature correct" (GLM 6→12 %,
   DeepSeek 3→9 %) and, for mimo, empty patches (15→29 %): some agents stay in bounds by
   doing less. That is why net gains are smaller than the conflict drop suggests, and why a
   strong model (Kimi, 44 % baseline, low conflict rate) may get *worse* with a note.

## 3. Hypothesis and research question

**Hypothesis.** A coordination note helps a pair of agents in proportion to how much it
reduces their *overlapping edits*, and it can hurt when the agents would not have collided
anyway. Therefore the right question before spending a note is not "how likely is this pair
to fail?" but "**how much would the note change where these agents edit?**"

**Research question.** Can a cheap, pre-coding probe — asking each agent what it intends to
build *with and without* the note — predict which task pairs benefit, so that a limited note
budget is spent where it moves outcomes?

**Method (CollisionGuard).** Two probe-difference selectors, scored as (with note) − (without):
- **CPP** — Counterfactual Plan Probing: K=2 short implementation sketches per agent per arm; a
  blinded GLM assessor judges requirement preservation + compatibility of the crossed pairs.
- **STRUCT** — intended-edit probe: each agent lists the files/symbols it will touch; score =
  predicted overlap reduction (`cg/probe_struct.py`).

Baselines: random, text similarity, probe risk (1−q0), direct LLM forecast, a call-matched
forecast ensemble, learned S/T-learners (held-out repository), and an observed-effect oracle.
Replay evaluation on the *frozen* coding outcomes (`scripts/selector_eval.py`, plan's
`cg.cpp evaluate` on branch `research/cpp-v1`).

**Result so far (25 % budget, uplift vs random):** GLM — CPP +2.4, STRUCT +3.8, direct
forecast **−3.4 (significantly worse)**; DeepSeek — CPP +4.4 to +5.9, STRUCT +3.6, risk +4.4.
CPP/STRUCT are the only policies positive on both models and never select a harmed pair;
their picks carry 2–3× the average benefit. Nothing is significant yet at 46 pairs because
CPP verdicts are coarse (most pairs tie at 0). Full tables: `results/selector_*.md`.

## 4. Rules we all follow

- Don't change a running cell's config (the config hash *is* the cell). New idea → new config
  file + new experiment directory; log it in `docs/RUN_FLASH50.md` with date and reason.
- Missing ≠ failure. Never turn a time-out into a 0.
- Report negative results plainly. No prompt tuning after seeing outcomes.
- Keys live in `~/.config/collisionguard/air_keys` (never in git, logs, or chat). Only the
  label and 8-char fingerprint are ever printed.
- Plain commit messages. Push results as `results/*.md` + the experiment folder tarball.

## 5. Where things are

| | |
|---|---|
| Branch for runs/analysis | `rhythm/baselines` |
| Branch for the selector (CPP) | `research/cpp-v1` (worktree it next to the repo: `git worktree add ../CollisionGuard-cpp research/cpp-v1`) |
| Run log (every decision/incident) | `docs/RUN_FLASH50.md` |
| Per-model tables | `results/<model>_flash_final_tables.md`, `results/adherence_*.md`, `results/bothalone_*.md` |
| Selector results | `results/selector_glm.md`, `results/selector_deepseek*.md` |
| Teaser figure | `results/teaser/collisionguard_teaser.png` |
| Analysis scripts (no API needed) | `scripts/cell_tables.py`, `scripts/adherence.py`, `scripts/bothalone.py`, `scripts/selector_eval.py` |

## 6. Who owns what (equal split: one primary model + one extra each, same pipeline)

| Person | Primary model (full method pack) | Extra |
|---|---|---|
| Rhythm | GLM-5.3-Flash ✓, DeepSeek-V4.1-Flash ✓, mimo-v2-6-flash (finishing) | CPP v2 (graded verdicts, K=3) design + run; queue ops |
| N | devstral2-123b | qwen36-35b-a3b steps 2–4 (trials run on Rhythm's queue) |
| J | Kimi-K2.7-Code | cross-model harm analysis; gpt-oss closure |
| K | MiniMax-M3 | control conditions on GLM (peer-info / generic note) |

The pipeline every model goes through is `METHOD_PACK.md`; your assignment is `TASKS_<initial>.md`.
