"""cg.apply_patch against a real shell in a temp dir (stands in for the container exec)."""
import subprocess

from cg import apply_patch as ap


def shell(tmp_path):
    def sh(c):
        r = subprocess.run(["bash", "-c", c], cwd=tmp_path, capture_output=True, text=True)
        return {"output": r.stdout + r.stderr, "returncode": r.returncode, "exception_info": ""}
    return sh


def test_update_add_delete_move_and_rest(tmp_path):
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "a.py").write_text("import os\n\ndef f():\n    return 1\n\ndef g():\n    return 2\n")
    (tmp_path / "old.txt").write_text("x\n")
    (tmp_path / "gone.txt").write_text("y\n")
    cmd = """apply_patch <<'PATCH'
*** Begin Patch
*** Update File: pkg/a.py
@@ def g():
-    return 2
+    return 3
@@ -1,1 +1,2 @@
 import os
+import sys
*** Add File: pkg/new dir/b.py
+print('hi')
*** Delete File: gone.txt
*** Update File: old.txt
*** Move to: moved.txt
-x
+z
*** End Patch
PATCH
cat pkg/a.py | head -2"""
    assert ap.is_apply_patch(cmd)
    r = ap.run(cmd, shell(tmp_path))
    assert r["returncode"] == 0, r
    assert (tmp_path / "pkg" / "a.py").read_text() == \
        "import os\nimport sys\n\ndef f():\n    return 1\n\ndef g():\n    return 3\n"
    assert (tmp_path / "pkg" / "new dir" / "b.py").read_text() == "print('hi')\n"
    assert not (tmp_path / "gone.txt").exists() and not (tmp_path / "old.txt").exists()
    assert (tmp_path / "moved.txt").read_text() == "z\n"
    assert r["output"].endswith("import os\nimport sys\n")       # the `cat` after the heredoc ran


def test_git_apply_form_and_failure_leaves_files_alone(tmp_path):
    (tmp_path / "a.py").write_text("a = 1\n")
    (tmp_path / "b.py").write_text("b = 1\n")
    ok = "git apply - <<'EOF'\n*** Begin Patch\n*** Update File: a.py\n-a = 1\n+a = 2\n*** End Patch\nEOF"
    assert ap.is_apply_patch(ok) and not ap.is_apply_patch("git apply fix.diff")
    assert ap.run(ok, shell(tmp_path))["returncode"] == 0
    assert (tmp_path / "a.py").read_text() == "a = 2\n"
    # second hunk does not match -> nothing is written, not even the first file
    bad = ("apply_patch <<'P'\n*** Begin Patch\n*** Update File: b.py\n-b = 1\n+b = 2\n"
           "*** Update File: a.py\n-nope\n+x\n*** End Patch\nP")
    r = ap.run(bad, shell(tmp_path))
    assert r["returncode"] == 1 and "could not find" in r["output"]
    assert (tmp_path / "b.py").read_text() == "b = 1\n"


def test_context_line_missing_its_space(tmp_path):
    (tmp_path / "m.go").write_text("func a() {\n\t// keep\n\treturn\n}\n")
    cmd = "apply_patch <<'P'\n*** Begin Patch\n*** Update File: m.go\n\t// keep\n-\treturn\n+\treturn nil\n*** End Patch\nP"
    assert ap.run(cmd, shell(tmp_path))["returncode"] == 0
    assert (tmp_path / "m.go").read_text() == "func a() {\n\t// keep\n\treturn nil\n}\n"


def test_large_file_crosses_chunks(tmp_path):
    big = "".join(f"line {i}\n" for i in range(20000))          # ~200 KB -> several exec chunks
    (tmp_path / "big.txt").write_text(big)
    cmd = "apply_patch <<'P'\n*** Begin Patch\n*** Update File: big.txt\n-line 19999\n+last\n*** End Patch\nP"
    assert ap.run(cmd, shell(tmp_path))["returncode"] == 0
    assert (tmp_path / "big.txt").read_text() == big.replace("line 19999\n", "last\n")
