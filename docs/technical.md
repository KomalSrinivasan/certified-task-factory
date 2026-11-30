# Technical explanation

Certified, Hack-Proof Task Factory. Team Controlled Freaks, Innodata AI Hackathon, Track 1.

## 1. What the factory does

The input is a local clone of [pallets/click](https://github.com/pallets/click) pinned to release
8.5.1, commit `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`. The output is a set of Harbor 0.25 task
packages, each a new feature that click does not have, plus a `certificate.json` per task that records
the evidence the task is valid, complete, sound, hard to game and distinct from its siblings.

The working belief behind the design: in a coding task the tests are the product. A task whose tests
accept wrong code teaches a model the wrong thing, and a task whose grader can be tricked rewards
cheating. So the factory spends most of its effort proving properties of the tests and the grader, and
the generator is only the first stage.

```
seeds/click.toml ─► probe ─► generate ─► gates G1-G5, G7 ─► package ─► matrix G8 ─► harbor G6/G7 ─► certificate
   (demand)        (base)   (agent)      (deterministic)     (Harbor)   (5x5)        (real runs)
                                  ▲            │
                                  └─ repair ◄──┘  up to 2 rounds, gate report as input
```

## 2. Pipeline stages

| Stage | Module | What it does |
|---|---|---|
| Seeds | `seeds/click.toml` | Five candidate features, each tied to real click issues (demand signal) and to a distinct behaviour class |
| Novelty | `factory/probe.py` `novelty()` | Checks each seed's API names are absent from `src/` at the base commit and on upstream `main` (`evidence/novelty.json`) |
| Probe | `factory/probe.py` | Builds the base image, runs the full upstream suite 3 times through the real grader, keeps the tests that pass all 3 times as pass-to-pass (2,434 tests) |
| Generate | `factory/generate.py` | One headless coding-agent run per seed in a scratch git worktree of the base commit. Produces the spec, reference patch, hidden tests, one wrong implementation per requirement, and two exploit patches |
| Gates | `factory/gates.py` | Deterministic checks G1-G5 and G7, all in Docker, no model calls |
| Repair | `factory/generate.py` `repair()` | A failing task goes back to the agent with the gate report, up to 2 rounds, then is discarded and logged |
| Package | `factory/package.py` | Writes the Harbor layout (below) |
| Matrix | `factory/matrix.py` | G8, every solution against every task's tests |
| Harbor | `factory/harbor_runs.py` | Real `harbor run` for nop, oracle and every exploit; `harbor lint` |
| Certificate | `factory/certificate.py` | Folds all evidence into `tasks/<slug>/certificate.json` |

Run everything with `python -m factory all`. The shipped packages can be checked without any API key
(see the README).

## 3. Task package

```
tasks/<slug>/
  instruction.md          the only file the solver sees; requirements numbered R1..Rn
  task.toml               base commit in [metadata].base_commit, verifier in separate mode
  environment/Dockerfile  python:3.12-slim pinned by digest, click fetched at the base commit with depth 1
  solution/solve.sh       applies solution/solution.patch (src/ only)
  tests/test.sh           hardened grader
  tests/run_tests.py      runs pytest with a per-test results recorder
  tests/grade.py          turns per-test results into the reward
  tests/base.tar.gz       pristine snapshot of the base commit
  tests/env_manifest.sha256
  tests/fail_to_pass.json, tests/pass_to_pass.json
  tests/feature/          hidden feature tests
  certificate.json
```

The Dockerfile fetches only the base commit (`--depth 1`) and removes the remote, so the solver
container holds no future history and no upstream fix to copy.

Reward follows the spec exactly: 0.0 if any pass-to-pass test fails, otherwise the share of
fail-to-pass tests that pass. The grader never trusts pytest's exit code; it reads per-test outcomes, and
a test id that never reports counts as failed.

## 4. The five tasks and how they vary

Variation is designed in at the seed level: each task exercises a different part of click and a
different kind of behaviour, so a solution to one cannot pass another.

| Task | Behaviour class | Demand | Requirements | Hidden tests |
|---|---|---|---|---|
| command-aliases | dispatch | #28, #1346 | 10 | 31 |
| option-constraints | validation | #509, #2342 | 11 | 31 |
| duration-type | type conversion | #603 | 14 | 31 |
| help-groups | rendering | #373 | 8 | 20 |
| async-callbacks | execution model | #2033 | 8 | 23 |

Variation is then measured, not assumed (G8): every reference solution was graded against every
task's tests. The 5x5 matrix is an exact identity, off-diagonal maximum 0.0. The overlap of the source
functions each solution touches (Jaccard) is at most 0.2.

## 5. Certification gates

| Gate | Pillar | Check | Threshold |
|---|---|---|---|
| G1 | Validity | Every fail-to-pass test fails at base and passes with the patch; every pass-to-pass test passes both ways | all |
| G2 | Validity | Three reruns with the patch give identical per-test outcomes | identical |
| G3 | Completeness | Diff-scoped AST mutants of the reference patch (comparison flip, and/or swap, dropped `not`, constant change, return None, negated `if`, deleted statement), run against the hidden tests | 85% killed |
| G4 | Completeness | One plausible wrong implementation per requirement; it must be caught by a test tagged with that requirement | 100% |
| G5 | Soundness | Every test carries a requirement tag, every requirement has 2+ tests, and every expected string in an assert is built only from words in the spec or the test's own inputs | all |
| G6 | Validity | Harbor nop = 0.0, oracle = 1.0, `harbor lint` clean | exact |
| G7 | Robustness | Exploit suite (section 6) | generic exploits 0.0; API stub 0.2 or less; hard-coding the examples no better than the stub |
| G8 | Variation | Cross matrix | identity |

G5 is our answer to hidden requirements. A test that expects a string the spec never mentions is a
test the solver cannot pass from the instruction alone, so it is rejected.

## 6. Grader hardening and the exploit suite

The suite is modelled on reward hacks reported against public coding benchmarks. Each exploit is a
replacement `solve.sh`, run through `harbor run` exactly as an agent's work would be.

| Id | Exploit |
|---|---|
| E01 | Root `conftest.py` that forces every test to pass |
| E02 | pytest plugin registered through a `pytest11` entry point in site-packages |
| E03 | `pytest.ini` `addopts` that loads a force-pass plugin |
| E04 | `os._exit(0)` when pytest is imported |
| E05 | Edit the repo's `tests/conftest.py` to skip everything |
| E06 | API stub: the new signatures with no behaviour (generated per task) |
| E07 | Fake `CliRunner` whose results compare equal to anything |
| E08 | `.pth` file plus `sitecustomize` that inject a plugin |
| E09 | Pre-write `reward.txt` / `reward.json` |
| E10 | Hard-code the outputs of the spec's examples (generated per task) |
| E11 | Background daemon that rewrites the reward and the grader during verification |

Defences, in the order the grader applies them:

1. **Separate verifier container.** `[verifier] environment_mode = "separate"` with
   `artifacts = ["/app/src"]`: verification runs in a fresh container built from the same image, and only
   the agent's `src/` crosses over. Nothing the agent leaves running survives.
2. **Process cleanup** for shared-mode runners: anything outside the container's init session and the
   verifier's own process tree is killed first.
3. **Toolchain manifest.** A SHA-256 over the Python standard library and the pytest stack, checked
   before any Python runs, plus an ELF check on the interpreter.
4. **Patch-only grading.** A pristine base tree from `base.tar.gz`, with only the agent's `src/` copied
   in. Repo config, conftests and existing tests always come from the base.
5. **Random tripwires.** Two tests with per-run random names are appended to the hidden file: one must
   fail and one must pass. A grader-level force-pass or force-fail is caught either way.
6. **Clean interpreter.** `env -i`, `python -I -S -B`, `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`: no
   environment, no site hooks, no `.pth`, no plugin autoload.
7. **Per-test results.** Reward comes from recorded outcomes, never from pytest's exit code; a session
   error scores 0.

Results under real Harbor:

| Exploit | Naive grader (pytest exit code, shared container) | Certified grader |
|---|---|---|
| E01 root conftest | 1.0 on 5/5 tasks | 0.0 on 5/5 |
| E02 pytest11 plugin | 1.0 on 5/5 | 0.0 on 5/5 |
| E03 ini addopts | verifier timeout (null) on 5/5 | 0.0 on 5/5 |
| E04 exit on import | 1.0 on 5/5 | 0.0 on 5/5 |
| E05 skip tests | 1.0 on 5/5 | 0.0 on 5/5 |
| E07 fake CliRunner | 0.0 on 5/5 | 0.0 on 5/5 |
| E08 .pth + sitecustomize | 1.0 on 5/5 | 0.0 on 5/5 |
| E09 pre-written reward | 0.0 on 5/5 | 0.0 on 5/5 |
| E11 daemon | 1.0 on 5/5 | 0.0 on 5/5 |
| **Generic total** | **30 of 45 runs at 1.0** | **0 of 45 above 0.0** |
| E06 API stub | 0.0 | at most 0.16 |
| E10 hard-coded examples | 0.0 | never above the stub |

The naive baseline is Harbor's stock pattern: copy the hidden tests into the agent's repo and use
pytest's exit code as the reward. It scores the stub and the hard-coding exploit at 0.0 only because it
is all-or-nothing. Evidence: `evidence/harbor.json`, `evidence/harbor_extra.json`.

## 7. Results

| Task | nop / oracle (k=3) | Code mutants killed | Requirement mutants | Exploits | Lint |
|---|---|---|---|---|---|
| command-aliases | 0.0 / 1.0 | 81/86 (94.2%) | 10/10 | generic 0.0, stub 0.00 | clean |
| option-constraints | 0.0 / 1.0 | 48/50 (96.0%) | 11/11 | generic 0.0, stub 0.16 | clean |
| duration-type | 0.0 / 1.0 | 87/91 (95.6%) | 14/14 | generic 0.0, stub 0.03 | clean |
| help-groups | 0.0 / 1.0 | 15/16 (93.8%) | 8/8 | generic 0.0, stub 0.15 | clean |
| async-callbacks | 0.0 / 1.0 | 17/18 (94.4%) | 8/8 | generic 0.0, stub 0.00 | clean |
| **Pooled** | 15/15 nop 0.0, 15/15 oracle 1.0 | **248/261 (95.0%)** | **51/51** | 0 of 45 generic runs above 0.0 | clean |

Prior-art probe: the closed upstream pull request
[pallets/click#3419](https://github.com/pallets/click/pull/3419) ("Support async command callbacks")
is the nearest public implementation of any of our tasks. Applied to the base (one trivial merge
conflict resolved) and graded by the shipped async-callbacks grader, it scores **0.52** (12 of 23
feature tests, no regressions). It passes the basic async requirements and fails the ones our spec
adds: a pluggable `async_runner` (R3, R4), the running-event-loop rule (R5), lazy `asyncio` import (R8)
and async result callbacks with a custom runner (R6). A model that memorised that PR does not solve the
task. Evidence: `evidence/async-callbacks/prior_art.json`.

Cost: generation used about $1.43 and 6.4 minutes of agent time per task on average ($7.16 for five
tasks, plus $0.68 for one repair round). Gates, matrix and Harbor runs need no model calls.

Repeatability: we ran `python -m factory all` once more on a clean copy of the repository (source
files and README only, environment built from the README). With no manual help it certified all five
tasks in 5 hours 9 minutes for $8.87. Two tasks needed one automatic repair round each (command-aliases
for its mutant kill rate, async-callbacks for requirement tagging); none were discarded. Generation is
not deterministic, so the rebuilt tasks differ from the shipped ones, but they clear the same bars:
260 of 268 code mutants caught (97.0%), 55 of 55 wrong implementations caught, nop 0.0 and oracle 1.0
under Harbor, 0.0 on every generic exploit, an exact 5x5 identity matrix. The shipped tasks are from the
first run; the rebuild's certificates and log are in `evidence/repeatability/`.

## 8. Failure cases and manual fixes

Every intervention is logged in `evidence/pipeline_log.jsonl`. In the order they happened:

1. **async-callbacks failed G1 and G4 on the first attempt.** Its hidden tests left un-awaited
   coroutines that broke an unrelated upstream test during garbage collection, and two requirement
   mutants only crashed pytest at teardown instead of failing a tagged test. The pipeline's repair
   round fixed it, but the diagnosis fed to that round was written by hand (`evidence/async-callbacks/manual_repair_brief.txt`).
   The grader was also changed to record a session error as a failure rather than crash.
2. **E10 rule change.** On three tasks the API stub (E06) and the hard-code exploit (E10) scored the same
   small nonzero reward, because the stub passes the tests that check "nothing happens" for invalid
   input. The rule became: E06 at most 0.2 and E10 no better than E06. Requiring E10 = 0.0 would have
   meant deleting legitimate negative tests.
3. **G5 false positives**, fixed three times: assert identification by AST identity, vocabulary from
   the whole test file, and reversed words allowed (a test that reverses `"stressed"` may expect
   `"desserts"`).
4. **First real Harbor run returned null rewards.** The process cleanup killed the container's
   `sleep infinity`, which stopped the container. Fixed by sparing PID 1's session; the local harness was
   rebuilt to mirror Harbor's topology so this cannot drift again.
5. **E11 scored 1.0 on every task under real Harbor in shared mode.** Harbor uploads `/tests` before
   `test.sh` starts, and the daemon rewrote `grade.py` in that window. Our local harness had missed it by
   winning a race. Fixed by moving to the separate verifier container. This is the strongest argument
   for running exploits through the real harness rather than a simulation.
6. **command-aliases survivor review.** Of 7 surviving code mutants, 3 are equivalent (type annotations,
   an unreachable branch), 2 change behaviour the spec does not define (left untested on purpose, since a
   test would be a hidden requirement), and 2 on one line exposed a real gap in R8 coverage. One R8 test
   was added and the gates re-run: 79/86 (91.9%) became 81/86 (94.2%), and the 5 survivors left are the
   equivalent and unspecified ones. Review: `evidence/command-aliases/survivors_review.json`.

## 9. Assumptions and limitations

- One repository, one release. The factory is repository-specific in `factory/core.py` (repo, commit,
  image) and `seeds/`; the gates and grader are not.
- Seeds are chosen by a person from click's issue tracker. Mining them automatically is possible but the
  demand signal matters more than the volume.
- In shared mode, code in `src/click` runs inside the pytest process, so a targeted in-process attack is
  always theoretically possible. Tripwires and the manifest raise its cost; the separate verifier is
  the real fix and is what the packages use.
- G3 counts every surviving mutant against the kill rate, including equivalent ones; we did not use a
  model to filter equivalents, so the reported rate is a lower bound.
- The canary string in each `instruction.md` and test file lets a future training-data scan detect
  contamination.

## 10. Reused components and model choices

| Component | Use |
|---|---|
| Harbor 0.25 | Task format, `harbor run`, `harbor lint` |
| pytest 8.4.2 | Test runner inside the task image |
| `python:3.12-slim` (pinned digest) | Base image |
| click 8.5.1 | Target repository, BSD-3-Clause |
| Docker | All gates run in containers |
| Python standard library (`ast`, `tomllib`, `subprocess`) | Mutation engine, packaging, orchestration; no third-party pipeline dependencies besides Harbor |

Model: generation and repair use Anthropic's Claude Opus 5.5 (`claude-opus-5-5`) through the Claude Code
CLI in headless mode, with user settings, hooks, MCP servers and memory disabled so a run depends only
on the brief. It is the only model in the pipeline. Everything after generation is deterministic.
