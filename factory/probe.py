"""Stage 0: build the base image and find the stable pass-to-pass set (passed in 3 of 3 runs)."""

import json
import tempfile
from pathlib import Path

from . import core, generate


def novelty() -> dict:
    """Each seed's probe names must not already exist in src/ at the base commit or on upstream main."""
    core.ensure_clone()
    core.EVIDENCE.mkdir(exist_ok=True)
    core.sh(["git", "-C", str(core.CLONE), "fetch", "-q", "origin", "main"])
    main = core.sh(["git", "-C", str(core.CLONE), "rev-parse", "FETCH_HEAD"], capture_output=True).stdout.strip()
    out = {"main_commit": main, "seeds": {}}
    for slug, seed in generate.seeds().items():
        hits = {f"{ref[:8]}:{name}": core.sh(["git", "-C", str(core.CLONE), "grep", "-c", "-F", "-w", name, ref, "--", "src"],
                                              capture_output=True, check=False).stdout.split()
                for name in seed["probe_names"] for ref in (core.BASE, main)}
        out["seeds"][slug] = {"novel": not any(hits.values()), "hits": {k: v for k, v in hits.items() if v}}
    (core.EVIDENCE / "novelty.json").write_text(json.dumps(out, indent=1) + "\n")
    return out


def run(reruns: int = 3) -> list:
    core.ensure_clone()
    core.build_image()
    runs = []
    with tempfile.TemporaryDirectory(prefix="probe-") as tmp:
        tests = Path(tmp) / "tests"
        core.stage_tests(tests, {"test_feature_probe.py": ""}, [], [])
        for i in range(reruns):
            g, res, log = core.grade(tests)
            passed = {t for t, o in res.items() if o == "passed"}
            print(f"probe run {i + 1}: {len(passed)} passed, {len(res)} recorded, reward {g.get('reward_txt')}")
            runs.append(passed)
    runs = [{t for t in r if "test_feature_probe" not in t} for r in runs]  # drop random tripwire ids
    stable = sorted(set.intersection(*runs))
    flaky = sorted(set.union(*runs) - set.intersection(*runs))
    out = {"base_commit": core.BASE, "reruns": reruns, "stable_pass": len(stable), "flaky": flaky}
    core.EVIDENCE.mkdir(exist_ok=True)
    (core.EVIDENCE / "probe.json").write_text(json.dumps(out, indent=1) + "\n")
    (core.WORK / "p2p.json").write_text(json.dumps(stable) + "\n")
    print(json.dumps(out))
    if not stable:
        raise SystemExit("base is not green")
    return stable


if __name__ == "__main__":
    print(json.dumps(novelty(), indent=1))
    run()
