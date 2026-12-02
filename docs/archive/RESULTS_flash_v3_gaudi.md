# CollisionGuard — flash-subset results (work-partitioning coordination note)

> **Archived.** Early Gaudi pilot (flash_v3, Qwen2.5-Coder-32B, union-merge fallback). The
> current results use ASU Air models and a strict raw merge; see the main [README](../../README.md).

This run **flash_v3**: Qwen2.5-Coder-32B on Gaudi (HPU), with an improved coordination
note that explicitly partitions the work between the two agents. Regenerate any table from
the raw rows with `python -m cg.report runs/flash_v3_shard_*.jsonl`; the machine-readable
summary (with the significance test) is in [results/flash_v3_summary.json](../../results/flash_v3_summary.json).

## Setup
- **Benchmark:** CooperBench, `coop --no-messaging` — two agents, one feature each, no
  comms channel (the paper's no-comm condition).
- **Model:** Qwen2.5-Coder-32B-Instruct, served with vLLM on Gaudi, tensor-parallel (2 cards).
- **Conditions:** `no_note` vs `note`. The note is one shared message generated from the two
  feature specs *before* implementation. The improved version is **directive and
  work-partitioning**: it assigns each agent its own file/region ("Agent A: file X / Agent B:
  file Y"), requires unique symbol names, and tells both not to touch shared imports or
  signatures (see `cg/conditions.py`).
- **Merge:** naive `git merge`, then a **union** fallback (matches the paper's naive→union
  pipeline; enabled by `scripts/patch_cooperbench.sh`).
- **Scale:** 50 pairs × 2 conditions × 3 reps = 300 trials, all logged.
- **What we report:** *engagement* (did each agent actually produce a patch, from
  `extra.apply_status`) plus merge outcome — not `both_passed`; see "Why not both_passed".

## Headline: the coordination note roughly doubles engagement

Measured over **completed** trials (failure rows — timeouts, note-gen drops — carry no
apply_status and are excluded):

```
cond      completed   bothApplied      oneApplied   noneApplied
no_note      136       22  (16.2%)        46          68  (50.0%)
note         111       42  (37.8%)        47          22  (19.8%)
```

Two-proportion test on `bothApplied`: **z = 3.87, p = 0.00011.**

- With the note, **both** agents implement ~2.3× more often (16.2% → 37.8%).
- The "nobody produces anything" rate **drops from 50.0% to 19.8%** — the note's biggest
  effect is getting the *second* agent to engage instead of stalling/narrating.

## The honest nuance: engagement, not conflict-free merging

Among `bothApplied` trials, the merge-conflict breakdown:

```
cond     naiveClean (no conflict)   unionRescued (conflicted, union fixed)
no_note          12                           10
note             16                           26
```

The note does **not** lower the conflict rate among engaged pairs — the conflicted share
actually rises. This is a composition effect, not a regression: the note converts
"one agent idle" trials (trivially clean, because one side is empty) into "both agents
editing the same file" trials, and CooperBench pairs are ~77% intrinsically overlapping.
In absolute terms the note still yields slightly more clean both-applied merges (16 vs 12)
*and* many more conflicted ones (26 vs 10).

**Takeaway:** the note reliably drives engagement; getting agents to *honor* the partition
and avoid the collision is the harder, unsolved half — which is exactly what CollisionGuard
aims to predict (give the note where it lifts engagement *without* inducing a conflict,
withhold it where the pair is so entangled that waking the second agent just creates one).

## Why not `both_passed`

`both_passed` (both features' full test suites pass on the merged tree) = **0/300**, the
same as every prior run and consistent with CooperBench's own near-zero open-model numbers
under no-comm. With zero variance it cannot measure a note effect, so we report engagement +
merge outcome, which do vary and are the mechanism a coordination note can actually move.

## Reliability notes
- The `note` condition lost 30 trials to `note_gen_failed` (transient connection drops to the
  local server during note generation) → smaller completed-n (111 vs 136). The effect survives
  a conservative correction: assume those 30 matched no_note's rate and note still lands ~33%.
  Next run wraps note generation in a retry.
- ~3% of trials hit the per-trial timeout (stuck agents); all are recorded as failure rows, so
  there are no silent gaps in the data.
- Infra: this run fixed an Apptainer-state-on-`/home` bug that had crashed task containers in
  the prior attempt (`no_eval_json` dropped 62 → 12). The fix pins Apptainer's cache/temp to
  `/scratch` — see the comments in `scripts/run_sol_gaudi.sbatch`.

## Regenerate
```
python -m cg.report runs/flash_v3_shard_*.jsonl      # the tables above
cat results/flash_v3_summary.json                    # machine-readable summary + test
```
