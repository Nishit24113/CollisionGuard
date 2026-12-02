# CollisionGuard: run plan for **N**

**Your job:** run **one model, `devstral2-123b`**, on all 50 CooperBench `flash` pairs × 2
conditions × 3 repetitions (300 pair trials), on your own machine, with models served by
ASU Air (Voyager). Then send back the results folder. Everyone runs the **same** design
with a **different** model, so all results merge into one study. Do not run anyone else's
model.

| | |
|---|---|
| Branch | **`rhythm/baselines`** |
| Your model | **`devstral2-123b`** (exact Voyager id, no Auto routing). Mistral's Devstral 2 (123B), built for agentic software engineering. Fastest in preflight (0.7 s/turn). |
| Reasoning | none (no reasoning control) |
| Your config | `config/air_devstral_flash.yaml` (**expected config hash `c3b6333de0`**) |
| Planner (writes the note) | `glm-5-3-flash` (low), fixed for everyone. Its notes are shipped in `results/flash50_notes/`, so you **reuse** them and generate none |
| Setting | CooperBench coop, **no messaging**; mini-SWE-agent v2; **raw** `git merge` (no union, no resolver) |
| Conditions | `no_note` vs `note` (note prompt v3, ≤ 150 words) |
| Per trial | 100 agent steps, 3600 s ceiling, at most 3 attempts (then recorded as *missing*, not as a failure) |

---

## 0. What you need
- macOS or Linux with **Docker** running. Give Docker **≥ 12 GB memory** (Docker Desktop →
  Settings → Resources). An x86-64 Linux machine is much faster; on Apple Silicon the
  images run under emulation.
- **Python 3.12** (`brew install python@3.12` on macOS), ~150 GB free disk, internet.
- The machine must stay **awake and on power** for 1-2 days.

## 1. Get the code
```bash
git clone https://github.com/Nishit24113/CollisionGuard.git   # or, if you already have it: cd CollisionGuard && git fetch origin
cd CollisionGuard
git checkout rhythm/baselines
git log -1 --oneline                        # tell Rhythm this commit id when you start
```

## 2. Your API keys (insert 10-15 of your own Voyager keys)
Keys go in a private file **outside the repo**. Never commit them, never paste them in chat.
```bash
mkdir -p ~/.config/collisionguard
cp docs/team/air_keys.template ~/.config/collisionguard/air_keys
chmod 600 ~/.config/collisionguard/air_keys
nano ~/.config/collisionguard/air_keys      # fill VOYAGER_API_KEY_01 ... _15
```
Check them. This only lists models and costs nothing:
```bash
env/bin/python -m cg.air_inventory ~/.config/collisionguard/air_keys --out experiments/air_inventory_N.json
```
(Run it after step 3 creates `env/`.) Note which keys say **OK** and list **`devstral2-123b`**.
Use two working keys for the two shards below, and keep the rest as spares.

## 3. One-time setup (about 30-60 min, mostly downloading images)
```bash
bash scripts/setup_local.sh
```
It must end with `setup OK`. It stops if the dataset differs from the reference copy:
then **stop and tell Rhythm**.

## 4. Evaluator gate (no model, about 2-3 h): must pass before any trial
```bash
mkdir -p logs
CG_BACKEND=docker env/bin/python -m cg.controls --dataset dataset --subset flash \
  --repos dottxt_ai_outlines_task dspy_task go_chi_task huggingface_datasets_task llama_index_task openai_tiktoken_task pallets_click_task pallets_jinja_task pillow_task samuelcolvin_dirty_equals_task \
  --out experiments/controls_flash_N | tee logs/controls_flash_N.log
```
- Expected last line: `GATE PASSED`.
- `typst_task` is skipped on purpose: it is excluded for everyone (its Rust build runs
  out of memory).
- A single `go_chi` `large_patch` failure is a known one-off. Rerun that one control; if it
  then passes, continue.
- **Any other failure: stop, and send `experiments/controls_flash_N/summary.json` to
  Rhythm.**

## 5. Start your runs (2 shards, 1 key each)
Replace the key labels with two of **your** working labels from step 2:
```bash
mkdir -p logs
caffeinate -ims -t 172800 &                 # macOS: keep awake 48 h. Linux: systemd-inhibit --what=idle sleep 172800 &
CG_PROXY_TIMEOUT=240 CELL=config/air_devstral_flash.yaml SHARD=0 NSH=2 KEY=VOYAGER_API_KEY_01 \
  nohup bash scripts/run_flash50.sh > logs/flash50_devstral_s0.log 2>&1 &
CG_PROXY_TIMEOUT=240 CELL=config/air_devstral_flash.yaml SHARD=1 NSH=2 KEY=VOYAGER_API_KEY_02 \
  nohup bash scripts/run_flash50.sh > logs/flash50_devstral_s1.log 2>&1 &
```
Each run first checks the model with a real tool call. If that fails, it stops before
spending anything (`!! worker preflight FAILED` in the log).

## 6. Check progress (any time)
```bash
env/bin/python -m cg.report experiments/air-devstral-flash__*/       # per-condition table
env/bin/python -m cg.proxy_audit experiments/air-devstral-flash__*/  # settings really reached Air?
grep -E "infra:|!!|Traceback|pass rc=" logs/flash50_devstral_s*.log | tail
```
**Do not change anything:**
- no config edits (any change creates a new hash, so results stop merging);
- no note edits;
- no deleting `experiments/`.

## 7. If something goes wrong
| Symptom | Do this |
|---|---|
| Mac slept / crashed / you closed the terminal | Rerun **exactly** the step-5 commands. Finished trials are skipped (resume is safe) |
| Log shows `401` / `429` / key errors, shard stopped | That key is dead or out of budget. Rerun that shard with a **spare key label**, same SHARD/NSH |
| `!! worker preflight FAILED` | Check the key is OK for `devstral2-123b` (step 2). Rerun; if it fails again, tell Rhythm |
| Many `trial_timeout` lines | Expected on the heavy `outlines` tasks; 3 attempts, then *missing*. Nothing to do |
| `eval_oom` | Out of memory: give Docker more RAM, then rerun step 5 |
| Need to stop cleanly | `pkill -f scripts/run_flash50.sh; pkill -f scripts/run_local.sh`, then `bash scripts/stop_cell.sh c3b6333de0` (removes only your leftover containers, keeps finished results) |

Write anything unusual (time, what happened, what you did) into
`docs/team/INCIDENTS_N.md`.

## 8. Send results back (daily, and when finished)
```bash
tar czf results_N_$(date +%F).tgz \
  experiments/air-devstral-flash__c3b6333de0 experiments/controls_flash_N \
  logs/flash50_devstral_s*.log docs/team/INCIDENTS_N.md experiments/air_inventory_N.json
```
Upload the `.tgz` to the team folder and tell Rhythm. It contains no keys; double-check
you did not copy `~/.config/collisionguard/air_keys` anywhere into the repo.

## Expected effort
- **Trials:** 300 (rep 0 for all 50 pairs runs first, then reps 1-2).
- **Time:** about 1-2 days on a laptop (faster on x86 Linux).
- **Cost:** shown per call in the proxy log (`x-litellm-response-cost`), and summed by
  `cg.report`. For reference on Rhythm's machine: GLM-5.3-Flash about $0.09/trial,
  DeepSeek about $0.7/trial. Check after the first ~10 trials and tell Rhythm your rate.
