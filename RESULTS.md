# CollisionGuard — first results (flash subset)

Pilot results from the CooperBench `flash` subset. Regenerate any table from the raw
JSONL with `python -m cg.report runs/*.jsonl`.

## Setup
- **Benchmark:** CooperBench, `coop --no-messaging` (two agents, one feature each, no
  comms channel) — the paper's "no-comm" condition.
- **Model:** Qwen2.5-Coder-32B-Instruct, served with vLLM on Gaudi (HPU), tensor-parallel.
- **Conditions:** `no_note` vs `note` (a one-shot shared coordination note prepended to
  each feature spec — our addition; not a CooperBench feature), 3 reps each.
- **Merge:** naive `git merge`, then **union** fallback (matches the CooperBench paper's
  naive→union pipeline; `_merge_union` is enabled via `scripts/patch_cooperbench.sh`).
- **Metric:** `both_passed` = both features' full test suites pass on the merged tree.
- **Scale:** 50 pairs × 2 conditions × 3 reps = **300 trials**, all completed.

## Headline table

```
cond      n  both_passed  bothApplied  naiveClean  unionResc  hardConf
no_note  150      0           18            8          10         0
note     150      0           27           10          17         0
merge strategy: naive 237, union 27, timeout/none 36
```
- `bothApplied` = trials where *both* agents produced a non-empty patch (the only valid
  merge measurements).
- `naiveClean` = merged with no conflict · `unionResc` = naive conflicted, union fixed it
  · `hardConf` = naive **and** union both failed.

## What we see
1. **`both_passed = 0/300`.** Qwen2.5-Coder-32B never clears the strict all-tests-pass bar
   on these real-repo tasks (near-misses were common — e.g. one feature at 67 passed / 1
   failed — but never a clean sweep on *both*). CooperBench reports ~7% for their stronger
   open model (Qwen3-Coder-30B) under naive/no-comm, so a non-zero headline needs that
   model — the harness supports it via one env var (`CG_MODEL` + `CG_TOOL_PARSER=qwen3_coder`).
2. **The note's measurable effect is engagement.** With the note, both agents actually
   implement far more often (**bothApplied 18 → 27**). The note pushes agents to do the
   work instead of one producing nothing.
3. **Union removes merge conflicts entirely** (`hardConf = 0`) — once union is on, the
   merge step is no longer the bottleneck, consistent with the paper's finding that
   coordination helps raw conflicts but not final success.
4. **12% of trials timed out** (the 40-min per-trial cap) — stuck agents, recorded as
   clean failure rows so there are no silent gaps.

## Honest status
The pipeline, merge, and eval are verified correct (tests really run and are scored the
same way CooperBench scores them). The current bottleneck is **model strength** (0
`both_passed`) and **agent reliability** (one agent often does nothing). Next steps:
a stronger model (Qwen3-Coder-30B) for a non-zero success headline, and more pairs
(`lite`, 100) for a larger both-applied sample to test the note effect with power.
