# Tasks for J (Jash) — Kimi cell (the negative-effect case) + gpt-oss closure

Read `README_TEAM.md` first. Your cells: `air-kimi-flash__b7a3ac7aec` (ASU Sol) and the
gpt-oss harness cells.

## Why Kimi matters most right now
Kimi is the strongest baseline (44 % strict success with no note) and the only model where
the note **hurts** (interim −8.7 pp, 3 improved / 9 worse). Our hypothesis predicts exactly
this: a model that already avoids collisions gains nothing from the note and pays the
coordination tax. Your cell is the test of that prediction.

## Step 1 — finish the panel
Reps 1–2 (144 trials) are running/requeued on Sol. Keep the 3600 s limit (it's in the hash).
When done: `python -m cg.aggregate experiments/air-kimi-flash__b7a3ac7aec` and
`python scripts/cell_tables.py … > results/kimi_flash_final_tables.md`.
Also please export the **cost header** issue: Air stopped sending `x-litellm-response-cost`
during your run — report worker cost as NR, not $0.00.

## Step 2 — the mechanism questions for Kimi (CPU only)
```bash
python scripts/adherence.py experiments/air-kimi-flash__b7a3ac7aec
python -m cg.standalone experiments/air-kimi-flash__b7a3ac7aec --dataset dataset
python scripts/bothalone.py experiments/air-kimi-flash__b7a3ac7aec
```
We want three numbers in particular:
1. Overlapping-hunk rate, no note vs note (prediction: already low without the note, so
   little room to reduce — compare with GLM 87→71 %, DeepSeek 86→52 %).
2. Both-features-correct-alone rate, no note vs note (prediction: *drops* with the note —
   the coordination tax — and "neither correct" rises).
3. Clean-merge test failures split into capability vs integration loss (GLM/DeepSeek: 100 %
   capability, 0 % integration — does that hold for Kimi?).

## Step 3 — selector replay on Kimi
Same recipe as `TASKS_N.md` step 3 with `kimi-k2-7-code` / `air-kimi-flash__b7a3ac7aec`,
branch `research/cpp-v1`, frozen `config/cpp_v1_1.yaml`. The interesting check: on a model
where the note can hurt, do CPP/STRUCT *avoid* the harmed pairs (they did on GLM: 0 harmed
selected vs 2–3 for the forecast baselines)?

## Step 4 — close out gpt-oss
Your fixed-harness cell `air-gptoss-tools-flash__b06ce34dab` (reasoning stripped +
`apply_patch` served): if it produces real patches, report it as a **separate, modified
harness** configuration in the harness-compatibility table — not as a note-effect row next
to the mini-SWE-agent models. One paragraph in `docs/team/INCIDENTS_J.md` on what it shows.

## Deliverables
`results/kimi_*.md`, adherence/bothalone outputs, evaluate CSV, experiment tarball, run-log
entries. Flag anything in the Kimi trajectories that explains *why* it under-implements with
a note (e.g. does it literally stop at the boundary the note drew?) — one or two concrete
examples would go straight into the paper.
