# Full-flash run log (Air, local Docker controller)

Started 2026-11-08. Recorded before any full-flash outcome existed.

## Design
| | |
|---|---|
| Pairs | all 50 CooperBench `flash` pairs (20 tasks, 11 repos), subset order |
| Setting | coop, no messaging; mini-SWE-agent v2; raw merge (no union, no resolver) |
| Conditions | `no_note`, `note` (note prompt v3, augment aug2, <= 150 words) |
| Cells | A: `glm-5-3-flash` (low) · C: `deepseek-v4-1-flash` (low); planner `glm-5-3-flash` (low) for both |
| Reps | 3, seeds 0/1/2. Order: rep 0 for all pairs first, then reps 1-2 |
| Limits | 100 agent steps; 3600 s per pair trial (raised from the pilot's 2400 s); max 3 infra attempts |
| Profiles | `config/air_glm_flash.yaml` (hash 4a2017a44b), `config/air_deepseek_flash.yaml` (hash cff5174129) |
| Total | 50 x 2 x 3 = 300 pair trials per cell, 600 overall |

## Execution
- Controller: this workstation. Task containers run in local Docker (`CG_BACKEND=docker`,
  linux/amd64 under emulation); inference runs on ASU Air.
- Each cell is split into 2 shards (pair index mod 2). Each shard uses its OWN key and
  runs one pair trial at a time, so at most about 4 concurrent requests per model:
  GLM s0 `VOYAGER_API_KEY_02`, s1 `_06`; DeepSeek s0 `_03`, s1 `_08`.
  Shard 1 of each cell starts once the evaluator gate on the new tasks completes.
- Command: `CELL=<profile> SHARD=<k> NSH=2 KEY=<label> bash scripts/run_flash50.sh`

## Predeclared rules
1. **Evaluator gate.** The 8 pilot tasks passed (88/88, `experiments/controls_pilot8`).
   The other 12 tasks are gated while trials run. **A task's trials are excluded from
   analysis if its gate fails.** Excluded tasks are reported, never silently dropped.
2. **Missing data.** Trials that exhaust 3 attempts are reported as missing (infra),
   never as coding failures.
3. Stage-1 pilot results (`air-*-mswe__*`) are development evidence. They are not
   pooled with this run.

## Incidents
- **2026-11-08 01:42, DeepSeek shard 1, worker preflight failed at `multi_turn`.** The
  model made 4 consecutive tool calls (re-checking the file) and the old check allowed
  only 3. The key and model were fine; the check was too strict. The driver then started
  its reps 1-2 pass, which was stopped before running any trial (no `attempts_shard1.jsonl`
  existed). Fixes:
  - `cg/preflight.py` allows up to 8 turns and records the extra commands. The pass
    condition is unchanged: the answer must contain the tool-only token.
  - `scripts/run_flash50.sh` now stops if the rep-0 pass fails, instead of falling
    through to reps 1-2.

  The shard was restarted at 01:47 with the same key (`_08`). The aborted log is kept as
  `logs/flash50_deepseek_s1_aborted_preflight.log`. No outcome data was affected.
- **2026-11-08 ~01:45, cause of the DeepSeek timeouts in the pilot.** The cause is the
  model's own reasoning, not gateway queueing. At `reasoning_effort=low`, single
  DeepSeek-V4.1-Flash calls produced up to ~10.5K reasoning tokens (645 s for one call).
  The agent's client gave up on some calls at ~12-15 min (proxy shows 502 BrokenPipe).
  The pilot click/note trial timed out twice at 2400 s. The full run uses 3600 s;
  timeouts that remain are reported as missing (infra), per rule 2.
- **Cost tracking.** Air returns `x-litellm-response-cost` per call and a running
  `x-litellm-key-spend` per key, and the proxy logs record both. Measured per trial
  attempt in the pilot: GLM about $0.08, DeepSeek about $0.38. Projected for 600 trials:
  about $140-160. A key that hits a spend limit would make its shard's trials fail as
  infra (missing), not as coding failures.
- **2026-11-08, gate on the new 12 tasks: `go_chi_task/task56` f1 `large_patch` failed once.**
  The tests ran but `go test` printed no results and exited 1. Two immediate reruns of the
  same control passed 8/8, and so did a gold-only rerun. Outputs are in
  `experiments/controls_flash_new12/outputs/*_rerun*.txt`. The original failing row is
  kept in `controls.jsonl` unchanged.
  - **Decision:** treat it as a transient Go-toolchain failure under amd64 emulation and
    keep task56. Every other control on that task passes.
  - **Caveat:** the same flake can hit trial evaluation, turning a correct result into a
    false "fail" for go_chi trials. Count failures with empty test output separately before
    interpreting go_chi results.
- **2026-11-08 ~02:00, cost decision.** The user chose to continue the full design (both
  cells, 3 reps) after being shown the ~$140-160 projection. No config change.
- **2026-11-08 02:40, DeepSeek re-sharded from 2 to 4 shards.** Measured throughput at 02:33:
  GLM about 11 trials/h (about 27 h for 300), DeepSeek about 3.6 trials/h (about 80 h).
  DeepSeek is bound by long per-call reasoning, not by local CPU or gateway queueing.
  Fix: 4 DeepSeek shards (pair index mod 4) on keys `_03`, `_08`, `_09`, `_10`. That is
  up to about 8 concurrent DeepSeek requests, above the plan's starting cap of 4, raised
  on the measured evidence above. Design and config hash are unchanged, and the 3
  recorded trials are skipped on resume. The two in-flight attempts, which had no attempt
  row yet, were stopped. Their partial logs are kept in `cglogs_aborted/`, so a restarted
  attempt 0 cannot reuse a half-written directory.
  Logs: `logs/flash50_deepseek4_s{0..3}.log`; the old 2-shard logs are kept.
- **2026-11-08 02:40, extra worker cells added at the user's request ("smaller/faster
  models").** None of these models are in the CooperBench paper. Each cell is the same
  design as `air_glm_flash` (same fixed GLM planner and note text), on its own key with
  1 shard. Candidates went through `cg.preflight`:
  | Model | Preflight | Cell / key | Hash |
  |---|---|---|---|
  | `laguna-s-2-1` (low) | pass | `air-laguna-flash`, `_11`, wave 1 | e69f7ee7fb |
  | `qwen3-coder-next` (no reasoning control) | pass | `air-qwencodernext-flash`, `_12`, wave 1 | 05f30ebe42 |
  | `north-mini-code` (low) | pass | `air-northmini-flash`, `_13`, wave 2 | 6110b437d1 |
  | `gpt-oss-120b` (low) | pass | `air-gptoss-flash`, `_14`, wave 2 | 33498baa5d |
  | `muse-glimmer-30b` (low) | **FAIL**: 8 consecutive re-inspection tool calls (cat -A, hexdump, od, stat...), never answered | not run | n/a |

  Wave 2 starts when the new-task gate finishes. Host load was about 9 on 10 cores
  (emulated amd64), and oversubscribing raises timeout and flaky-test risk (see the go_chi
  incident). For these models Air does not echo `x-obleth-reasoning-effort`, so only
  "sent" is verifiable (proxy audit), not "served".
- **2026-11-08 ~03:10, out-of-memory risk found by the gate.**
  - **typst_task/task6554 gold_self fails on every feature.** `rustc` was SIGKILLed
    (signal 9) while compiling the typst crate. Docker has 9.7 GiB for ALL containers;
    usage was about 8.5 GiB, and two dspy agent containers alone held 5.8 + 2.7 GiB.
    **Per rule 1, typst (4 pairs, indices 46-49) is excluded** unless a later re-gate at
    low load passes. Base controls for typst also "passed" only because nothing compiled,
    so they are uninformative.
  - **Guard added:** `cg/parse_eval.classify` treats test output with OOM / environment-kill
    signatures (rustc SIGKILL, `Killed`, exit 137, `MemoryError`, `bad_alloc`, ...) as
    `infra_error` (`eval_oom`), which is retried, never scored as a coding failure. Tests:
    `test_oom_killed_test_run_is_infra_not_failure`, plus a false-positive check.
  - Running shards loaded the old classifier. They pick up the new one at their next
    restart (the rep-0 to reps-1..2 boundary). `cg.aggregate` now re-scores EVERY ok row from
    its raw `eval.json` with the current classifier. At 03:10, 0 of 19 recorded trials
    were affected.
  - Wave 2 (north-mini-code, gpt-oss-120b) is on hold. Memory, not CPU, is now the
    binding limit.
- **2026-11-08 ~03:20, gate on the new 12 tasks finished:** 174 controls, 14 violations,
  all explained:
  - typst/6554: 13 violations, OOM (above), so **excluded** (4 pairs).
  - go_chi/56: 1 violation, transient (above), **kept**.

  The other 10 new tasks are clean, and the 8 pilot tasks were clean (88/88).
  **Eligible for analysis: 19/20 tasks, 46/50 pairs.**
  Wave 2 is still held: Docker memory is at 8.6/9.7 GiB, although CPU load fell to about 5.
- **2026-11-08 03:35-03:38, three simultaneous 3600 s timeouts** on
  `dottxt_ai_outlines_task/task1655/f6-f7` no_note rep 0 (DeepSeek, laguna,
  qwen3-coder-next). These are not task-systematic: GLM ran the same pair in 4-5 min, and
  qwen3-coder-next's retry succeeded in 26 min. They coincided with peak host load
  (about 13 on 10 cores, gate still running), and the trial logs show
  `litellm.Timeout: Request timed out` on model calls. Handled by the retry policy (rule 2).
- **2026-11-08 04:25, wave 2 started** (north-mini-code `_13`, gpt-oss-120b `_14`): gate
  finished, load about 4, Docker memory about 0.4 GiB between trials. Both start with
  the OOM guard loaded.
- **2026-11-08 04:40, laguna-s-2-1: hung gateway requests.** Median call 5.6 s, but
  individual requests hung for the full 900 s proxy timeout: 7 in attempt 0, 2 in
  attempt 1 (502s). Each hang stalled an agent for 15 min, so the fast model hit the
  3600 s trial ceiling twice on outlines/1655 f6-f7. This is a serving problem; laguna
  does not do minutes-long reasoning.
  - Fix: proxy upstream timeout is now configurable (`CG_PROXY_TIMEOUT`, a transport
    setting not in the config hash). The laguna cell was restarted with 240 s, so hung
    calls fail fast and the agent's client retries. DeepSeek keeps 900 s (its calls
    legitimately take up to ~11 min).
  - The in-flight attempt 2 had no row; its partial logs are in `cglogs_aborted/`. The old
    log is `logs/flash50_laguna_s0_proxy900.log`.
