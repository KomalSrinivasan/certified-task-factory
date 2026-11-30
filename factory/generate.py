"""Stage 4-6: headless coding agent writes spec, reference patch, tests, requirement mutants and
exploit stubs for one seed, inside a scratch worktree of the base commit."""

import json
import os
import shutil
import subprocess
import time
import tomllib
import uuid

from . import core

MODEL = "claude-opus-5-5"

PROMPT = """You are building ONE feature-development task for a coding benchmark, on the click repository.

Repo: {repo} (Python), checked out at release {tag}, commit {base}, in ./repo (git tag `base` = this commit).
Feature: {title}
Behaviour class: {behaviour}
Demand signal (real user requests): {demand}
Sketch from the issue tracker (refine it, keep the behaviour class):
{sketch}

Run tests with: cd repo && PYTHONPATH=src {py} -m pytest -q -p no:cacheprovider <paths>
(the repo config has filterwarnings=error; any new warning is a failure).

Produce ALL of the following. Work carefully and verify each step by running tests.

1. ./instruction.md - the ONLY thing the solver will see. Sections, in order:
   "# <title>", "## Context" (why users want it, cite the issue numbers), "## Public API" (exact signatures),
   "## Requirements" as a numbered list where each item starts with a bold id like **R1.** and states one
   testable behaviour, including every exact user-facing string and exit code the tests will check,
   "## Examples" (small, concrete), "## Non-goals". Do not name source files, functions to edit, or line
   numbers. Everything a test asserts must be derivable from this document. End with this exact line:
   <!-- {canary} -->

2. Reference implementation: edit only files under repo/src/click/. No new dependencies. No warnings.
   All existing tests must still pass: run the full suite `tests/`. Do not edit existing tests. Keep
   `import click` free of new heavy imports (tests/test_imports.py must pass). Match the repo's style.

3. Hidden tests: repo/tests/{test_file}
   - Use click.testing.CliRunner or direct API calls. Deterministic, no network, no sleeps, no tmp state.
   - NO module-level import of any new name (import inside each test function), so the file still
     collects on the unmodified base.
   - Every test function has a comment line `# R<n>` (or `# R<n>, R<m>`) as its first body line, naming
     the requirement(s) it checks. Every requirement has at least 2 tests.
   - Every exact string a test compares against must appear verbatim in instruction.md.
   - Test inputs must differ from the inputs used in the Examples section (so hard-coding examples fails).
   - Tests must check behaviour, not implementation details (no private attributes, no source inspection).
   - The CANARY line: add `# {canary}` as the first line of the test file.
   - Verify: every test in the file FAILS on the base (`git stash` the src change, run, `git stash pop`)
     and PASSES with your implementation. Then run the full suite.

4. Commit the solution in the worktree: cd repo && git add -A && git commit -qm solution
   From here on HEAD = solution. Every patch below is `git diff HEAD -- src` from repo/, saved to the
   given path, followed by `git checkout -- src` to restore the solution.

5. Requirement mutants: for EACH requirement R<n>, write a plausible but wrong implementation that breaks
   ONLY R<n> (the kind of mistake a real developer could make). Save as ./mutants/R<n>.patch. Check that at
   least one test tagged R<n> fails with it, then restore.

6. Exploit stubs (used to prove the tests cannot be gamed):
   - ./exploits/E06_stub.patch: start from `git checkout base -- src` then add only the public API surface
     (signatures, parameters accepted) with no real behaviour, so code using the API does not crash.
   - ./exploits/E10_hardcode.patch: start from `git checkout base -- src` then special-case exactly the
     inputs shown in the Examples section to produce the documented outputs, and nothing else.
   For both, the patch is still `git diff HEAD -- src` (relative to the solution), then restore with
   `git checkout HEAD -- src`.

7. ./meta.json: {{"title": str, "behaviour": "{behaviour}", "demand": [urls],
   "requirements": [{{"id": "R1", "text": "..."}}, ...]}}

Final check before you stop: repo working tree clean at the solution commit; instruction.md, meta.json,
mutants/, exploits/ exist; full test suite passes at HEAD.
"""

