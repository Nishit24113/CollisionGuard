#!/usr/bin/env bash
# Patch the installed `cooperbench` package for CollisionGuard. Idempotent — safe
# to re-run. Run inside the env that has cooperbench installed:
#     bash scripts/patch_cooperbench.sh
#
# Two patches:
#   (1) agents/mini_swe_agent_v2/config/coop.yaml  — adds an anti-narration directive
#       to the agent system prompt. Weak models otherwise `echo` status messages and
#       simulate "messaging the colleague" (no messaging tool exists in --no-messaging)
#       instead of editing files, burning their whole step budget.
#   (2) eval/sandbox.py  — enables the UNION merge fallback. CooperBench's shipped
#       Docker path does naive-merge-only; the paper's pipeline is naive -> union ->
#       LLM-resolver. _merge_union() already exists but is never called. This wires it
#       in (naive conflict -> try union). Set CG_MERGE_UNION=0 to reproduce naive-only.
set -euo pipefail
CB=$(python -c "import cooperbench,os;print(os.path.dirname(cooperbench.__file__))")
echo "cooperbench at: $CB"

# ---- (1) anti-narration prompt -------------------------------------------------
python - "$CB/agents/mini_swe_agent_v2/config/coop.yaml" <<'PY'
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
else: print("  coop.yaml: !! marker not found")
PY

# ---- (2) union merge fallback --------------------------------------------------
python - "$CB/eval/sandbox.py" <<'PY'
import sys
p=sys.argv[1]; s=open(p).read()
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
new='''        # Step 2: naive merge, then a UNION fallback (CollisionGuard) matching
        # the CooperBench paper's naive->union pipeline (Table 6). CG_MERGE_UNION=0
        # reproduces the naive-only column.
        import os as _os
        naive_result = _merge_naive(sb, base_sha)
        merged_diff_file = "/patches/naive_diff.patch"

        if any_apply_failed:
            merge_status = "missing_input"; strategy_used = "naive"; merged_diff = naive_result["diff"]
        elif naive_result["conflict"]:
            union_result = (_merge_union(sb, base_sha)
                            if _os.environ.get("CG_MERGE_UNION", "1") == "1" else {"error": "disabled"})
            if not union_result.get("error"):
                merge_status = "clean"; strategy_used = "union"
                merged_diff = union_result["diff"]; merged_diff_file = "/patches/union_diff.patch"
            else:
                merge_status = "conflicts"; strategy_used = "naive"; merged_diff = naive_result["diff"]
        else:
            merge_status = "clean"; strategy_used = "naive"; merged_diff = naive_result["diff"]'''
cp_old='            sb.exec("cp", "/patches/naive_diff.patch", "/patches/merged.patch")'
cp_new='            sb.exec("cp", merged_diff_file, "/patches/merged.patch")'
if "CG_MERGE_UNION" in s:
    print("  sandbox.py: already patched")
elif old in s and cp_old in s:
    open(p,"w").write(s.replace(old,new).replace(cp_old,cp_new))
    print("  sandbox.py: PATCHED (union fallback ON; CG_MERGE_UNION=0 to disable)")
else:
    print("  sandbox.py: !! expected blocks not found (cooperbench version mismatch?)")
PY
echo "done."
