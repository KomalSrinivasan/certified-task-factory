"""Docker + grader plumbing shared by every stage."""

import json
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPO = "pallets/click"
REPO_URL = "https://github.com/pallets/click"
BASE = "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"
BASE_TAG = "8.5.1"
IMAGE = "certfactory/click:8.5.1"
TEMPLATE = ROOT / "template"
WORK = ROOT / "work"
CLONE = WORK / "click"
TASKS = ROOT / "tasks"
EVIDENCE = ROOT / "evidence"


def sh(cmd, **kw):
    kw.setdefault("check", True)
    return subprocess.run(cmd, shell=isinstance(cmd, str), text=True, **kw)


def dockerfile():
    return (TEMPLATE / "Dockerfile").read_text().replace("{{BASE_COMMIT}}", BASE)


def ensure_clone():
    if not CLONE.exists():
        sh(["git", "clone", "-q", REPO_URL, str(CLONE)])
    sh(["git", "-C", str(CLONE), "checkout", "-q", BASE])


def build_image():
    ctx = WORK / "env"
    ctx.mkdir(parents=True, exist_ok=True)
    (ctx / "Dockerfile").write_text(dockerfile())
    sh(["docker", "build", "-q", "-t", IMAGE, str(ctx)], stdout=subprocess.DEVNULL)


def base_tarball(dest: Path):
    with open(dest, "wb") as f:
        subprocess.run(["git", "-C", str(CLONE), "archive", "--format=tar.gz", BASE], stdout=f, check=True)


def env_manifest():
    """Toolchain hash, computed with the exact function test.sh uses at verify time."""
    cmd = 'source <(sed -n "/^manifest()/,/^}/p" /t/test.sh); manifest'
    out = sh(["docker", "run", "--rm", "--init", "-v", f"{TEMPLATE}:/t:ro", IMAGE, "bash", "-c", cmd], capture_output=True)
    return out.stdout.strip()


def stage_tests(dest: Path, feature_files: dict, f2p: list, p2p: list):
    """Lay out a Harbor tests/ dir: grader, base snapshot, manifest, F2P/P2P lists, hidden tests."""
    dest.mkdir(parents=True, exist_ok=True)
    for name in ("test.sh", "run_tests.py", "grade.py"):
        shutil.copy(TEMPLATE / name, dest / name)
    base_tarball(dest / "base.tar.gz")
    manifest_file = WORK / "env_manifest.sha256"
    if not manifest_file.exists():
        manifest_file.write_text(env_manifest() + "\n")
    shutil.copy(manifest_file, dest / "env_manifest.sha256")
    (dest / "fail_to_pass.json").write_text(json.dumps(f2p, indent=1) + "\n")
    (dest / "pass_to_pass.json").write_text(json.dumps(p2p, indent=1) + "\n")
    feat = dest / "feature"
    feat.mkdir(exist_ok=True)
    for name, body in feature_files.items():
        (feat / name).write_text(body)


def grade(tests_dir: Path, setup: str = "", patches: list = (), grader: str = "test.sh"):
    """Mirror Harbor's shared-mode trial: `sleep infinity` as PID 1, the agent phase (patches + setup) as one
    exec, then tests/ uploaded (writable) and test.sh run as a separate exec.
    Returns (grading dict, per-test results dict, log text)."""
    with tempfile.TemporaryDirectory(prefix="cg-") as tmp:
        tmp = Path(tmp)
        logs = tmp / "logs"
        logs.mkdir()
        script = "cd /app\n"
        for i, patch in enumerate(patches):
            (tmp / f"p{i}.patch").write_text(patch)
            script += f"git apply --whitespace=nowarn /x/p{i}.patch || echo PATCH_FAILED\n"
        if setup:
            (tmp / "setup.sh").write_text(setup)
            script += "bash /x/setup.sh\n"
        (tmp / "agent.sh").write_text(script)
        cid = sh(["docker", "run", "-d", "--rm", "-v", f"{tmp}:/x", "-v", f"{logs}:/logs/verifier", IMAGE,
                  "sh", "-c", "sleep infinity"], capture_output=True).stdout.strip()
        try:
            a = sh(["docker", "exec", cid, "bash", "/x/agent.sh"], capture_output=True, check=False)
            sh(["docker", "cp", f"{Path(tests_dir).resolve()}/.", f"{cid}:/tests"], capture_output=True)
            out = sh(["docker", "exec", cid, "bash", f"/tests/{grader}"], capture_output=True, check=False)
        finally:
            sh(["docker", "rm", "-f", cid], capture_output=True, check=False)
        log = a.stdout + a.stderr + out.stdout + out.stderr
        g = json.loads((logs / "grading.json").read_text()) if (logs / "grading.json").exists() else {}
        g["reward_txt"] = (logs / "reward.txt").read_text().strip() if (logs / "reward.txt").exists() else None
        res = json.loads((logs / "results.json").read_text()) if (logs / "results.json").exists() else {}
        return g, res, log


def batch(jobs: list, tests_dir: Path, extra_tests: dict = None):
    """Run many patch/file variants in one container (fast path for mutation, G4, G8).
    Each job: {name, patches: [text], files: {relpath: text}, tests: [feature filenames], targets: [...]}.
    extra_tests maps feature filename -> text for tests not in tests_dir/feature."""
    with tempfile.TemporaryDirectory(prefix="cb-") as tmp:
        tmp = Path(tmp)
        (tmp / "t").mkdir()
        for f in (tests_dir / "feature").glob("test_*.py"):
            shutil.copy(f, tmp / "t" / f.name)
        for name, body in (extra_tests or {}).items():
            (tmp / "t" / name).write_text(body)
        spec = []
        for j, job in enumerate(jobs):
            paths = []
            for i, p in enumerate(job.get("patches", [])):
                (tmp / f"j{j}_{i}.patch").write_text(p)
                paths.append(f"/x/j{j}_{i}.patch")
            spec.append({**job, "patches": paths, "tests": [f"/x/t/{t}" for t in job["tests"]]})
        (tmp / "jobs.json").write_text(json.dumps(spec))
        shutil.copy(ROOT / "factory" / "batch_in_container.py", tmp / "batch.py")
        sh(["docker", "run", "--rm", "--init", "-v", f"{Path(tests_dir).resolve()}:/tests:ro", "-v", f"{tmp}:/x", IMAGE,
            "python3", "/x/batch.py"], capture_output=True, check=False)
        return json.loads((tmp / "out.json").read_text()) if (tmp / "out.json").exists() else {}
