#!/usr/bin/env bash
# Patch the installed `cooperbench` package for CollisionGuard (patch set V2).
#
#     bash scripts/patch_cooperbench.sh            # patch the cooperbench in the active env
#     bash scripts/patch_cooperbench.sh <pkg_dir>  # patch a specific extracted package dir
#
# Start from a PRISTINE install. The setup script does this for you:
#     pip install --force-reinstall --no-deps cooperbench==0.0.29
# An install already patched with the old V1 set is refused (V1 defaulted union ON
# and dropped the raw-merge result). Afterwards, `python -m cg.provenance --check`
# verifies the file hashes against config/pins.yaml.
#
# Two patches:
#   (1) agents/mini_swe_agent_v2/config/coop.yaml: an anti-narration directive in the
#       agent system prompt. This is part of the WORKER PROMPT and is pinned by hash.
#   (2) eval/sandbox.py: an OPTIONAL union-merge fallback, OFF by default.
#         CG_MERGE_UNION=0 (default) -> raw: naive git merge only (primary experiment)
#         CG_MERGE_UNION=1           -> naive, then union if naive conflicted (variant)
#       Either way, merge.naive_conflict records the RAW merge result, so a union
#       rescue never hides the raw conflict.
set -euo pipefail
PY=$(command -v python || command -v python3)
EXPECTED_VERSION="0.0.29"
if [ $# -ge 1 ]; then
  CB="$1"
else
  CB=$("$PY" -c "import cooperbench,os;print(os.path.dirname(cooperbench.__file__))")
fi
echo "cooperbench at: $CB"
VER=$("$PY" - "$CB" <<'PY'
import re,sys
s=open(sys.argv[1]+"/__about__.py").read()
print(re.search(r'__version__\s*=\s*"([^"]+)"', s).group(1))
PY
)
if [ "$VER" != "$EXPECTED_VERSION" ]; then
  echo "!! cooperbench $VER installed, patch set targets $EXPECTED_VERSION. Refusing." >&2
  echo "   pip install --force-reinstall --no-deps cooperbench==$EXPECTED_VERSION" >&2
  exit 2
fi

# ---- (1) anti-narration prompt -------------------------------------------------
"$PY" - "$CB/agents/mini_swe_agent_v2/config/coop.yaml" <<'PY'
import sys
p=sys.argv[1]; s=open(p).read()
marker="  instance_template: |"
inject=("    CRITICAL - act, do not narrate: implement the feature by READING then EDITING files.\n"
        "    Make a real file edit within your first few commands. NEVER use `echo` to describe your\n"
        "    plans, think out loud, or simulate messaging your colleague - echo changes nothing and\n"
        "    wastes the turn. Every command MUST read a file, edit a file, or run a test. Coordinate\n"
        "    only by committing/pushing to git. When your feature is implemented and its tests pass,\n"
        "    submit immediately. If you cannot fully solve it within the step budget, SUBMIT YOUR BEST\n"
        "    PARTIAL implementation rather than nothing - an empty submission always fails. Do not\n"
        "    stall, loop, or repeat the same action.\n")
if "act, do not narrate" in s: print("  coop.yaml: already patched")
elif marker in s: open(p,"w").write(s.replace(marker,inject+marker,1)); print("  coop.yaml: PATCHED")
else: sys.exit("  coop.yaml: !! marker not found (unexpected upstream file)")
PY

# ---- (2) optional union fallback, raw by default ------------------------------
"$PY" - "$CB/eval/sandbox.py" <<'PY'
import sys
p=sys.argv[1]; s=open(p).read()
if "CG_PATCH_V2" in s:
    print("  sandbox.py: already patched (V2)"); sys.exit(0)
if "CG_MERGE_UNION" in s:
    sys.exit("  sandbox.py: !! has the OLD V1 patch (union ON by default). Reinstall first:\n"
             "      pip install --force-reinstall --no-deps cooperbench==0.0.29")
old='''        # Step 2: Try naive merge.  No union fallback — union resolves
        # conflicts by concatenating both sides, which usually produces
        # syntactically broken code and rewards lucky non-overlap rather
        # than real coordination.  Instead, when naive conflicts the eval
        # falls through to "lead's patch alone" below.
        naive_result = _merge_naive(sb, base_sha)

        if any_apply_failed:
            merge_status = "missing_input"
        elif naive_result["conflict"]:
            merge_status = "conflicts"
        else:
            merge_status = "clean"
        strategy_used = "naive"
        merged_diff = naive_result["diff"]'''
new='''        # Step 2 (CG_PATCH_V2): naive merge; OPTIONAL union fallback, OFF unless
        # CG_MERGE_UNION=1. naive_conflict always records the RAW merge result.
        import os as _os
        naive_result = _merge_naive(sb, base_sha)
        merged_diff_file = "/patches/naive_diff.patch"
        _cg_naive_conflict = bool(naive_result["conflict"])

        if any_apply_failed:
            merge_status = "missing_input"; strategy_used = "naive"; merged_diff = naive_result["diff"]
        elif naive_result["conflict"]:
            union_result = (_merge_union(sb, base_sha)
                            if _os.environ.get("CG_MERGE_UNION", "0") == "1" else {"error": "disabled"})
            if not union_result.get("error"):
                merge_status = "clean"; strategy_used = "union"
                merged_diff = union_result["diff"]; merged_diff_file = "/patches/union_diff.patch"
            else:
                merge_status = "conflicts"; strategy_used = "naive"; merged_diff = naive_result["diff"]
        else:
            merge_status = "clean"; strategy_used = "naive"; merged_diff = naive_result["diff"]'''
cp_old='            sb.exec("cp", "/patches/naive_diff.patch", "/patches/merged.patch")'
cp_new='            sb.exec("cp", merged_diff_file, "/patches/merged.patch")'
pl_old='''            "status": merge_status,
            "strategy": strategy_used if winning_solo is None else f"solo-{winning_solo}",'''
pl_new='''            "status": merge_status,
            "naive_conflict": _cg_naive_conflict,
            "union_enabled": _os.environ.get("CG_MERGE_UNION", "0") == "1",
            "strategy": strategy_used if winning_solo is None else f"solo-{winning_solo}",'''
for blk, name in ((old, "merge block"), (cp_old, "cp line"), (pl_old, "payload")):
    if s.count(blk) != 1:
        sys.exit(f"  sandbox.py: !! {name} not found exactly once (cooperbench version mismatch?)")
open(p,"w").write(s.replace(old,new).replace(cp_old,cp_new).replace(pl_old,pl_new))
print("  sandbox.py: PATCHED V2 (raw default; CG_MERGE_UNION=1 enables union)")
PY
echo "done. verify with: python -m cg.provenance --check"
