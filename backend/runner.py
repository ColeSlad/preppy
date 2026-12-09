"""Run candidate Python code in a subprocess with a timeout and memory limit.

This is NOT a security sandbox. It is meant for a single local user running
their own code.
"""

import json
import resource
import subprocess
import sys
import tempfile
from pathlib import Path

TIMEOUT_S = 10
MEMORY_BYTES = 512 * 1024 * 1024
OUTPUT_CAP = 64 * 1024
RESULTS_MARKER = "__PREPPY_RESULTS__"

# Runs the candidate's code, then each test in the same namespace, and prints
# a JSON line of per-test results after the marker.
TEST_HARNESS = """
import json, sys, traceback
_code = open("solution.py").read()
_tests = json.load(open("tests.json"))
_ns = {"__name__": "__main__"}
_results = []
try:
    exec(compile(_code, "solution.py", "exec"), _ns)
except BaseException:
    traceback.print_exc()
    _results = [{"test": t, "passed": False, "error": "solution failed to load"} for t in _tests]
else:
    for _t in _tests:
        try:
            exec(compile(_t, "test", "exec"), dict(_ns))
            _results.append({"test": _t, "passed": True, "error": None})
        except AssertionError as e:
            _results.append({"test": _t, "passed": False, "error": "AssertionError: " + str(e)})
        except BaseException as e:
            _results.append({"test": _t, "passed": False, "error": type(e).__name__ + ": " + str(e)})
sys.stdout.flush()
print("\\n%s" + json.dumps(_results))
""" % RESULTS_MARKER


def _limit_memory():
    try:
        resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, MEMORY_BYTES))
    except (ValueError, OSError):
        pass  # macOS may refuse RLIMIT_AS; the timeout still applies


def _cap(s: str) -> str:
    return s if len(s) <= OUTPUT_CAP else s[:OUTPUT_CAP] + "\n... [output truncated]"


def run_code(code: str, tests: list[str] | None = None) -> dict:
    """Run code. With tests, also run each test snippet and report pass/fail."""
    with tempfile.TemporaryDirectory(prefix="preppy-") as tmp:
        Path(tmp, "solution.py").write_text(code)
        if tests is None:
            entry = "solution.py"
        else:
            Path(tmp, "tests.json").write_text(json.dumps(tests))
            Path(tmp, "harness.py").write_text(TEST_HARNESS)
            entry = "harness.py"
        try:
            proc = subprocess.run(
                [sys.executable, "-I", entry],
                cwd=tmp,
                capture_output=True,
                text=True,
                timeout=TIMEOUT_S,
                preexec_fn=_limit_memory,
            )
        except subprocess.TimeoutExpired as e:
            out = e.stdout.decode() if isinstance(e.stdout, bytes) else (e.stdout or "")
            return {
                "stdout": _cap(out),
                "stderr": f"Timed out after {TIMEOUT_S}s",
                "exit_code": None,
                "timed_out": True,
                "tests": None,
            }

    stdout, results = proc.stdout, None
    if tests is not None and RESULTS_MARKER in stdout:
        stdout, _, raw = stdout.rpartition(RESULTS_MARKER)
        results = json.loads(raw)
        stdout = stdout.rstrip("\n")
    return {
        "stdout": _cap(stdout),
        "stderr": _cap(proc.stderr),
        "exit_code": proc.returncode,
        "timed_out": False,
        "tests": results,
    }
