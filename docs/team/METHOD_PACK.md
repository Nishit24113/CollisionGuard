# The method pack — the same 4 steps for every worker model

Every model in the paper goes through exactly this pipeline, so the tables line up. One
person owns each model end to end. Replace the three variables and run top to bottom.

```bash
MODEL=kimi-k2-7-code                      # exact Air model id
CELL=air-kimi-flash__b7a3ac7aec           # experiment folder name (id__hash)
SLUG=kimi                                 # short name for result files
```
Layout assumed: main repo at `~/CollisionGuard` (branch `rhythm/baselines`) and the selector
worktree next to it: `git worktree add ../CollisionGuard-cpp research/cpp-v1`
(then `cd ../CollisionGuard-cpp && python3 -m venv .venv-cpp && . .venv-cpp/bin/activate &&
pip install -r requirements-cpp.txt && python -m unittest discover -s tests -p "test_cpp.py"`).
Your Air key goes in the shell as `CG_API_KEY` for steps 3–4 only; never in files or chat.

## Step 1 — finish the panel and tabulate (no key)
Run your cell to 276 attempted trials (3 attempts per trial; time-outs stay *missing*).
```bash
cd ~/CollisionGuard
python -m cg.aggregate experiments/$CELL
python scripts/cell_tables.py experiments/$CELL > results/${SLUG}_flash_final_tables.md
```

## Step 2 — mechanism analyses (no key, CPU only)
```bash
python scripts/adherence.py experiments/$CELL            # edit-overlap -> conflict; note adherence
python -m cg.standalone experiments/$CELL --dataset dataset   # each patch alone on base (Docker: CG_BACKEND=docker; Sol: default Apptainer)
python scripts/bothalone.py experiments/$CELL            # capability vs integration loss; coordination tax
```
Outputs: `results/adherence_$CELL.md`, `results/bothalone_$CELL.md`.

## Step 3 — probes (needs CG_API_KEY; ~900 calls for CPP, ~370 for STRUCT)
```bash
cd ../CollisionGuard-cpp && . .venv-cpp/bin/activate
python scripts/export_cpp_inputs.py ../CollisionGuard/experiments/$CELL $MODEL data/cpp/${SLUG}_export
python -m cg.cpp audit   --trials data/cpp/${SLUG}_export/trials.jsonl --worker-model $MODEL --baseline-protocol $CELL --out artifacts/cpp_${SLUG}_audit.json
#   -> check the audit reproduces your Step-1 counts before continuing
python -m cg.cpp prepare --dataset-root ../CollisionGuard/dataset --subset-file ../CollisionGuard/dataset/subsets/flash.json \
   --trials data/cpp/${SLUG}_export/trials.jsonl --notes-dir data/cpp/${SLUG}_export/notes \
   --worker-model $MODEL --baseline-protocol $CELL --source-revision flash50 --out data/cpp/$SLUG
# CPP + the two forecast baselines (frozen config, do not edit). 4 shards share one key fine.
for i in 0 1 2 3; do python -m cg.cpp run --config config/cpp_v1_1.yaml --manifest data/cpp/$SLUG/pairs.jsonl \
   --methods cpp direct matched --max-api-attempts 1100 --shard-index $i --shard-count 4 --out artifacts/cpp_${SLUG}_v1_1 & done; wait
python -m cg.cpp run --config config/cpp_v1_1.yaml --manifest data/cpp/$SLUG/pairs.jsonl --methods cpp direct matched --max-api-attempts 1100 --out artifacts/cpp_${SLUG}_v1_1   # resubmit pass for failed pairs
# STRUCT (intended-edit probe). 8192 tokens: reasoning models empty out at 4096.
cd ../CollisionGuard && python -m cg.probe_struct --pairs ../CollisionGuard-cpp/data/cpp/$SLUG/pairs.jsonl --model $MODEL --max-tokens 8192 --out artifacts/struct_${SLUG}_v1
python -m cg.probe_struct --pairs ../CollisionGuard-cpp/data/cpp/$SLUG/pairs.jsonl --model $MODEL --max-tokens 8192 --out artifacts/struct_${SLUG}_v1   # retry pass
```
If a pair is still unscored after one retry: leave it, and say so in the write-up.

## Step 4 — replay evaluation (no key)
```bash
cd ../CollisionGuard-cpp && . .venv-cpp/bin/activate
for scope in global loro; do python -m cg.cpp evaluate --manifest data/cpp/$SLUG/pairs.jsonl --trials data/cpp/$SLUG/trials.jsonl \
   --scores artifacts/cpp_${SLUG}_v1_1 --methods cpp direct matched --budgets 0.10 0.25 0.50 --cohort available --scope $scope \
   --bootstrap 10000 --seed 0 --out artifacts/cpp_${SLUG}_$scope; done
cd ../CollisionGuard && python scripts/selector_eval.py --trials ../CollisionGuard-cpp/data/cpp/$SLUG/trials.jsonl \
   --pairs ../CollisionGuard-cpp/data/cpp/$SLUG/pairs.jsonl --cpp-scores ../CollisionGuard-cpp/artifacts/cpp_${SLUG}_v1_1 \
   --struct-scores artifacts/struct_${SLUG}_v1/scores.jsonl --out results/selector_${SLUG}.md
#   (if STRUCT has unscored pairs, add: --fill-missing struct struct_symbol struct_risk  -> results/selector_${SLUG}_structfilled.md)
cp ../CollisionGuard-cpp/artifacts/cpp_${SLUG}_global/policy_results.csv results/cpp_${SLUG}_global_policy_results.csv
cp ../CollisionGuard-cpp/artifacts/cpp_${SLUG}_loro/policy_results.csv   results/cpp_${SLUG}_loro_policy_results.csv
```

## What to commit (plain commit messages, branch `rhythm/baselines`)
`results/${SLUG}_flash_final_tables.md`, `results/adherence_*.md`, `results/bothalone_*.md`,
`results/selector_${SLUG}*.md`, both `policy_results.csv`, `artifacts/struct_${SLUG}_v1/scores.jsonl`
+ `protocol.json`, and a dated entry in `docs/RUN_FLASH50.md` for every decision or incident.
Send the experiment folder as a tarball (without `cglogs/` if huge) with keys redacted —
check first: `grep -rlF "$CG_API_KEY" experiments/$CELL | wc -l` must print 0.

## What your write-up must answer (half a page, `results/${SLUG}_summary.md`)
1. Note effect: Δ, CI, improved/worse pairs, missing rate and time limit.
2. Mechanism: overlapping-hunk rate no note → note; both-alone rate; coordination tax
   ("neither correct" and empty patches); integration losses (expect 0).
3. Selector: at 25% budget, uplift vs random for CPP, STRUCT, risk, direct, matched; harmed
   pairs selected by each; CPP>0 set size and its mean observed effect.
4. One or two concrete trajectory examples that show *why* the note helped or hurt.
