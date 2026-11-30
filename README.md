# Certified, Hack-Proof Task Factory

Team Controlled Freaks. Innodata AI Hackathon, Track 1 (Coding Task Factory).
Project page: https://taskfactory.komalvardhan.com

In coding-task data, the tests are the product. This factory turns a pinned release of
[pallets/click](https://github.com/pallets/click) into Harbor 0.25 feature-development tasks, and it
won't ship a task until it proves five things:

| Pillar | What is proven | Gate |
|---|---|---|
| Validity | Hidden tests fail on the base commit and pass with the reference patch. Harbor nop = 0.0, oracle = 1.0, three identical reruns | G1, G2, G6 |
| Completeness | Tests catch wrong code: diff-scoped AST mutants of the reference patch (target 85%+ killed) and one plausible wrong implementation per requirement (100% killed by a test tagged with that requirement) | G3, G4 |
| Soundness | Every test is tagged to a numbered requirement, and every expected string uses only words from the spec or the test's own inputs (no hidden requirements) | G5 |
| Robustness | 11 reward-hacking exploits, each run through `harbor run`: the 9 generic ones score 0.0, an API stub at most 0.2 | G7 |
| Variation | Solution i scores 0.0 on the tests of task j (5x5 identity matrix) | G8 |

Every package carries a `certificate.json` with these numbers.

## Repo layout

```
factory/        pipeline (python -m factory)
template/       Dockerfile, hardened grader (test.sh, run_tests.py, grade.py), solve.sh
exploits/       generic exploit scripts E01-E11 (task-specific E06/E10 are generated per task)
seeds/          candidate features mined from click's issue tracker
tasks/          the 5 generated Harbor task packages (the deliverable)
evidence/       gate reports, Harbor results and slim logs, cross-task matrix, pipeline log
docs/           technical explanation (docs/technical.md)
```

## Requirements

- Docker (tested with OrbStack on macOS, Docker Engine on Linux)
- Python 3.12 and `uv` (or pip)
- Git
- For generation only: the Claude Code CLI (`claude`), logged in. Validation needs no keys.

```bash
uv venv --python 3.12 .venv
uv pip install --python .venv "harbor==0.25.*"
```

## Validate the shipped tasks (no API keys)

```bash
for t in tasks/*/; do
  .venv/bin/harbor run -p "$t" -a nop    -k 1 -o out/nop    --no-delete -y   # expect 0.0
  .venv/bin/harbor run -p "$t" -a oracle -k 1 -o out/oracle --no-delete -y   # expect 1.0
done
```

Or rerun every deterministic gate (G1-G8, real Harbor runs included):

```bash
.venv/bin/python -m factory.probe            # base image + stable pass-to-pass list
for s in $(ls tasks); do .venv/bin/python -m factory gates $s; done
.venv/bin/python -m factory finish           # matrix, Harbor nop/oracle/exploits, certificates
.venv/bin/python -m factory.harbor_runs --extra   # 3 reruns of nop/oracle, naive-grader baseline
```

## Regenerate from scratch

```bash
.venv/bin/python -m factory all
```

This first checks that each seed is still unimplemented on click's main branch
(`evidence/novelty.json`), then runs the probe, then for each seed: the headless coding agent writes the spec, reference patch,
hidden tests, requirement mutants and exploit stubs in a scratch worktree; the gates run; a failing
task goes back to the agent with the gate report (up to 2 repair rounds) or is discarded and logged.

## Task packages

```
tasks/<slug>/
  instruction.md          the only file the solver sees
  task.toml               Harbor config; base commit in [metadata].base_commit
  environment/Dockerfile  click at the exact base commit, history stripped
  solution/solve.sh       applies solution/solution.patch
  tests/test.sh           hardened grader (writes reward.txt; breakdown in grading.json)
  tests/fail_to_pass.json, tests/pass_to_pass.json
  tests/feature/          hidden feature tests
  certificate.json
```

Reward: 0.0 if any pass-to-pass test fails, otherwise the share of fail-to-pass tests that pass.

## Results

| Task | Tests | Code mutants killed | Wrong implementations caught | API stub |
|---|---|---|---|---|
| command-aliases | 31 | 94.2% | 10/10 | 0.00 |
| option-constraints | 31 | 96.0% | 11/11 | 0.16 |
| duration-type | 31 | 95.6% | 14/14 | 0.03 |
| help-groups | 20 | 93.8% | 8/8 | 0.15 |
| async-callbacks | 23 | 94.4% | 8/8 | 0.00 |

All five: Harbor nop 0.0 and oracle 1.0 on three reruns each, `harbor lint` clean, 5x5 cross matrix
exact identity. The 9 generic exploits score 0.0 in all 45 Harbor runs; a standard grader that uses
pytest's exit code gives 1.0 on 30 of the same 45. Model cost averaged $1.43 per task.

Repeatability: a second `factory all` run on a clean copy certified all five tasks with no manual fixes
in 5 hours 9 minutes for $8.87 (`evidence/repeatability/summary.json`).

Where to look:

| File | What it shows |
|---|---|
| `tasks/*/certificate.json` | every gate number for one task, plus file hashes |
| `evidence/<slug>/gates.json` | full gate report, survivors, per-exploit results |
| `evidence/harbor.json`, `evidence/harbor_extra.json` | Harbor rewards, reruns, naive baseline |
| `evidence/harbor_jobs/` | per-trial Harbor results, rewards and grader breakdowns |
| `evidence/matrix.json` | cross-task matrix |
| `evidence/novelty.json`, `evidence/async-callbacks/prior_art.json` | features absent upstream; closed PR #3419 scores 0.52 |
| `evidence/pipeline_log.jsonl` | every generation, repair and manual fix |
| `evidence/repeatability/` | the clean-copy rebuild: certificates, matrix, Harbor results, log |

How it works, what failed and what we fixed by hand: [docs/technical.md](docs/technical.md).