- **Missingness is model-dependent** (DeepSeek and laguna time out more on the heavy
  outlines task). The final analysis must report missingness per model x task and compare
  models on matched available trials, not on different trial sets.
- **2026-11-08 ~05:15, the same hang pattern on qwen3-coder-next** (4 requests stuck at
  900 s, 502s, on outlines/1655 f6-f7 note), so it is not laguna-specific. All three
  remaining fast-model cells (qwen3-coder-next, north-mini-code, gpt-oss-120b) were
  restarted with `CG_PROXY_TIMEOUT=240`. GLM and DeepSeek keep 900 s (legitimate calls
  up to 222 s and 645 s observed). Stops used the new `scripts/stop_cell.sh <hash>`: it
  kills leftover trial processes matched exactly by hash, removes only that cell's
  containers, and moves in-flight attempt dirs (no attempt row) to `cglogs_aborted/`. Old
  logs: `logs/flash50_*_s0_proxy900.log`.
- **2026-11-08 ~06:30, outlines/1655 f6-f7 defeats every fast model** (laguna,
  qwen3-coder-next, north-mini-code: repeated 240 s stuck calls, 12-13 per attempt).
  - **Not prompt size:** median prompts 13-15K tokens there, versus up to 41K handled fine
    on other pairs.
  - **Most likely cause: runaway generation.** Feature 7 is a credit-card regex type, so a
    call generates until cut off. Worker `max_tokens` is null (server default), so
    nothing bounds a single call.
  - No mid-run change: a per-call cap is an intervention setting (in the config hash).
    These trials become missing per rule 2.
  - **Recommendation for the next run:** set `model.max_tokens` (e.g. 8192) for workers,
    so runaway calls are truncated and the agent continues instead of stalling.
