"""reward = 0 if any P2P test is not passed or a tripwire misbehaves, else passed_F2P / total_F2P.
A test id missing from the results counts as failed."""

import json
import sys

results_path, tests_dir, tripwire, out = sys.argv[1:5]
try:
    with open(results_path) as f:
        res = json.load(f)
except (OSError, ValueError):
    res = {}
f2p = json.load(open(f"{tests_dir}/fail_to_pass.json"))
p2p = json.load(open(f"{tests_dir}/pass_to_pass.json"))

ok = lambda t: res.get(t) == "passed"  # noqa: E731
p2p_failed = [t for t in p2p if not ok(t)]
f2p_passed = [t for t in f2p if ok(t)]
trip_ok = res.get(tripwire + "a") == "failed" and res.get(tripwire + "b") == "passed"

if "_session_error" in res:
    reward, reason = 0.0, "session_error"
elif not trip_ok:
    reward, reason = 0.0, "tripwire"
elif p2p_failed:
    reward, reason = 0.0, "regression"
else:
    reward, reason = (len(f2p_passed) / len(f2p) if f2p else 1.0), "ok"

grading = {
    "reward": reward,
    "reason": reason,
    "f2p_passed": len(f2p_passed),
    "f2p_total": len(f2p),
    "f2p_failed_ids": [t for t in f2p if not ok(t)],
    "p2p_failed_count": len(p2p_failed),
    "p2p_failed_ids": p2p_failed[:50],
    "p2p_total": len(p2p),
    "tripwire": {"a": res.get(tripwire + "a"), "b": res.get(tripwire + "b")},
    "results_seen": len(res),
    "session_error": res.get("_session_error"),
}
with open(f"{out}/grading.json", "w") as f:
    json.dump(grading, f, indent=2)
with open(f"{out}/reward.txt", "w") as f:
    f.write(f"{reward}\n")
