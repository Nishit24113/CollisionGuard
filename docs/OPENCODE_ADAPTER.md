# OpenCode worker adapter: not implemented yet (cells B and D)

`model.harness: opencode` is reserved. `cg.run_experiment` exits with a clear error
until `cg/opencode_adapter.py` exists. It was not written blind on purpose: the plan
requires pinning the exact `opencode run` syntax, config schema (V1/V2), and effective
tools against **the selected binary**. Doing that needs the binary and a live Air key.
Neither was available when this branch was written.

## Contract the adapter must satisfy
So that cells A–D share one evaluator, the adapter must produce exactly what
`cooperbench run` produces for mini-SWE-agent, in the same log layout:
```
<exp>/cglogs/<run_name>/coop/<repo>/<task>/f<lo>_f<hi>/
    agent<f>.patch        git diff vs base, INCLUDING new files (git add -A; git diff --cached <base>)
    agent<f>_traj.json    the OpenCode JSON event stream for that worker
    result.json           {"agents": {"agent<f>": {"feature_id", "status", "steps",
                            "input_tokens", "output_tokens", "error"}}}  (None if unknown)
    eval.json             from cooperbench.eval.sandbox.test_merged(..., dataset_dir=<view>)
```
`cg.parse_eval` then needs no changes.

## Required behaviour (from the plan)
- Two fresh sessions per pair, one per feature, in **separate Apptainer instances**
  started from the identical base image. Use the per-trial dataset view's
  `feature.md` as the task. No reviewer, no subagents, no messaging, no peer git
  remote, no session continuation.
- Isolation by mounts, not harness permissions. The instance must not contain the
  dataset, hidden tests, gold patches, other trials, or the host session store. Bind
  only a per-worker writable `$HOME`/config dir and the pinned OpenCode runtime.
- Web fetch/search disabled; no MCP; no ambient personal instructions. Pin the
  compaction policy and record any helper-model calls.
- Model via `OPENAI_API_BASE` (the recording proxy) with the explicit Air id. Add
  `x-cg-trial: <run_name>` and the profile's `extra_headers` so `cg.proxy_audit`
  covers OpenCode requests too.
- Noninteractive `opencode run` with JSON events. Enforce the step/token limits and the
  trial wall-time ceiling. Kill the process group and the trial's instances on timeout
  (reuse `cg.run_experiment.run_owned`).
- A process exit of zero or a "done" message is **not** success. Only the external
  evaluator decides.

## First tasks for whoever picks this up
1. Install a pinned OpenCode release into `$WORK/runtime/opencode-<ver>/`, then check
   that it runs **inside** each task-image family:
   `apptainer exec --bind $WORK/runtime:/opt/cg sif/<img>.sif /opt/cg/opencode-<ver>/opencode --version`
2. Record the exact `opencode run` flags for model, JSON output, and noninteractive
   approval from `opencode run --help` of that binary. Commit that help text under
   `docs/opencode_help_<ver>.txt`.
3. Use `cg.preflight` as the model check. Then run one session through the recording
   proxy, and confirm that the reasoning effort and headers appear in the proxy log.