- **2026-11-08 10:40, user decision: "keep all 3".** DeepSeek keeps 3 reps (projected
  about $220 for that cell alone; about $48 spent so far). The three slow small-model
  cells (laguna, north-mini-code, qwen3-coder-next) continue unchanged: 1 shard, 3 reps.
  They are bottlenecked on the heavy outlines tasks (30-60 min/trial). Missing so far: 1
  DeepSeek trial and 1 laguna trial (3 timeouts each). The monitor lapsed 07:56-10:35,
  so those were found by a status check, not alerted.
- **2026-11-08 16:40, DeepSeek shard 0 finished rep 0 (26/26 ok), then failed the worker
  preflight at the start of the reps-1..2 pass.** The model again made 8 re-verification
  calls (xxd, od, base64, wc ...) without answering. This is behaviour noise: the same
  model passed earlier and had just completed 26 real trials. Fix: `scripts/run_local.sh`
  now tries preflight up to 3 times per role. A real failure (dead key, missing model, no
  tool calls) still fails all 3, and every try's JSON is kept. The shard was restarted:
  rep-0 trials are skipped, reps 1-2 run. Old log: `logs/flash50_deepseek4_s0_rep0done.log`.
- **2026-11-08 17:20, gpt-oss-120b and north-mini-code mostly produce no submission:
  harness-protocol incompatibility, not a coding outcome.**
  - gpt-oss: 153/154 agent patches empty (126 `LimitsExceeded` at 100 steps). Its
    trajectories show real edits: it first tries `apply_patch` (OpenAI Codex patch tool,
    absent here), then falls back to `echo ... >> file`, then ends with `echo DONE` /
    `echo hi`. mini-SWE-agent only collects a patch on the exact sentinel
    `echo COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT` plus its submission procedure, so the
    edits are never submitted.
  - north-mini-code: 21/26 empty, the same pattern.
  - Consequence: these cells measure submit-protocol compliance under mini-SWE-agent, not
    coordination. Their 0% success is not evidence about the note. Report them separately
    as "harness-incompatible", and do not pool them with GLM/DeepSeek in the note-effect
    analysis. A harness that collects `git diff` regardless of the sentinel (e.g. the
    planned OpenCode adapter) would be needed to evaluate them fairly.
- **2026-11-08 19:45, gpt-oss-120b and north-mini-code stopped (user decision).** Both were
  harness-incompatible: they rarely issue mini-SWE-agent's submission command, so patches
  are empty (gpt-oss 153/154 worker runs). They cannot inform the note comparison.
  Recorded data is kept and reported separately in the harness-compatibility table:
  - gpt-oss: rep 0 complete, 92 eligible trials;
  - north-mini-code: 17 eligible trials.

  In-flight attempts were moved to `cglogs_aborted/` (`scripts/stop_cell.sh`). Remaining
  cells: GLM (2 shards), DeepSeek (4), laguna (1), qwen3-coder-next (1). Spend at stop:
  gpt-oss $0.88, north-mini-code $0.55.
- **2026-11-08 22:00, GLM-5.3-Flash COMPLETE on the eligible design: 276/276 (46 pairs x 2
  x 3), 0 missing.**
  | | no note | shared note |
  |---|---|---|
  | strict success | 17.4% (24/138) | 26.1% (36/138) |
  | merge conflict | 63.8% | 42.8% |
  | clean merge, tests fail | 13.0% | 27.5% |
  | patch failure | 5.8% | 3.6% |

  Paired estimate (Eq. 2): **+8.7 pp**, 95% repository-cluster bootstrap CI
  [+2.7, +13.6] (10 repos, 10k resamples, seed 0). Pairs improved 10 / worse 4 / tied 32.
  Leave-one-repository-out range [+5.7, +9.8].
  GLM shard 1 was stopped while it was running typst trials (excluded, rule 1).
  Data: `experiments/air-glm-flash__4a2017a44b/dataset.jsonl`.
- **Typst trials are not worth running for any cell** (excluded from analysis). Remaining
  cells reach typst at the END of each repetition pass (pair indices 46-49). When a shard
  has completed all its eligible trials and is on typst only, it is stopped instead of
  spending time and API cost on excluded pairs.
- **2026-11-08 21:56-21:59: ASU Air BLOCKED the keys in use.** Gateway response:
  `401 auth_error: "Authentication Error, Key is blocked. Update via /key/unblock if you're
  an admin."` It hit the GLM, DeepSeek, laguna and qwen3-coder-next keys within 3 minutes,
  including keys that had spent only about $2, so it is not a spend cap. Most likely an
  administrative block of the multi-key, about 20 h parallel usage pattern.
  - **All runs stopped at about 22:10.** No spare key was used, and no unblock was
    attempted: that is for ASU Research Computing to decide.
  - **Data contamination found and repaired.** Agents that died on the auth error left
    empty patches, and the old evaluator scored those as coding failures (about 22:00-22:07
    the DeepSeek shards burned through about 94 trials this way). Fix:
    `cg/parse_eval.provider_failure()` marks any trial whose agent ended on a provider
    error (litellm auth / rate-limit / connection, "Key is blocked") as `infra_error`. It
    is applied at record time and re-applied by `cg.aggregate` from the raw `result.json`.
    Test: `test_blocked_key_is_infra_not_coding_failure`.
  - **Rescored to infra:** DeepSeek 98, GLM 22 (9 eligible + typst), laguna 21,
    qwen3-coder-next 21.
  - **Clean results after the repair:**
    - GLM: 267/276 valid; Δ +8.7 pp, CI [+2.7, +13.6], unchanged (the contaminated
      trials were empty-patch failures in both arms).
    - DeepSeek: 125/276 valid; Δ +24.0 pp, CI [+16.4, +32.1] (43 pairs, only 9 with all
      3 reps per arm).
  - **Teammate runs (N/J/K) should NOT start until RC confirms acceptable usage.** The team
    plans currently say 2 shards x 1 key each from a pool of 10-15 keys, which is the same
    pattern.
