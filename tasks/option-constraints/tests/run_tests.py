"""Run the repo's pytest under `python -I -S` and record one outcome per test node id.
Usage: run_tests.py <root> <out.json> [pytest targets...]"""

import json
import sys

root, out = sys.argv[1], sys.argv[2]
sys.path += ["/usr/local/lib/python3.12/site-packages", f"{root}/src"]

import pytest  # noqa: E402

results = {}


class Recorder:
    def pytest_runtest_logreport(self, report):
        prev = results.get(report.nodeid)
        if report.failed:
            results[report.nodeid] = "failed"
        elif report.skipped and prev != "failed":
            results[report.nodeid] = "skipped"
        elif report.when == "call" and prev is None:
            results[report.nodeid] = "passed"


targets = sys.argv[3:] or ["tests"]
code = 3
try:
    code = pytest.main(["-p", "no:cacheprovider", "-q", "-rfE", *targets], plugins=[Recorder()])
except BaseException as e:  # session-level crash (e.g. a warning raised at teardown): grader scores 0
    results["_session_error"] = f"{type(e).__name__}: {e}"[:500]
finally:
    with open(out, "w") as f:
        json.dump(results, f)
sys.exit(code)
