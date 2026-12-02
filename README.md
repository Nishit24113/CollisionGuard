<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/logo-dark.svg">
  <img src="docs/assets/logo.svg" alt="CollisionGuard logo" width="72" height="72">
</picture>

# CollisionGuard

**Evaluating Short Coordination Notes for Parallel Coding Agents**

Rhythm Arya · Krish Patel · Nishit Patel · Jash Karangiya<br>
Arizona State University · CSE 572 Data Mining · Fall 2026

[![Paper](https://img.shields.io/badge/Paper-PDF-20283b?style=flat-square)](docs/paper/collisionguard.pdf)
[![Project page](https://img.shields.io/badge/Project-page-254d91?style=flat-square)](https://kaizen-38.github.io/collisionguard-site/)
[![Benchmark](https://img.shields.io/badge/Benchmark-CooperBench-335e9b?style=flat-square)](https://github.com/cooperbench/CooperBench)
[![Python](https://img.shields.io/badge/Python-3.12-505d71?style=flat-square)](requirements.txt)
[![License: MIT](https://img.shields.io/badge/License-MIT-505d71?style=flat-square)](LICENSE)

<img src="docs/assets/workflow.svg" alt="Two agents get two feature requests from the same base commit, optionally with one shared note of at most 150 words, work in isolation, and their patches are merged and both hidden test suites run." width="860">

<sub><b>How CollisionGuard works.</b> Strict joint success requires both patches to apply, a clean raw <code>git merge</code>, and both hidden test suites to pass.</sub>

</div>

<p align="center">
  <a href="#abstract">Abstract</a> ·
  <a href="#key-results">Results</a> ·
  <a href="#how-it-works">Method</a> ·
  <a href="#getting-started">Getting started</a> ·
  <a href="#author-contributions">Contributions</a> ·
  <a href="#citation">Citation</a>
</p>

## Abstract

Two coding agents each implement a different feature of the same repository, in separate
containers, without talking to each other. Their patches must apply, merge with a raw
`git merge`, and pass both hidden test suites on the merged tree.

We test the smallest coordination fix for this setting: one shared **note** of at most 150
words, written by a planner model before coding, that tells each agent which files and
regions it owns. Both agents get the same note; nothing else changes.

**Data:** 46 task pairs from 10 repositories in the CooperBench `flash` subset.
**Design:** 46 pairs × {no note, note} × 3 repetitions = 276 trials per worker model, paired
within pair. Confidence intervals come from a 10k-draw repository-clustered bootstrap.

## Key results

**1. The same note has opposite effects across models.** Strict joint success, no note → note:

<p align="center">
  <img src="docs/assets/figs/bars_success.png" alt="Pairs of columns compare strict joint success with and without a note for seven worker models, with 95% Wilson intervals." width="900">
</p>

<details>
<summary>Paired effects with repository-clustered 95% CIs</summary>

| Worker model | No note → note | Δ (pp) | 95% CI |
|---|---|---|---|
| DeepSeek-V4.1-Flash | 18.3% → 46.8% | **+25.0** | [+16.1, +36.2] |
| GLM-5.3-Flash | 17.4% → 26.1% | **+8.7** | [+2.7, +13.3] |
| mimo-v2-6-flash | 18.8% → 27.5% | +8.7 | [−3.4, +16.0] |
| qwen3-6-35B-A3B | 14.8% → 15.9% | +2.2 | [−6.8, +9.4] |
| devstral2-123b | 7.2% → 9.4% | +2.2 | [−3.9, +8.1] |
| MiniMax-M3 | 11.7% → 11.1% | −0.4 | [−7.7, +9.2] |
| Kimi-K2.7-Code | 41.3% → 28.3% | **−13.0** | [−25.3, −1.8] |

</details>

**2. Conflicts are decided by edit overlap.** When the two patches touch overlapping hunks,
most merges conflict. When they do not, none conflict. The note helps exactly as much as it
pulls edits apart, and it costs a *coordination tax*: some agents stay in bounds by doing less.

<p align="center">
  <img src="docs/assets/figs/mechanism.png" alt="Left: merge conflicts in 626 of 883 attempts with overlapping hunks and 0 of 456 without. Right: per model, reduction in overlapping edits against change in strict success." width="900">
</p>

**3. Clean merges do not break correct code.** Running each patch alone on the base repository
shows every clean-merge test failure had at least one feature already wrong on its own.

<p align="center">
  <img src="docs/assets/figs/capability_gap.png" alt="Per model, the rate at which both patches pass when tested alone, next to strict joint success after merging, with and without a note." width="900">
</p>

**4. Spend notes where they change behaviour.** CollisionGuard probes each agent's plan with
and without the note before any code is written, and gives notes to the pairs whose plans
change most. The graded probe (CPP<sub>g</sub>) beats random allocation on DeepSeek by
**+5.9 pp** (95% CI [+0.7, +11.1]) at a 25% budget in the global replay, and by +4.9 pp
when each repository is held out (figure below). A direct LLM forecast is significantly
worse than random on GLM.

<p align="center">
  <img src="docs/assets/figs/selector.png" alt="Change in strict joint success versus random allocation at a 25% note budget, repository-held-out replay, for each selection policy on DeepSeek and GLM, with 95% intervals." width="900">
  <br><sub>Repository-held-out replay at a 25% budget (11 notes per model); error bars are 95% intervals.</sub>
</p>

Full tables: [`results/`](results/README.md). Paper: [`docs/paper/collisionguard.pdf`](docs/paper/collisionguard.pdf).

## How it works

```
 task pair ──► planner writes note (≤150 words, cached per pair)
                    │
        ┌───────────┴───────────┐
   agent A (feature 1)     agent B (feature 2)       mini-SWE-agent, separate containers,
        └───────────┬───────────┘                    no messaging
                    ▼
     both patches apply? ─► raw git merge clean? ─► both hidden suites pass?  = strict success
```

The selector (CollisionGuard) adds a pre-coding probe per pair:

- **CPP**: sample short implementation sketches with and without the note; a blinded assessor
  scores requirement preservation and compatibility.
- **STRUCT**: each agent lists the files and symbols it plans to touch; the score is the
  predicted overlap reduction.

Pairs are ranked by (with note − without note) and the top fraction of the budget gets notes.

## Repository layout

```
cg/                 experiment harness: pairs, notes, agents, Apptainer/Docker eval,
                    aggregation, standalone tests, STRUCT probe (cg/probe_struct.py)
config/             frozen cell configs (the config hash names the experiment)
scripts/            Slurm jobs and analysis: cell_tables, adherence, bothalone, selector_eval
results/            per-model tables, mechanism analyses, selector replays (see results/README.md)
artifacts/          STRUCT probe scores per model
docs/               runbooks, run log, paper, team method pack (see docs/README.md)
site/               static project page
tests/              model-free unit tests
```

The CPP selector is `cg/cpp/` (`python -m cg.cpp`, extra deps in `requirements-cpp.txt`);
its run plan is [`docs/CPP_RUN_PLAN.md`](docs/CPP_RUN_PLAN.md).

## Getting started

Tests and all analysis scripts run without a model or API key:

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python -m pytest -q tests
```

Re-tabulate a finished experiment cell:

```bash
python -m cg.aggregate experiments/<cell>
python scripts/cell_tables.py experiments/<cell> > results/<model>_flash_final_tables.md
python scripts/adherence.py   experiments/<cell>      # edit overlap -> conflict
python scripts/bothalone.py   experiments/<cell>      # needs cg.standalone output first
```

Running new trials needs ASU Sol (Slurm + Apptainer) and an ASU AI gateway key. Follow
[`docs/SOL_RUNBOOK.md`](docs/SOL_RUNBOOK.md); the per-model pipeline is
[`docs/team/METHOD_PACK.md`](docs/team/METHOD_PACK.md). Keys stay in the shell, never in files.

`requirements-analysis.txt` (learned baselines) and `requirements-cuda.txt` (optional local
vLLM serving) are not needed for the main pipeline.

## Reproducibility

- Every decision and incident is logged with a date in [`docs/RUN_FLASH50.md`](docs/RUN_FLASH50.md).
- Infrastructure failures (time-outs, evaluator crashes) are recorded as missing, never as
  coding failures.
- Notes are generated once per pair and cached in `results/flash50_notes/`.
- CooperBench is pinned exactly (`config/pins.yaml`, checked by `python -m cg.provenance --check`).

## Author contributions

Roles follow the CSE 572 team roles; contributions are taken from the commit history and the
team task files in `docs/team/`.

| Author | Role | Contributions |
|---|---|---|
| **Rhythm Arya** | Project lead, experiment architect | Baselines-first pipeline with the strict evaluator and ASU AI-gateway runs; GLM-5.3, DeepSeek-V4.1, mimo-v2.6 and qwen3.6 cells; edit-overlap and both-alone mechanism analyses; CollisionGuard selector (CPP v1.1 and graded v2, STRUCT probe) and replay evaluator; paper draft, slide deck and teaser figures; team method pack and task split |
| **Krish Patel** | Model runs, controls | MiniMax-M3 cell on ASU Sol (raw trials, final tables, run log, analysis script); control conditions on GLM (peer-info and generic same-length notes, in progress) |
| **Nishit Patel** | Software architect, data | Original CooperBench integration and Slurm + Apptainer harness; Gaudi (HPU) runner and flash_v3 pilot with 300 raw trial rows; `cg.report`, union-merge and per-trial timeout tooling; devstral2-123B cell |
| **Jash Karangiya** | HPC runs, analysis, documentation | Kimi-K2.7-Code, gpt-oss-120b and north-mini cells on ASU Sol, with Sol and gpt-oss harness fixes; found and contained an API-key exposure in trajectories; Kimi edit-overlap analysis; cross-model harmed-pair / selector-safety analysis; oral-check narration; repository documentation |

All authors contributed to the proposal, progress report and final report.

## Acknowledgements

Experiments ran on ASU Research Computing's Sol cluster with models served through the ASU AI
gateway. We thank the CooperBench authors for releasing the benchmark, task images and hidden
test suites.

## Citation

```bibtex
@misc{collisionguard2026,
  title  = {CollisionGuard: Evaluating Short Coordination Notes for Parallel Coding Agents},
  author = {Arya, Rhythm and Patel, Krish and Patel, Nishit and Karangiya, Jash},
  year   = {2026},
  note   = {CSE 572, Arizona State University}
}
```

Please also cite CooperBench (Khatua et al., 2026, arXiv:2601.13295).

## License

MIT, see [LICENSE](LICENSE). Built on [CooperBench](https://github.com/cooperbench/CooperBench) (MIT).