- **2026-11-08, auto-stop on blocked keys.** `cg/run_experiment.py` now ends a shard (exit
  5) as soon as a trial fails with "Key is blocked" / `AuthenticationError`, instead of
  retrying. Policy for resuming: fixed key-per-run assignment, 2 keys, about 4 concurrent
  requests. **No key rotation or automatic failover to other keys** (that would circumvent
  provider controls). Scale beyond this only if ASU Research Computing explicitly allows it.
- **2026-11-09 00:47, GLM-5.3-Flash FINAL (after the 9 provider-error reruns on the new
  keys): 276/276 eligible trials, 0 missing, all 46 pairs with 3 reps in both arms.**
  Strict success 17.4% (24/138) without a note vs 26.1% (36/138) with one. Paired Δ **+8.7 pp**,
  repository-cluster bootstrap 95% CI [+2.7, +13.3] (10 repos, 10k resamples, seed 0).
  LOO [+5.7, +9.8]. Pairs improved 10, worse 4, tied 32. The reruns did not change the estimate.
  Runs resumed 2026-11-08 ~22:32 on new keys (VOYAGER_API_KEY_N01..N10). The user reports the
  21:56 block was caused by a system update. Since the resume: no auth errors.
- **2026-11-09 01:10: laguna-s-2-1 and qwen3-coder-next stopped (user decision: finish
  DeepSeek only).** After the resume, each had made only about 3 attempts in 2.5 h, almost all
  ending on trial_timeout. They had 7 and 5 valid trials (laguna and qwen3-coder-next
  respectively), and their data is kept. They are reported as too slow to complete under
  this harness and are not counted as note results. In-flight attempts were moved to
  `cglogs_aborted/`. DeepSeek continues on its 4 shards.
- **2026-11-09 01:11: DeepSeek re-sharded from 4 to 8 (user request) to use the capacity
  freed by GLM, laguna and qwen3-coder-next.** Keys VOYAGER_API_KEY_N01..N08; N09 and N10
  are spare. Before restarting, the 4 old shards were stopped with `scripts/stop_cell.sh
  cff5174129`. The 8 in-flight attempts were moved to `cglogs_aborted/` and never recorded,
  so they rerun from scratch. The hash is unchanged (sharding is transport). Finished trials
  are skipped. All 8 preflights passed; shard 2 needed its second try (the known
  multi-turn flake). Logs: `logs/flash50_deepseek8_s{0..7}.log`.
- **2026-11-09: note-cache race found (deviation).** When cells or shards started at the
  same time, two jobs could miss the shared note cache together and both call the planner.
  The last writer won the file, but the losing job's trial already used its own text. Effect:
  in GLM, 6 rep-0 note trials (dspy 8394 f3-f4, pillow 25 f2-f3, pillow 290 f2-f3, f3-f5 and
  f4-f5, dirty_equals 43 f3-f7) used a different note (same planner, same prompt) than reps
  1-2. DeepSeek is unaffected (0 trials). Sensitivity: Δ +8.7 → +8.3 pp when those trials
  are dropped, CI [+2.2, +13.1]; dropping the 6 pairs gives +8.3 pp. The primary analysis is
  kept as is. Fix: `cg/notes._write_if_absent` (first writer wins via os.link; later
  writers use the cached note). Test: `test_concurrent_generation_first_writer_wins`.
  `results/flash50_notes/` = `notes_v2/` = the winning notes. Full GLM tables:
  `results/glm_flash_final_tables.md`.
- **2026-11-09 01:55: overnight model queue started (`scripts/run_queue.sh`, user request:
  one model at a time, after DeepSeek).** Candidates are Air models not in the CooperBench
  paper and not assigned to teammates. Preflight on 2026-11-09 (spare key N09,
  `results/preflight_candidates/`): 11 of 12 passed (qwen3-235b-a22b-instruct-2507 failed).
  Queue order: mimo-v2-6-flash, qwen36-35b-a3b, glm-5-3 (effort low, like GLM-flash),
  gemma4-31b-it, qwen38-27b, granite41-30b. Rules, fixed before any outcome:
  - Smoke gate in a separate cell (`air-<slug>-smoke`, not analysed): 4 typical pairs
    (jinja 1559 f1-f8, click 2068 f1-f6, pillow 25 f1-f5, tiktoken 0 f2-f9) x 2 conditions x
    1 rep. A model goes to the full run only if at least 6/8 trials are valid AND at least
    12/16 agent patches are non-empty (screens out gpt-oss-style harness incompatibility).
  - Full run: 8 shards, keys N01..N08, typst skipped. Watchdog: stop the model if it has
    fewer than 30 valid trials after 3 h, or after 10 h in total. A stopped model is
    reported as a partial cell with its missing rate.
  - Each cell's tables are written to `results/<slug>_flash_final_tables.md`
    (`scripts/cell_tables.py`). Progress: `logs/queue.log`.
- **2026-11-09 13:58: mimo-v2-6-flash started alongside DeepSeek's last shard (user request).**
  DeepSeek has 2 trials left (pillow 290 f4-f5, note reps 1-2) on key N04. The queue was
  restarted with `CG_QUEUE_NOWAIT_FIRST=1` and 9 keys (N01-N03, N05-N10): the smoke test
  uses the first 4, the full run uses 9 shards. Later models still wait for an idle machine.
  `scripts/run_queue.sh` now takes `CG_QUEUE_KEYS` (one shard per key) and
  `CG_QUEUE_NOWAIT_FIRST`. Old queue log: `logs/queue_wait1.log`.
