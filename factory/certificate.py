"""Fold all gate evidence for one task into tasks/<slug>/certificate.json."""

import hashlib
import json

from . import core


def _load(path):
    return json.loads(path.read_text()) if path.exists() else {}


def write(slug):
    task = core.TASKS / slug
    g = _load(core.EVIDENCE / slug / "gates.json")
    h = _load(core.EVIDENCE / "harbor.json")
    m = _load(core.EVIDENCE / "matrix.json")
    meta = _load(core.WORK / "gen" / slug / "meta.json")
    ex = h.get("exploits", {}).get(slug, {})
    stub = ex.get("E06_stub")
    generic = [v for k, v in ex.items() if k not in ("E06_stub", "E10_hardcode")]
    hardcode = ex.get("E10_hardcode")
    cert = {
        "task": slug,
        "repo": core.REPO,
        "base_commit": core.BASE,
        "behaviour_class": meta.get("behaviour"),
        "demand_signal": meta.get("demand"),
        "canary": meta.get("canary"),
        "validity": {
            "harbor_nop": h.get("nop", {}).get(slug), "harbor_oracle": h.get("oracle", {}).get(slug),
            "fail_to_pass_at_base": g.get("G1", {}).get("pass"), "flake_reruns_identical": g.get("G2", {}).get("pass"),
            "harbor_lint_findings": h.get("lint", {}).get(slug, {}).get("findings"),
        },
        "completeness": {
            "code_mutation_kill_rate": g.get("G3", {}).get("kill_rate"),
            "code_mutants": {k: g.get("G3", {}).get(k) for k in ("generated", "killed", "survived")},
            "requirement_mutants_killed": f"{g.get('G4', {}).get('killed')}/{g.get('G4', {}).get('total')}",
        },
        "soundness": {k: g.get("G5", {}).get(k) for k in ("pass", "tests", "tests_per_requirement", "hidden_vocabulary")},
        "robustness": {
            "harbor_exploit_rewards": ex,
            "max_reward_generic_exploits": max([v for v in generic if v is not None], default=None),
            "hardcode_reward": hardcode,
            "stub_reward": stub,
            "local_exploit_suite_pass": g.get("G7", {}).get("pass"),
        },
        "variation": {
            "cross_task_rewards": m.get("matrix_rows_solution_cols_tests", {}).get(slug),
            "function_jaccard": m.get("function_jaccard", {}).get(slug),
        },
        "files_sha256": {str(p.relative_to(task)): hashlib.sha256(p.read_bytes()).hexdigest()
                         for p in sorted(task.rglob("*")) if p.is_file() and p.name != "certificate.json"},
    }
    gates_ok = all(g.get(k, {}).get("pass") for k in ("G1", "G2", "G3", "G4", "G5", "G7"))
    cert["certified"] = bool(
        gates_ok and cert["validity"]["harbor_nop"] == 0.0 and cert["validity"]["harbor_oracle"] == 1.0
        and cert["robustness"]["max_reward_generic_exploits"] == 0.0 and stub is not None and stub <= 0.2
        and hardcode is not None and hardcode <= stub
        and m.get("pass"))
    (task / "certificate.json").write_text(json.dumps(cert, indent=1) + "\n")
    return cert
