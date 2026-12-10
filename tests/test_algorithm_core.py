"""The copy in algorithm_core/ must keep working on its own and must not drift from the app's kill code."""
import subprocess, sys, pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_selftest_runs_alone(tmp_path):
    r = subprocess.run([sys.executable, "-I", str(ROOT / "algorithm_core" / "selftest.py")], cwd=tmp_path,
                       capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr
    assert "OK" in r.stdout


def test_kill_code_same_as_app():
    """Only the import lines may differ, so the reusable copy is the same algorithm as the app's."""
    def body(p):
        return [l for l in p.read_text().splitlines() if "import" not in l]
    for name in ("killfeed", "namefeed", "picture"):
        assert body(ROOT / "algorithm_core" / (name + ".py")) == body(ROOT / "shortsforge" / (name + ".py")), name