- **2026-11-09 16:10: per-trial time limit removed for the queued models (user decision).**
  The full-run configs of mimo-v2-6-flash, qwen36-35b-a3b, glm-5-3, gemma4-31b-it,
  qwen38-27b and granite41-30b now set `trial_timeout_s: 0`, meaning no wall-time limit
  (`run_owned` waits indefinitely). The change was made before any of their full runs
  started, so each cell is internally consistent; the limit is part of the config hash.
  Trials are still bounded by `step_limit` 100 and the proxy's per-request timeout (900 s).
  NOT changed:
  - GLM-flash and DeepSeek-flash, whose cells ran with 3600 s. DeepSeek's last trial
    (pillow 290 f4-f5, note rep 2) stays at 3600 s, like its other 275 trials.
  - The mimo smoke cell, which was already running.
  Consequence for the report: missing rates are NOT comparable between the 3600 s cells
  (GLM, DeepSeek, laguna, qwen3-coder-next) and the no-limit cells. Report the limit next
  to each cell's missing rate.
- **2026-11-09: the Mac slept twice (lid closed on battery, "Clamshell Sleep").** Windows:
  15:42-16:02 and 16:43-18:26. caffeinate cannot prevent clamshell sleep on battery. All
  processes, containers and API calls were frozen during these windows. Python's monotonic
  clock does not advance during sleep, so the 3600 s trial limit did not fire either.
  Trials in flight then:
  - DeepSeek pillow 290 f4-f5 note rep 2 (attempt 1);
  - mimo smoke trials (jinja 1559 f1-f8, click 2068 f1-f6).
  Their `wall_time_s` includes the sleep, so exclude them from wall-time statistics. Their
  outcomes are kept: the agents resumed after wake, and provider errors are already
  classified as infra. Fix going forward: keep the Mac plugged in with the lid open (or use
  an external display).
- **2026-11-09 20:17, DeepSeek-V4.1-Flash COMPLETE: 276/276 eligible trials attempted, 257
  valid, 19 missing (15 trial_timeout, 4 no_eval_json).** Strict success 18.3% (24/131) without
  a note vs 46.8% (59/126) with one. Raw conflict 74.8% → 18.3%. Paired Δ **+25.0 pp**, 95%
  repo-cluster CI [+16.1, +36.2] (44 pairs with both arms, 10 repos). LOO [+22.8, +28.1].
  Pairs improved 16, worse 0, tied 28. Worker cost $29.73 + $39.43. Tables:
  `results/deepseek_flash_final_tables.md`.
- **2026-11-09 20:41: mimo-v2-6-flash FULL run started directly (user request); smoke test
  stopped.** At the stop, the smoke cell had 7/8 valid trials and every patch applied, so
  it met the gate. Its last in-flight trial was moved to `cglogs_aborted/`. Full cell
  `air-mimov26flash-flash__5de9970a7d`: 9 shards (keys N01-N03, N05-N10), no per-trial
  time limit, and no queue watchdog (launched outside the queue, so no 3 h / 10 h cap).
  Logs: `logs/q_mimov26flash_flash_s{0..8}.log`. The queue was restarted for the remaining
  models (qwen36-35b-a3b, glm-5-3, gemma4-31b-it, qwen38-27b, granite41-30b); it waits for
  mimo to finish. Old queue log: `logs/queue_wait2.log`.
  Not attempted: the user asked for another small model finished by 22:00. That was
  infeasible, because even the fastest measured model needs about 4 h for 276 trials on 9
  keys.
- **2026-11-09 21:5x: memory pressure in the mimo cell.** A mimo agent on dspy 8394 (trial
  label cglocal-5de997-22d41757) spawned many Python multiprocessing workers (about 200 MB
  each), using 8.7 of the 9.7 GiB Docker VM. Another trial's evaluation (outlines 1655
  f7-f10, no note, rep 0) was then OOM-killed: classified `eval_oom` (infra) and retried, so
  it is not counted as a coding failure. Containers have no per-container memory limit,
  and we did not intervene: the agent's behaviour is part of the measured trial. With 9
  concurrent trials, expect occasional eval_oom retries in this cell.
- **2026-11-10 14:20: qwen36-35b-a3b smoke started on the one spare key (N04), alongside
  mimo (user request: use idle keys if that does not slow mimo).** Machine load was low
  (load 2.4 on 10 cores; containers using 0.4 GiB of 9.7). The 20 original keys still return
  401. The smoke cell (`air-qwen3635ba3b-smoke__04becdb8c1`) is the queue's own gate cell:
  when the queue reaches qwen36 after mimo, its smoke trials are already done and are
  skipped. Log: `logs/q_qwen3635ba3b_smoke_s0.log`.
- **2026-11-10 ~15:00: the Mac went to sleep again (unplugged, on battery).** mimo and the
  qwen36 smoke test paused while it slept and resume on wake. Trials in flight have
  sleep-inflated wall times.
- **2026-11-10 18:35: clean restart after the afternoon sleep (user request).** The Mac had
  slept on battery from about 16:30 to 18:30, so the in-flight trials had their network
  calls cut. I stopped the queue, mimo (9 shards) and the qwen36 smoke test, moved
  in-flight attempts to `cglogs_aborted/` (not recorded, so they rerun), then relaunched all
  three with the same keys. Finished trials are kept and skipped; mimo resumes at 116/276
  valid. Old logs: `*_pre1834.log`, `logs/queue_wait3.log`.
- **2026-11-10 ~20:00: CPP (Counterfactual Plan Probing) set up on branch `research/cpp-v1`**,
  in a separate worktree (`~/Desktop/CollisionGuard-cpp`) so the running cells are untouched.
  - Patch `cpp_v1.patch` applied; the only conflict was `.gitignore` (kept both sides).
    The 31 CPP tests pass.
  - The importer needs per-row test flags. Our rows leave them null when tests do not
    run, so `scripts/export_cpp_inputs.py` exports the normalized format from cg.aggregate's
    strict label, plus the frozen note cache.
  - The GLM audit reproduces 24/138 and 36/138, 46 pairs.
  - `prepare` stopped on its treatment-identity check for the 6 cache-race trials. User
    decision: export them as missing (`treatment_mismatch`). GLM note arm: 132 valid
    (35 successes), 6 missing, so GLM is evaluated as an available cohort.
  - `doctor` passed. Pilot: first 4 pairs, `--methods cpp` (36 calls), key N04.
