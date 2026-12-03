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

<img src="docs/assets/architecture.png" alt="System architecture. Top: the experiment pipeline, where CooperBench pairs go to the CollisionGuard controller, an optional planner note, two isolated agents, a raw git merge and both hidden test suites. Bottom: the CollisionGuard selector, which probes plans with and without the note, scores them, allocates the note budget and is evaluated by replay on frozen trial outcomes." width="900">

<sub><b>System architecture.</b> The experiment pipeline (top) runs each trial; the CollisionGuard selector (bottom) decides which pairs get the note and is evaluated by replay. Strict joint success requires both patches to apply, a clean raw <code>git merge</code>, and both hidden test suites to pass.</sub>

</div>

<p align="center">
  <a href="#abstract">Abstract</a> ·
  <a href="#data">Data</a> ·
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
**Design:** 46 pairs × {no note, note} × 3 repetitions = 276 scheduled eligible trials per worker model, paired
within pair. Confidence intervals come from a 10k-draw repository-clustered bootstrap.

## Data

We use the `flash` subset of [CooperBench](https://github.com/cooperbench/CooperBench) (version
0.0.29, cooperative setting). Of its 50 task pairs we evaluate 46, spread across 10 repositories.
The four Typst pairs were excluded for every model because their reference builds ran out of
container memory.

Each task pair contains:

- a shared starting commit of one repository,
- two feature requests, one for each agent,
- a hidden test suite for each feature.

The largest repositories are Jinja (12 pairs) and Click (11), followed by Pillow (6), Outlines (4),
tiktoken (3), and five repositories with two pairs each. The projects are mostly Python, with a small
Go component. The evaluated pairs and their task-file fingerprints are listed in
[`results/flash50_manifest.json`](results/flash50_manifest.json).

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

**2. Merge conflicts were concentrated in trials with measured edit overlap.** Across five
models, Git reported conflicts in 626 of 883 trials with overlapping hunks and in 0 of 456
trials without detected overlap.

<p align="center">
  <img src="docs/assets/figs/mechanism.png" alt="Left: merge conflicts in 626 of 883 attempts with overlapping hunks and 0 of 456 without. Right: per model, reduction in overlapping edits against change in strict success." width="900">
</p>

**3. Standalone tests explain most failures after a clean merge.** Across four models,
205 of the 206 clean merges that failed tests included a patch that failed its own feature
suite on the base repository. In the remaining MiMo case, both patches passed separately
and failed when merged.

<p align="center">
  <img src="docs/assets/figs/capability_gap.png" alt="Per model, the rate at which both patches pass when tested alone, next to strict joint success after merging, with and without a note." width="900">
</p>

**4. Selective note allocation helped DeepSeek in replay.** CollisionGuard probes each
agent’s plan with and without the note before coding. At a 25% budget, CPP improved on
random allocation by **+4.9 pp** for DeepSeek (95% CI [+1.1, +8.3]) and **+0.8 pp** for
GLM (95% CI [−3.5, +2.9]) in repository-held-out replay of recorded trials. Probe-based
risk matched the DeepSeek point estimate.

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
docs/               paper and source figures, contributions, reproduction instructions
tests/              model-free unit tests
```

The CPP selector is `cg/cpp/` (`python -m cg.cpp`, extra deps in `requirements-cpp.txt`).

## Getting started

Run the model-free tests with Python 3.12.

```bash
python3.12 -m venv .venv && . .venv/bin/activate
python -m pip install -r requirements.txt -r requirements-cpp.txt
python -m pytest -q tests
```

Re-tabulate a finished experiment cell:

```bash
python -m cg.aggregate experiments/<cell>
python scripts/cell_tables.py experiments/<cell> > results/<model>_flash_final_tables.md
python scripts/adherence.py   experiments/<cell>      # edit overlap -> conflict
python scripts/bothalone.py   experiments/<cell>      # needs cg.standalone output first
```

See the [reproduction guide](docs/REPRODUCIBILITY.md) for the offline analysis
dependencies, Docker and Sol setup, trial inputs, and paper build instructions.

## Reproducibility

- Infrastructure failures (time-outs, evaluator crashes) are recorded as missing, never as
  coding failures.
- Notes are generated once per pair and cached in `results/flash50_notes/`.
- CooperBench is pinned exactly (`config/pins.yaml`, checked by `python -m cg.provenance --check`).

## Author contributions

- **Rhythm Arya** coordinated the study and led the baseline pipeline, CPP implementation, and presentation of the results.
- **Krish Patel** led the MiniMax experiment, analysis, and final repository cleanup.
- **Nishit Patel** led the benchmark and cluster integration, Gaudi pilot, and Devstral experiment.
- **Jash Karangiya** led Kimi and compatibility runs, the analysis of pairs that did worse with a note, and branch integration.

See [team contributions](docs/CONTRIBUTIONS.md) for evidence, handoffs, and the status of planned work.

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
