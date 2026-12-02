# Reproducing CollisionGuard

## Model-free tests

Use Python 3.12 from the repository root.

```bash
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt -r requirements-cpp.txt
python -m pytest -q tests
```

The CPP tests need the additional numerical dependencies in `requirements-cpp.txt`.

## Reproduce the published summaries

The [results index](../results/README.md) lists the result families and the scripts that produced them. Start with these two checks from a clean checkout.

```bash
python -m pip install -r requirements-analysis.txt
python scripts/minimax_flash_tables.py results/minimax_flash
python scripts/harm_analysis.py
```

The MiniMax command reads the checked-in trial and attempt rows. The harm script reads the committed model and selector tables and regenerates `results/harm_analysis.md` and `results/harm_analysis.png`. The final held-out selector results are in `results/cpp_deepseek_loro_policy_results.csv` and `results/cpp_glm_loro_policy_results.csv`.

For a full model cell, retrieve its experiment directory from the run owner. The directory must contain its identity and trial rows. Edit-overlap analysis needs the original patches. Standalone analysis also needs the standalone evaluator outputs. With those inputs in place, substitute the corresponding cell name below.

```bash
CELL=experiments/air-glm-flash__4a2017a44b
python -m cg.aggregate "$CELL"
python scripts/cell_tables.py "$CELL"
python scripts/adherence.py "$CELL"
python scripts/bothalone.py "$CELL"
```

Fresh CPP probes require gateway access. To rerun the replay without model calls, use the frozen trial rows and saved probe outputs with `python -m cg.cpp evaluate`. The [archived CPP run plan](https://github.com/Nishit24113/CollisionGuard/blob/3eeb8da707be249c75b1792c074cbcea3dcd7aa9/docs/CPP_RUN_PLAN.md) records the input preparation and replay commands.

## Run a new experiment

- **On ASU Sol**, use [the Sol setup script](../scripts/sol_setup.sh) from `/scratch/$USER/collisionguard`. Set your local Slurm account and mail options, build the task images with [the image job](../scripts/build_sif_job.sbatch), and run [the evaluator job](../scripts/run_eval_cpu.sbatch) in `MODE=controls`. After the controls pass, use [the API launcher](../scripts/run_sol_api.sbatch) with `CG_CONFIG` set to a tracked experiment configuration.
- **On a Docker workstation**, use [the local setup script](../scripts/setup_local.sh), then run `CG_BACKEND=docker env/bin/python -m cg.controls --dataset dataset --subset flash --out experiments/controls_flash_local`. After the controls pass, use [the local launcher](../scripts/run_local.sh) with `CG_CONFIG` set to the chosen cell.
- The setup scripts apply the repository patch to CooperBench 0.0.29 and verify the file hashes with `python -m cg.provenance --check`. Use the [task manifest](../results/flash50_manifest.json) and [frozen notes](../results/flash50_notes/) to compare runs on the same inputs. The final analysis covers 46 eligible pairs across 10 repositories. Keep infrastructure failures separate from coding outcomes.

### Earlier runs

The [flash v3 pilot](https://github.com/Nishit24113/CollisionGuard/pull/1) used a separate Gaudi configuration. The pilot and excluded-cell results are indexed in [results](../results/README.md). The [archived run log](https://github.com/Nishit24113/CollisionGuard/blob/3eeb8da707be249c75b1792c074cbcea3dcd7aa9/docs/RUN_FLASH50.md) records the original run decisions.

## Build the paper

Install [Tectonic](https://tectonic-typesetting.github.io/) and run these commands from the repository root.

```bash
cd docs/paper
mkdir -p build
tectonic --outdir build collisionguard.tex
```

The source uses the checked-in PDF figures in `docs/paper/figs/` and contains the bibliography. The project’s [final paper PDF](paper/collisionguard.pdf) is the copy served by the [project website](https://kaizen-38.github.io/collisionguard-site/).