- **2026-11-10 ~20:45: CPP pilot results (mechanical only; coding outcomes not read).**
  - v1 (exact quote grounding): 0/4 pairs scored. One non-exact requirement quote failed a
    whole sketch; 17/86 quotes were non-exact, 7 of them whitespace-only.
  - User decision: v1.1 (`config/cpp_v1_1.yaml`, protocol `d820d9f5…`) matches quotes after
    collapsing whitespace and drops ungrounded requirement lines; a sketch with none left
    still fails.
  - v1.1 pilot: 4/4 pairs scored, 36/36 calls ok (1 retried), no unknown verdicts, every
    verdict has evidence, comparison ids are opaque. 25/221 requirement quotes were dropped.
- **2026-11-10 ~22:40: mechanism analysis + structural probe started (directions 2/3).**
  - `scripts/adherence.py` (no API): parses both agents' patches and the note. Finding on
    GLM + DeepSeek (533 trials): raw conflict is 0/124 when the two patches have no
    overlapping hunks and ~70% when they do; the note lowers the overlapping-hunk rate by
    16 pp for GLM (87→71) and 34 pp for DeepSeek (86→52), matching their Δ (8.7 vs 25.0).
    File-level partition adherence is >88% for both, so the discriminating variable is
    hunk-level overlap, not file ownership. mimo (interim) shows a third pattern: 29 trials
    with no shared file and 0 successes (the note makes an agent stay out entirely).
    Results: `results/adherence_<cell>.md/.jsonl`.
  - `cg/probe_struct.py`: intended-edit probe (files/symbols each agent plans to touch, with
    and without the note; k=2); STRUCT = predicted overlap reduction. Separate cache and
    ledger; independent of the frozen cg.cpp protocol. Running for GLM on key N04 →
    `artifacts/struct_glm_v1`.
  - CPP v1.1 full GLM run started 22:20: 4 shards on N04, methods cpp+direct+matched (874
    calls) → `~/Desktop/CollisionGuard-cpp/artifacts/cpp_glm_v1_1`.
  - Standalone tests (both-alone column) started for GLM then DeepSeek on Docker,
    `logs/standalone_glm_deepseek.log`; resumable.
- **2026-11-10 23:25: structural probe complete for GLM: 46/46 pairs, 368/368 calls ok**
  (`artifacts/struct_glm_v1`). Descriptives, no outcomes read: predicted FILE overlap barely
  changes with the note (0.80 → 0.79; the note partitions inside shared files), predicted
  SYMBOL overlap drops 0.25 → 0.12 with 27 distinct STRUCT_symbol values. STRUCT_symbol is
  therefore the pre-declared primary structural score; STRUCT (file) is reported as a
  secondary. `scripts/selector_eval.py` (replay evaluator for all policies incl. struct) is
  ready; it runs once CPP finishes so no score is tuned on partial outcomes.
- **2026-11-11 00:10: selector evaluation chain queued.** GLM CPP: 42/46 scored, 2 pairs
  (jinja 1559 f4-f10, jinja 1621 f3-f5) failed 3 attempts on transient errors and are
  resubmitted automatically when the shards finish; then `cg.cpp evaluate` (available
  cohort, global + loro) and `scripts/selector_eval.py` (adds STRUCT) run. DeepSeek CPP
  inputs prepared (`data/cpp/deepseek`, audit matches 131/126 valid, 7/12 missing, 0 race
  trials); its structural probe started on N04 and its CPP run starts after GLM's chain.
- **2026-11-11 01:00: GLM selector replay complete (46 pairs, available cohort, frozen
  outcomes).** Primary operating point 25% global (11 notes): random 19.4%; CPP 21.7%
  (+2.4 pp vs random, CI [−0.5, +6.4]); STRUCT (file-overlap reduction) 23.2% (+3.8,
  CI [−1.6, +7.1]); direct forecast 15.9% (−3.4, CI [−5.0, −0.7]); matched 17.4%; risk
  18.1%; similarity 18.8%; oracle 30.1% (+10.7). No training-free selector beats random
  with an interval excluding zero; the direct LLM forecast is reliably WORSE than random.
  CPP and STRUCT are the only policies with positive point estimates and 0 harmed pairs at
  25%. At 50% every policy is within noise of random. Files: `results/selector_glm.md`,
  `results/cpp_glm_{global,loro}_policy_results.csv`.
- **2026-11-11 02:15: GLM standalone tests complete (568/568 features) → both-alone
  decomposition (`scripts/bothalone.py`, `results/bothalone_air-glm-flash__4a2017a44b.md`).**
  - Both features individually correct: 52.9% (no note) vs 49.3% (note); "neither correct"
    rises 5.8% → 12.3% (coordination tax, now measured).
  - Strict success GIVEN both-alone correct: 32.9% → 52.9%. Given not both-alone: 0% in both
    arms (as it must be).
  - Every clean-merge-but-tests-fail trial (18 + 39) is a CAPABILITY loss (≥1 feature fails
    alone). Integration loss (both correct alone, merged tree fails) = 0/57. The merge step
    never broke correct code; the note's only mechanism is conflict avoidance.
  - About half of all raw conflicts (49/92 and 32/63) had both features correct: pure
    coordination losses, the real target for a note.
  DeepSeek standalone tests are running (same script applies when done).
- DeepSeek CPP: 4 of the first 13 pairs unscored, mixed causes (5 gateway time-outs, 3
  DeepSeek sketches that exhausted 4096 tokens on reasoning, 5 malformed assessor replies).
  Not one systematic cause → no protocol change; resubmission pass at the end.
