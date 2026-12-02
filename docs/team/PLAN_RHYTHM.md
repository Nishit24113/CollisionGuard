# CollisionGuard: run plan for **Rhythm** (coordinator, this Mac)

**Your job:**
1. Keep the 6 cells already running on this Mac going to completion.
2. Hand `PLAN_N.md`, `PLAN_J.md` and `PLAN_K.md` to the teammates.
3. Collect their result tarballs and merge everything into one report.

| | |
|---|---|
| Branch | **`rhythm/baselines`** (teammates check out this same branch) |
| Machine | this Mac: local Docker (amd64 emulated) + ASU Air |
| Design | 50 flash pairs × {no_note, note} × 3 reps; mini-SWE-agent; raw merge; GLM planner |
| Run log | `docs/RUN_FLASH50.md` (every decision and incident) |

## Who runs what (no overlap)
| Person | Model(s) | Config | Hash | Keys |
|---|---|---|---|---|
| **Rhythm** | `glm-5-3-flash` | `air_glm_flash.yaml` | 4a2017a44b | `_02`, `_06` |
| **Rhythm** | `deepseek-v4-1-flash` | `air_deepseek_flash.yaml` | cff5174129 | `_03`, `_08`, `_09`, `_10` |
| **Rhythm** | `laguna-s-2-1` | `air_laguna_flash.yaml` | e69f7ee7fb | `_11` |
| **Rhythm** | `qwen3-coder-next` | `air_qwencodernext_flash.yaml` | 05f30ebe42 | `_12` |
| **Rhythm** | `north-mini-code` | `air_northmini_flash.yaml` | 6110b437d1 | `_13` |
| **Rhythm** | `gpt-oss-120b` | `air_gptoss_flash.yaml` | 33498baa5d | `_14` |
| **N** | `devstral2-123b` | `air_devstral_flash.yaml` | c3b6333de0 | N's own keys |
| **J** | `kimi-k2-7-code` | `air_kimi_flash.yaml` | b7a3ac7aec | J's own keys |
| **K** | `minimax-m3` | `air_minimax_flash.yaml` | 598f82ef2b | K's own keys |

Not run: `muse-glimmer-30b` (failed preflight; it loops on re-inspection). Paper models
(GPT-5, Claude Sonnet 4.5, MiniMax-M2, Qwen3-Coder-30B, Qwen3-30B-2507) are not re-run.
`qwen3-coder-30b-a3b-instruct` (passed preflight) is the optional anchor if we want one
number directly comparable to the paper.

## Before handing out the plans
1. Commit and push `rhythm/baselines`, so teammates can check it out.
2. Send each teammate **only their own** `docs/team/PLAN_<X>.md`.
3. Do **not** send your keys file. Each teammate uses their own 10-15 Voyager keys
   (`docs/team/air_keys.template`).

## Check this Mac
```bash
cd ~/Desktop/CollisionGuard
for d in experiments/air-*-flash__*/; do env/bin/python -m cg.report "$d" | sed -n 1,8p; done
grep -hE "infra:.*3/3|!!|Traceback|eval_oom|pass rc=" logs/flash50_*_s*.log | tail
pmset -g assertions | grep caffeinate      # keep-awake holds until about 2026-11-09 14:00; renew with:
caffeinate -ims -t 129600 &
```
To resume after an interruption, rerun the same `scripts/run_flash50.sh` commands (see
`docs/RUN_FLASH50.md`). Finished trials are skipped.

## Merge teammates' results
```bash
mkdir -p incoming && cd incoming && for t in results_*.tgz; do tar xzf "$t"; done && cd ..
rsync -a incoming/experiments/ experiments/      # adds air-devstral-flash__c3b6..., etc.
for d in experiments/air-*-flash__*/; do env/bin/python -m cg.aggregate "$d"; done   # re-scores rows from raw eval.json
for d in experiments/air-*-flash__*/; do env/bin/python -m cg.report "$d"; done
```
Checks before using a teammate's cell:
- the hash in its folder name matches the table above;
- its `controls_flash_<X>/summary.json` passed (typst excluded);
- its `manifest.json` pairs match `results/flash50_manifest.json`;
- `cg.proxy_audit` passes on it.

A cell from a different machine also differs in hardware (emulated or native) and
network. Report each machine's missing-trial rate next to its success rate, and compare
models on pairs that every model completed.

## Analysis rules (fixed in advance)
- typst (4 pairs) excluded everywhere. **46 pairs** are analysed.
- Missing (3 failed attempts) is reported separately, never counted as failure.
- Primary label: strict success (both patches apply, clean RAW merge, both hidden suites
  pass on the merged tree).
- Repetitions are measurements of the same pair. Inference is paired and
  repository-aware (see `docs/PLAN_baselines_first.md`, P4).
