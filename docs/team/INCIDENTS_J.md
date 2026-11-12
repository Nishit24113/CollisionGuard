# J's run log and incidents (ASU Sol, 2026-11-08/11)

Cells run on Sol by J: kimi (`b7a3ac7aec`, J's own), plus gpt-oss-120b and north-mini-code,
taken over from Rhythm on 2026-11-08 20:49. Results: `results/kimi_flash_tables.md`,
`results/sol_gptoss_northmini_tables.md`. Code changes are listed at the end. **No existing
config hash changed.**

## Summary

| Cell | Hash | State (final, 2026-11-11) | Strict success (no note / note) |
|---|---|---|---|
| kimi-k2-7-code | `b7a3ac7aec` | complete, 276/276 valid | 41.3% / 28.3%, Δ −13.0 pp [−25.3, −1.8] |
| gpt-oss-120b | `33498baa5d` | complete | 0/276: harness problems (below) |
| gpt-oss-120b, reasoning stripped | `ce212f8d09` | stopped at 47 trials | 0/47: `apply_patch` missing |
| gpt-oss-120b, reasoning stripped + apply_patch | `b06ce34dab` | stopped after rep 0 (100 trials) | 0/46 / 0/46: agents rarely push |
| north-mini-code | `6110b437d1` | stopped | 5 valid, 10 missing (Air latency) |

## Sol setup problems (fixed; no effect on results)

- **Private repo:** `git clone` asks for a password on Sol. Copied with `rsync` from a laptop
  instead.
- **Image build:** it reported COMPLETED but produced 0 `.sif` files, because `mksquashfs` was
  missing. Fix: `mamba install -p <env> -c conda-forge squashfs-tools`. One image hit a
  transient TLS error and was rebuilt.
- **go_chi images (Alpine) fail under `--fakeroot`:** Sol falls back to the `fakeroot`
  command, and those images lack it (`faked: not found`), so every patch write failed. The
  first gate failed with 27 violations for this reason. Fix: add `--ignore-fakeroot-command`
  in `cg/apptainer_backend.py` and `scripts/docker2apptainer`. Gate 773469 then passed.
- **One key per shard:** `run_sol_api.sbatch` now takes `CG_KEY_LABELS="L0 L1 ..."` (array task
  k uses word k+1).

## Time-limit requeue never fired (fixed; no data lost)

`#SBATCH --signal=B:USR1@120` sends the warning to the batch shell. Bash runs a trap only
after its foreground child exits, so the trap waited for `run_experiment` and Slurm killed
the job at 12 h. Kimi rep 0 (773470) ended TIMEOUT, so the `afterok` reps job (773471) was
cancelled, and Kimi sat idle for about 1.5 h.

- **Fix:** run `run_experiment` in the background, then `wait $!`, so the trap fires within
  seconds.
- **Data:** only the trial in flight is lost, and resume re-runs it, so no recorded trial
  is lost.
- **Resubmitted** as 825194 / 825195.

## Air gateway changes during the run

- **Cost headers gone:** `x-litellm-response-cost` / `x-litellm-key-spend` are no longer
  returned, and the headers are now `x-obleth-*`. T5 therefore shows $0.00; use the token
  counts.
- **Stray calls in Kimi:** 192 requests to `gpt-4o-mini` / `gpt-3.5-turbo` returned 404
  ("not registered"). They carry no trial tag (likely library code run by task tests), cost
  nothing, and `proxy_audit` passes.

## north-mini-code: Air queue latency, not our setup

- **Evidence:**
  - Every trial hit the 3600 s limit. 30 of 32 attempts at 4 shards and at 2 shards
    timed out.
  - Latency is p50 11 s, p90 98 s, and 51 calls hung for 900 s (502).
  - The delay is queueing at Air, not generation: one call took 300 s for 76 completion
    tokens. Kimi on the same nodes had p50 4 s.
- **What I tried:** 2 shards instead of 4 (shard count is not in the hash). Latency improved
  a little but stayed at p90 55-90 s all night.
- **Outcome:** stopped, with 10 trials final as `trial_timeout`. A fair run needs a longer
  trial limit (a new hash, like the queue's `trial_timeout_s: 0` cells) or a faster Air
  backend.

## gpt-oss-120b: two harness problems, both fixed in a new cell

Rhythm's 2026-11-08 entry calls these cells harness-incompatible. Two corrections:

- **What gets graded:** the patch is not collected through the submit sentinel. `adapter.py`
  grades `git_connector.submitted_patch(env)`, which is the agent's pushed PR or branch. An
  agent that never pushes gets an empty patch, whatever its exit status.
- **The cause:** two specific problems, each fixable inside mini-SWE-agent.

### 1. Replayed reasoning makes it give up

- **What happens:** mini-SWE-agent sends each earlier assistant turn back with its
  `reasoning_content` and `provider_specific_fields`. With that history, gpt-oss decides it
  has failed ("We cannot apply patches. Time's up.") and writes
  `echo COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT` as plain text instead of a tool call. Every
  later turn is then a FormatError until `LimitsExceeded`.
- **Evidence:** replaying one failing conversation (`dspy 8394 f3-f4`, agent 3, first 28
  messages, key 13):
  - with the reasoning history: 2/3 tries gave up as text;
  - without it: 3/3 made a correct tool call.
- **Fix:** `model.strip_reasoning_history: true` removes those fields from assistant turns
  before each request (`cg/cooper_run.py`, worker only). `cg.record_proxy` logs
  `n_reasoning_history` per request, and `cg.proxy_audit` fails unless it is 0 everywhere.
  In cell `ce212f8d09` the check passed on 9473/9473 requests. Agents made 32-77 tool calls
  (was 3-41), and the first bad reply came later.

### 2. `apply_patch` does not exist in the images

- **What happens:**
  - gpt-oss edits with OpenAI's patch format (`*** Begin Patch` / `*** Update File:` /
    `@@` / `-` / `+`).
  - In `ce212f8d09`, 1983 of 3802 commands (52%) were `apply_patch`, all failing with
    exit 127.
  - 40 more were `git apply` fed the same format ("No valid patches").
  - Agents never changed a file, so they never pushed: 47/47 trials had empty patches.
- **Fix:** `model.provide_apply_patch: true` installs `cg/apply_patch.py`. It intercepts only
  `apply_patch ...` and `git apply` + this format in `DockerEnvironment.execute`. It reads
  and writes the files through the same container exec, as base64, so it works in any image
  with `base64`, including Alpine. It changes nothing unless every hunk matches, then
  returns `Success. Updated the following files: ...` or a clear error. Every other command
  is untouched. The module's sha256 is part of the config hash.
- **Evidence:** replaying 88 real gpt-oss `apply_patch` commands from `ce212f8d09` inside the
  real task images, each on a clean checkout: 67 applied (52 with a visible diff; the rest
  add untracked files). Before, 0 could apply. Most of the 21 failures are hunks whose old
  lines are not in the clean file, because they were written after earlier edits.

### Result of `b06ce34dab`: still 0, for a third reason

- **Outcome:** rep 0, 100 trials, 92 eligible: 0/46 vs 0/46 strict success; 45/46 and
  46/46 patches empty.
- **What changed:** `apply_patch` now runs (860 of 1267 calls succeed) and the reasoning check
  passes. But agents edit files and then run out of their 100 steps without `git commit` /
  `git push`: about 10 pushes in 234 agents, most ending `LimitsExceeded`. Only pushed work
  is graded.
- **Decision:** stopped; reps 1-2 not run. Shard 0 hit OOM at 33.5 GB (32 GB requested), so
  the dependent reps job was cancelled, and the expected result is still 0. What remains is
  the model not following the submit protocol. Grading uncommitted work (auto-push) would
  change grading for one model only, so it is a team decision, not a harness fix.

**Comparability:** `b06ce34dab` gives gpt-oss an editing tool that other models don't use.
This is the standard harness for gpt-oss, but report it next to that cell.

## Jobs and keys

| Cell | Jobs | Keys |
|---|---|---|
| gate (fakeroot fix) | 773469 (passed) | none |
| kimi `b7a3ac7aec` | 773470/773471 (timeout bug), then 825194/825195 | 01-04 |
| gpt-oss `33498baa5d` | 773922/773923 | 05-08 |
| north-mini `6110b437d1` | 773924/773925 (4 shards), then 793546/793548 (2 shards) | 09-12, then 09-10 |
| gpt-oss `ce212f8d09` | 838341/838342 (cancelled) | 05-08 |
| gpt-oss `b06ce34dab` | 858748/858749 (never started), then 864040 (OOM on shard 0) / 864041 (cancelled) | 05-08 |

Diagnostic key: 13, used only for the replays. Key 14 has not been used. Results live under
`/scratch/jkarangi/collisionguard/experiments/`; small records are backed up to
`~jkarangi/collisionguard_results/`, and the backups for 33498baa5d and 6110b437d1 are
verified.

## Code changes on this branch (`jash/sol-runs`)

- `cg/apptainer_backend.py`, `scripts/docker2apptainer`: `--ignore-fakeroot-command`.
- `scripts/run_sol_api.sbatch`: `CG_KEY_LABELS`; background run + `wait` for the requeue
  trap.
- `cg/cooper_run.py`, `cg/run_experiment.py`: `strip_reasoning_history` and
  `provide_apply_patch` switches, passed to each trial as `CG_*` environment variables.
- `cg/apply_patch.py` (new), `tests/test_apply_patch.py`, `tests/test_strip_reasoning.py`.
- `cg/record_proxy.py`, `cg/proxy_audit.py`: `n_reasoning_history` and its audit check.
- `cg/provenance.py`: the new keys enter the identity only when on, so every existing hash
  is unchanged. Checked: glm 4a2017a44b, deepseek cff5174129, kimi b7a3ac7aec, gpt-oss
  33498baa5d, north-mini 6110b437d1.
- `config/air_gptoss_noreason_flash.yaml`, `config/air_gptoss_tools_flash.yaml` (new cells).
- Tests: 42 pass.

## Key exposure in trajectories

- **What happened:** `OPENAI_API_KEY` is forwarded into task containers, and some dspy tests
  print it. 7 Kimi trajectory files contain an Air key.
- **Done:** the Sol dirs are now private (`chmod g-rwx,o-rwx`; they had been group-readable),
  and the shared results zip redacts keys (verified: 0 left). Nothing on this branch contains
  a key.
- **For other cells:** check the trajectories before sharing them.
