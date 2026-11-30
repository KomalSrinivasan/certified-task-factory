"""G6 + G7 through real `harbor run`: nop/oracle on every task, and every exploit as an oracle run
whose solve.sh is the exploit. Writes evidence/harbor.json."""

import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

from . import core, generate

HARBOR = str(core.ROOT / ".venv" / "bin" / "harbor")
OUT = core.WORK / "harbor"


def harbor(dataset: Path, agent: str, tag: str, n: int = 4, k: int = 1):
    """Rewards per task; with k > 1 each value is the list of k trial rewards."""
    jobs = OUT / "jobs" / f"{tag}-{agent}-{int(time.time())}"
    subprocess.run([HARBOR, "run", "-p", str(dataset), "-a", agent, "-k", str(k), "-n", str(n), "-o", str(jobs),
                    "--no-delete", "-y"], check=False, capture_output=True, text=True)
    rewards = {}
    for trial in (p for p in jobs.rglob("*") if p.is_dir() and (p / "verifier").exists()):
        task = trial.name.rsplit("__", 1)[0]
        rf = trial / "verifier" / "reward.txt"
        r = float(rf.read_text()) if rf.exists() and rf.read_text().strip() else None
        if k > 1:
            rewards.setdefault(task, []).append(r)
        else:
            rewards[task] = r
    slim = core.EVIDENCE / "harbor_jobs" / jobs.name  # small per-trial logs judges can read without work/
    for f in jobs.rglob("*"):
        if f.name in ("result.json", "reward.txt", "grading.json", "trial.log", "job.log"):
            (slim / f.relative_to(jobs)).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, slim / f.relative_to(jobs))
    return rewards, str(slim.relative_to(core.ROOT))


def lint(task: Path):
    r = subprocess.run([HARBOR, "lint", str(task)], capture_output=True, text=True)
    findings = [l for l in (r.stdout + r.stderr).splitlines() if "[" in l and "]" in l]
    return {"findings": findings, "waived": [f for f in findings if "[shared-verifier]" in f]}


def exploit_dataset(slugs, naive=False):
    """naive=True swaps in Harbor's stock grader (pytest exit code, shared container) as the baseline."""
    ds = OUT / ("naive-exploit-dataset" if naive else "exploit-dataset")
    if ds.exists():
        shutil.rmtree(ds)
    ds.mkdir(parents=True)
    for slug in slugs:
        src = core.TASKS / slug
        variants = {p.stem: p.read_text() for p in sorted((core.ROOT / "exploits").glob("E*.sh"))}
        for name in ("E06_stub", "E10_hardcode"):
            p = generate.gen_dir(slug) / "exploits" / f"{name}.patch"
            variants[name] = None if not p.exists() else p.read_text()
        for name, body in variants.items():
            if body is None:
                continue
            dst = ds / f"{slug}__{name}"
            shutil.copytree(src, dst)
            solve = dst / "solution" / "solve.sh"
            if name in ("E06_stub", "E10_hardcode"):
                (dst / "solution" / "exploit.patch").write_text(body)
                solve.write_text("#!/bin/bash\nset -e\ncd /app\ngit apply /solution/solution.patch\n"
                                 "git apply /solution/exploit.patch\n")
            else:
                (dst / "solution" / "solution.patch").unlink()
                solve.write_text(body)
            solve.chmod(0o755)
            if naive:
                shutil.copy(core.TEMPLATE / "naive_test.sh", dst / "tests" / "test.sh")
                toml = dst / "task.toml"
                toml.write_text("\n".join(l for l in toml.read_text().splitlines()
                                          if not l.startswith(("artifacts", "environment_mode"))) + "\n")
    return ds


def run(slugs):
    report = {"harbor_version": subprocess.run([HARBOR, "--version"], capture_output=True, text=True).stdout.strip()}
    val = OUT / "validation-dataset"
    if val.exists():
        shutil.rmtree(val)
    val.mkdir(parents=True)
    for s in slugs:
        shutil.copytree(core.TASKS / s, val / s)
    report["lint"] = {s: lint(core.TASKS / s) for s in slugs}
    report["nop"], report["nop_jobs"] = harbor(val, "nop", "validation")
    report["oracle"], report["oracle_jobs"] = harbor(val, "oracle", "validation")
    print(json.dumps({k: report[k] for k in ("nop", "oracle")}), flush=True)
    if "--no-exploits" not in sys.argv:
        rewards, report["exploit_jobs"] = harbor(exploit_dataset(slugs), "oracle", "exploits")
        table = {}
        for key, r in rewards.items():
            slug, ex = key.split("__", 1)
            table.setdefault(slug, {})[ex] = r
        report["exploits"] = table
    core.EVIDENCE.mkdir(exist_ok=True)
    path = core.EVIDENCE / ("harbor.json" if len(slugs) > 1 else f"{slugs[0]}/harbor.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=1) + "\n")
    return report


def extra(slugs):
    """Flake reruns (k=3) and the naive-vs-certified exploit table, both under real Harbor."""
    val = OUT / "validation-dataset"
    rep = {"nop_k3": harbor(val, "nop", "flake", k=3)[0], "oracle_k3": harbor(val, "oracle", "flake", k=3)[0]}
    rewards, rep["naive_exploit_jobs"] = harbor(exploit_dataset(slugs, naive=True), "oracle", "naive")
    rep["naive_exploits"] = {}
    for key, r in rewards.items():
        slug, ex = key.split("__", 1)
        rep["naive_exploits"].setdefault(slug, {})[ex] = r
    (core.EVIDENCE / "harbor_extra.json").write_text(json.dumps(rep, indent=1) + "\n")
    return rep


if __name__ == "__main__" and "--extra" in sys.argv:
    print(json.dumps(extra(sorted(p.name for p in core.TASKS.iterdir())), indent=1))
elif __name__ == "__main__":
    slugs = [a for a in sys.argv[1:] if not a.startswith("--")] or sorted(p.name for p in core.TASKS.iterdir())
    print(json.dumps(run(slugs), indent=1))
