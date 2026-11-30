"""Runs inside the task image. For each job: reset /app to base, apply patches, overwrite files,
add hidden tests, run the target tests, record per-test outcomes. Output: /x/out.json."""

import json
import os
import shutil
import subprocess

ENV = {"PATH": "/usr/local/bin:/usr/bin:/bin", "HOME": "/tmp", "LANG": "C.UTF-8", "TERM": "dumb",
       "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1"}
out = {}
for job in json.load(open("/x/jobs.json")):
    subprocess.run("git checkout -q -- . && git clean -qfd src tests", shell=True, cwd="/app")
    applied = all(subprocess.run(["git", "apply", "--whitespace=nowarn", p], cwd="/app",
                                 capture_output=True).returncode == 0 for p in job.get("patches", []))
    for path, src in job.get("files", {}).items():
        with open(os.path.join("/app", path), "w") as f:
            f.write(src)
    for t in job["tests"]:
        shutil.copy(t, "/app/tests/")
    if not applied:
        out[job["name"]] = {"_error": "patch_failed"}
        continue
    if os.path.exists("/x/r.json"):
        os.remove("/x/r.json")
    r = subprocess.run(["timeout", str(job.get("timeout", 120)), "python3", "-I", "-S", "-B",
                        "/tests/run_tests.py", "/app", "/x/r.json", *job["targets"]],
                       cwd="/app", env=ENV, capture_output=True, text=True)
    out[job["name"]] = json.load(open("/x/r.json")) if os.path.exists("/x/r.json") else {
        "_error": f"no_results rc={r.returncode}", "_tail": (r.stdout + r.stderr)[-1500:]}
json.dump(out, open("/x/out.json", "w"))