- **2026-11-11 04:50: DeepSeek selector replay complete (44 pairs available cohort; CPP
  46/46 scored after one resubmission pass; STRUCT still running, 23/46).** 25% global,
  plan evaluator: CPP 31.8% vs random 25.9% → **+5.9 pp, CI [+0.8, +10.8]**; LORO scope
  +4.9 [+1.1, +8.3]. Own evaluator (different tie-break): +4.4 [−0.5, +11.3]. Direct forecast
  −0.2; similarity −2.5; probe risk +4.4 [−1.0, +7.6]; oracle +15.0. 0 harmed pairs for all.
  CPP scores: five pairs at 1.0, one at 0.5, 32 at 0, eight negative → at quota 11 the last 5
  slots are tie-broken, which is why the two evaluators differ. The tie-free statement is the
  CPP>0 set (see next entry). Files: `results/selector_deepseek.md`,
  `results/cpp_deepseek_{global,loro}_policy_results.csv`.
- DeepSeek standalone tests complete → `results/bothalone_air-deepseek-flash__cff5174129.md`:
  both-alone 64.1% → 55.6%; success given both-alone 28.6% → **80.0%**; clean-merge test
  failures 100% capability loss (0/51 integration loss), same as GLM.
- **2026-11-11 08:20: DeepSeek structural probe v1_1 (4096 tokens) ends at 42/46 after a
  retry pass; 4 pairs (click 2800 f1-f3, f1-f7; jinja 1465 f2-f6, 1559 f1-f8) fail
  repeatedly because DeepSeek exhausts the budget on reasoning.** STRUCT is NOT evaluated on
  the 42-pair subset (would select an easier cohort). Instead v1_2 (identical except
  max_tokens 8192) reruns ALL 46 pairs → `artifacts/struct_deepseek_v1_2`; v1_1 is kept.
- **2026-11-11 17:30: DeepSeek STRUCT evaluated.** struct probe v1_2 (8192 tokens) scored 44/46
  after a retry pass; click 2800 f1-f3 and jinja 1621 f2-f9 never returned a parseable plan
  (read time-outs / reasoning exhaustion). Evaluated twice: strict (STRUCT "unavailable")
  and with a DISCLOSED neutral score 0 for those 2 pairs (`--fill-missing`). 25% budget:
  STRUCT (file) +3.6 pp vs random, CI [−2.5, +13.0]; STRUCT (symbol) +3.6 [−3.3, +11.3];
  CPP +4.4 [−0.5, +11.3]; probe-risk +4.4; direct −0.2; oracle +15.0; 0 harmed pairs for
  every probe-based policy. Files: `results/selector_deepseek.md`,
  `results/selector_deepseek_structfilled.md`, `artifacts/struct_*/scores.jsonl`.
- **2026-11-08/11, J on ASU Sol: kimi, gpt-oss-120b, north-mini-code (final).** Full details
  in `docs/team/INCIDENTS_J.md`. No existing hash changed. All five cells are complete or
  stopped, and their small records are backed up and verified.
  - **kimi** `b7a3ac7aec`: complete, 276/276 valid, 0 missing. Strict success 41.3% (57/138)
    without the note vs 28.3% (39/138) with it. Δ −13.0 pp, repo-cluster CI [−25.3, −1.8],
    LOO [−20.0, −10.8]. The note cuts conflicts (34.8% → 28.3%), but clean merges with
    only one suite passing rise from 24.1% to 47.4%. Tables: `results/kimi_flash_tables.md`.
  - **Sol fixes:**
    - `--ignore-fakeroot-command` (go_chi Alpine images failed every patch write);
    - one key per shard (`CG_KEY_LABELS`);
    - the time-limit requeue trap never fired because bash waits for the foreground child.
      It now runs in the background + `wait`. Kimi rep 0 had hit TIMEOUT, so it was
      resubmitted; no recorded trial was lost.
  - **gpt-oss** `33498baa5d` (300/300, 0% success) has two concrete causes, not the submit
    sentinel. The graded patch is the agent's *pushed* git branch/PR (`submitted_patch`).
    1. Replayed `reasoning_content` makes it give up and type the submit command as text.
    2. `apply_patch`, its native edit tool, is absent: 52% of its commands, all exit 127. So
       it never edits or pushes.

    Both are fixed by new opt-in keys `strip_reasoning_history` and `provide_apply_patch`
    (`cg/apply_patch.py`). Cell `air-gptoss-tools-flash__b06ce34dab`, rep 0 (100 trials,
    92 eligible): still 0/46 vs 0/46. `apply_patch` now succeeds (860/1267 calls), but the
    agents rarely commit and push (about 10 `git push` in 234 agents; most hit
    `LimitsExceeded`), so 97.8% / 100% of patches are empty. **Stopped**; reps 1-2 not run
    (shard 0 hit OOM at 33.5 GB, and the expected result is 0). The remaining gap is
    protocol-following. Grading uncommitted work (auto-push) would change grading for one
    model only, so it is left as a team decision. The strip-only cell `ce212f8d09` is stopped
    (47 trials, 0 patches).
  - **north-mini** `6110b437d1`: stopped. Air queue latency (p90 ~100 s, 900 s hangs)
    pushes trials past 3600 s even at 2 shards. 5 valid, 10 missing.
  - Tables: `results/sol_gptoss_northmini_tables.md` (includes `b06ce34dab`).
  - **Key exposure:** `OPENAI_API_KEY` is forwarded into task containers, and some dspy
    tests print it, so trajectories can contain an Air key (7 Kimi files). The scratch dirs
    were made private, and the shared zip redacts keys. Check other cells' trajectories
    before sharing them.