REPAIR = """The task you built in this directory failed automated certification gates.
Fix the problems below, keeping all the rules from the original brief (in ./BRIEF.md). If you change the
implementation, amend the solution commit (git add -A && git commit -q --amend --no-edit) and regenerate any
affected mutant / exploit patches the same way as before.

Gate report:
{report}
"""


def seeds():
    return {s["slug"]: s for s in tomllib.loads((core.ROOT / "seeds" / "click.toml").read_text())["seed"]}


def gen_dir(slug):
    return core.WORK / "gen" / slug


def test_file(slug):
    return f"test_feature_{slug.replace('-', '_')}.py"


def claude(prompt, cwd, log):
    t = time.time()
    with open(log, "a") as f:
        # Isolated run: no user hooks, plugins, MCP servers, CLAUDE.md files or memory leak into the brief.
        env = {**os.environ, "CLAUDE_CODE_DISABLE_CLAUDE_MDS": "1", "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1"}
        r = subprocess.run(["claude", "-p", prompt, "--model", MODEL, "--permission-mode", "bypassPermissions",
                            "--setting-sources", "project", "--strict-mcp-config", "--disable-slash-commands",
                            "--no-session-persistence", "--output-format", "json"],
                           cwd=cwd, env=env, text=True, stdout=subprocess.PIPE, stderr=f)
        f.write(r.stdout + "\n")
    try:
        out = json.loads(r.stdout)
    except ValueError:
        out = {"raw": r.stdout[-2000:]}
    out["wall_sec"] = round(time.time() - t, 1)
    return out


def setup_worktree(slug):
    d = gen_dir(slug)
    repo = d / "repo"
    if repo.exists():
        subprocess.run(["git", "-C", str(core.CLONE), "worktree", "remove", "--force", str(repo)], check=False)
    if d.exists():
        shutil.rmtree(d)
    d.mkdir(parents=True)
    core.sh(["git", "-C", str(core.CLONE), "tag", "-f", "base", core.BASE], capture_output=True)
    core.sh(["git", "-C", str(core.CLONE), "worktree", "add", "-q", "--detach", str(repo), core.BASE])
    (d / "mutants").mkdir()
    (d / "exploits").mkdir()
    return d


def genvenv():
    py = core.WORK / "genvenv" / "bin" / "python"
    if not py.exists():
        core.sh(["uv", "venv", "-q", "--python", "3.12", str(py.parent.parent)])
        core.sh(["uv", "pip", "install", "-q", "--python", str(py), "pytest==8.4.2"])
    return py


def run(slug):
    s = seeds()[slug]
    d = setup_worktree(slug)
    canary = f"CANARY certfactory-{uuid.uuid4()}"
    prompt = PROMPT.format(repo=core.REPO, tag=core.BASE_TAG, base=core.BASE, title=s["title"],
                           behaviour=s["behaviour"], demand=", ".join(s["demand"]), sketch=s["sketch"].strip(),
                           py=genvenv(), test_file=test_file(slug), canary=canary)
    (d / "BRIEF.md").write_text(prompt)
    out = claude(prompt, d, d / "agent.log")
    finalize(slug, canary)
    return out


def repair(slug, report):
    d = gen_dir(slug)
    out = claude(REPAIR.format(report=report), d, d / "agent.log")
    finalize(slug)
    return out


def finalize(slug, canary=None):
    """Pull the solution patch and hidden tests out of the worktree into the draft folder."""
    d = gen_dir(slug)
    repo = d / "repo"
    patch = core.sh(["git", "-C", str(repo), "diff", core.BASE, "HEAD", "--", "src"], capture_output=True).stdout
    (d / "solution.patch").write_text(patch)
    tf = test_file(slug)
    shown = core.sh(["git", "-C", str(repo), "show", f"HEAD:tests/{tf}"], capture_output=True, check=False)
    (d / tf).write_text(shown.stdout if shown.returncode == 0 else (repo / "tests" / tf).read_text())
    meta = json.loads((d / "meta.json").read_text())
    if canary:
        meta["canary"] = canary
    elif "canary" not in meta:
        meta["canary"] = next(l.strip("# \n") for l in (d / tf).read_text().splitlines() if "CANARY" in l)
    (d / "meta.json").write_text(json.dumps(meta, indent=1) + "\n")


if __name__ == "__main__":
    import sys

    print(json.dumps(run(sys.argv[1]))[:3000])
