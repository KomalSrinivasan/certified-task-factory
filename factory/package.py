"""Write a Harbor 0.25 task package from a generated draft (work/gen/<slug>/)."""

import json
import shutil
from pathlib import Path

from . import core

TOML = """schema_version = "1.4"

# Only the agent's source tree crosses into the fresh verifier container.
artifacts = ["/app/src"]

[task]
name = "certfactory/click-{slug}"
description = "{title} (feature task on pallets/click {tag}, base commit {base})"
authors = [{{ name = "Controlled Freaks" }}]
keywords = ["click", "python", "feature", "{behaviour}"]

[metadata]
repo = "{repo}"
repo_url = "{repo_url}"
base_tag = "{tag}"
base_commit = "{base}"
repo_license = "BSD-3-Clause"
task_license = "BSD-3-Clause"
category = "feature"
behaviour_class = "{behaviour}"
demand_signal = {demand}
f2p_count = {f2p}
p2p_count = {p2p}
canary = "{canary}"

[verifier]
timeout_sec = 1200.0
environment_mode = "separate"

[agent]
timeout_sec = 3600.0

[environment]
build_timeout_sec = 900.0
cpus = 2
memory_mb = 4096
"""


def draft_dir(slug):
    return core.WORK / "gen" / slug


def load_draft(slug):
    d = draft_dir(slug)
    meta = json.loads((d / "meta.json").read_text())
    return {
        "meta": meta,
        "instruction": (d / "instruction.md").read_text(),
        "patch": (d / "solution.patch").read_text(),
        "test_name": f"test_feature_{slug.replace('-', '_')}.py",
        "test": (d / f"test_feature_{slug.replace('-', '_')}.py").read_text(),
    }


def write(slug, f2p, p2p, out_root: Path = None):
    dr = load_draft(slug)
    m = dr["meta"]
    out = (out_root or core.TASKS) / slug
    if out.exists():
        shutil.rmtree(out)
    (out / "environment").mkdir(parents=True)
    (out / "environment" / "Dockerfile").write_text(core.dockerfile())
    (out / "solution").mkdir()
    shutil.copy(core.TEMPLATE / "solve.sh", out / "solution" / "solve.sh")
    (out / "solution" / "solution.patch").write_text(dr["patch"])
    (out / "instruction.md").write_text(dr["instruction"])
    core.stage_tests(out / "tests", {dr["test_name"]: dr["test"]}, f2p, p2p)
    (out / "task.toml").write_text(TOML.format(
        slug=slug, title=m["title"], tag=core.BASE_TAG, base=core.BASE, repo=core.REPO,
        repo_url=core.REPO_URL, behaviour=m["behaviour"], demand=json.dumps(m.get("demand", [])),
        f2p=len(f2p), p2p=len(p2p), canary=m["canary"]))
    for f in (out / "solution" / "solve.sh", out / "tests" / "test.sh"):
        f.chmod(0o755)
    return out