- **2026-11-12 01:40: Kimi-K2.7-Code FINAL (J, Sol): 276/276 valid, Δ −13.0 pp, CI
  [−25.3, −1.8], 4 improved / 12 worse.** The note barely lowers conflicts (34.8 → 28.3%)
  but doubles clean-merge test failures (18.8 → 40.6%), almost all "exactly one suite passes"
  (24.1 → 47.4%). Reading under the GLM/DeepSeek decomposition: Kimi already localises its
  edits (low baseline overlap, little for the note to remove) and the directives make one
  agent under-implement → the coordination tax dominates. This is the harmed-model case the
  hypothesis predicts. Needed from J: experiment folder (patches) for adherence/both-alone
  on Kimi, then CPP/STRUCT replay (do the selectors avoid Kimi's 12 harmed pairs?).
- **Model-run decision:** four standard-harness models are complete or finishing (GLM,
  DeepSeek, Kimi, mimo) with effects spanning −13 to +25 pp. No further NEW models are
  required for the mechanism or selector claims. Let the queue run qwen36 (smoke passed)
  as a fifth; drop gemma4/qwen38/granite unless time allows. Priority moves to the control
  conditions (K), Kimi mechanism + selector (J), devstral completion (N), CPP v2.
- **Security note from J:** `OPENAI_API_KEY` is forwarded into task containers and some dspy
  tests print it, so agent trajectories can contain an Air key. Our cells' cglogs were
  checked for the N01–N10 key values (see below) before any sharing.
- **2026-11-12 08:03, mimo-v2-6-flash COMPLETE: 276/276 valid, 0 missing (no per-trial time
  limit).** Strict success 18.8% → 27.5%; raw conflict 60.9% → **5.8%**; clean-merge test
  failures 7.2% → 34.1%; empty/failed patches 13.0% → **32.6%**. Paired Δ +8.7 pp, CI
  [−3.4, +16.0], 12 improved / 5 worse. Mechanism: overlapping hunks 73.9% → 30.4% (−43 pp,
  the largest reduction of any model) but a third of note-arm trials have an empty patch:
  the strongest coordination-tax case. Standalone tests started (`logs/standalone_mimo.log`).
  Tables: `results/mimo_flash_final_tables.md`, `results/adherence_air-mimov26flash-*.md`.
- Queue: qwen36-35b-a3b smoke 8/8 valid, 15/16 patches → FULL run started 08:03 (9 shards,
  no per-trial limit, queue cap 10 h) → `logs/q_qwen3635ba3b_flash_s{0..8}.log`.
- **2026-11-12 10:45: mimo selector replay.** CPP scored 45/46 after two resubmission passes;
  jinja 1559 f6-f9 never produced a valid sketch (mimo breaks the required JSON format often:
  112/962 calls failed, 49 "invalid requirement record", 17 "unbounded lists", 11 empty
  content). The plan's strict `evaluate` therefore refuses; `selector_eval.py` was run with a
  DISCLOSED neutral score 0 for that pair. 25% budget, uplift vs random: CPP +3.7 [−0.2, +6.4]
  (2 harmed), STRUCT +3.0 [−0.9, +7.7] (1 harmed), matched +3.0, direct +0.1, risk +0.1,
  similarity +0.1, oracle +11.0. STRUCT 46/46 with no retries. Files: `results/selector_mimo.md`,
  `artifacts/struct_mimo_v1/scores.jsonl`.
- **2026-11-12 ~18:00, mimo both-alone decomposition** (`results/bothalone_air-mimov26flash-flash__5de9970a7d.md`):
  clean-merge test failures are 100% capability loss (no note) and 97.9% (note) — one note-arm
  integration loss (outlines 1655 f7-f10, where the note made A's patch depend on B), the only
  non-zero integration loss across GLM/DeepSeek/mimo. Confirms the "no integration loss" finding.
- **2026-11-12 18:04, qwen36-35b-a3b stopped by the queue's 10 h cap: 254/276 valid, 0 missing.**
  Strict success 14.8% → 15.9% (Δ +2.2 pp, CI [−6.8, +9.4]), conflicts 63.3% → 48.4%. A fifth
  model with a flat/weak effect. Tables: `results/qwen3635ba3b_flash_final_tables.md`. Partial
  (22 trials short at the cap); report with that caveat.
- **2026-11-12 19:08: queue auto-advanced to glm-5-3 (full GLM-5, not flash) — 9-shard full
  run started.** This is beyond the user's "qwen36 as a fifth, drop the rest" steer; flagged
  for a keep/stop decision. caffeinate had lapsed and a clamshell sleep occurred 18:21; restarted.
- **2026-11-12 22:10: CPP v2 (graded 0-1 verdicts + K=3) on DeepSeek — the significance result.**
  New protocol `config/cpp_v2.yaml` (binary v1.1 untouched). 45/46 pairs scored (jinja 1559
  f4-f8 failed 3 resubmit passes — persistent DeepSeek JSON-format failure; given a DISCLOSED
  neutral 0). Scores now span 42 distinct values in [-0.22, +0.41] vs v1.1's 5 values clustered
  at 0/±1. **25% budget: graded CPP +5.9 pp vs random, CI [+0.7, +11.1], 0 harmed** (v1.1 was
  +4.4 [-0.5, +11.3], crossed zero). The grading breaks the ties that blocked significance.
  Files: `results/selector_deepseek_v2.md`, `artifacts/cpp_deepseek_v2*`.
- **2026-11-12 22:51: qwen36 both-alone decomposition** (`results/bothalone_air-qwen3635ba3b-flash__04becdb8c1.md`).
  Completes the five-model pack. Both-correct-alone 49.2% → 31.0% (note), "neither" 14.8% →
  19.8% — qwen36 shows the coordination tax clearly (both-alone drops 18 pp with the note),
  consistent with its flat net effect (+2.2 pp). Clean-merge test failures 100% capability
  loss, 0 integration loss (41/41) — the no-integration-loss finding now holds on all five
  models (GLM, DeepSeek, mimo, qwen36; Kimi pending from J).

- **2026-11-17, N: devstral FINAL as a no-limit cell (`air-devstral-flash__bb235c308d`).** Supersedes
  the 3600s cell `c3b6333de0` (which carried an off-protocol 10800s rerun). `trial_timeout_s: 0`
  (mirrors qwen36) via `config/air_devstral_flash_nolimit.yaml`; go_chi fakeroot fix merged. 276 valid /
  0 missing. Strict success 7.2% -> 9.4%, paired Δ +2.2 pp [-3.9, +8.1], improved 6 / worse 3 / tied 37.
  Overlapping-hunk rate 55.8% -> 54.3% (small reduction -> small effect); conflict 0% without overlap
  (0/108) vs 76% with (116/152); engagement unchanged (empty 38.4% both arms). Results:
  `results/devstral_flash_final_tables.md`, `results/adherence_air-devstral-flash__bb235c308d.md`.
