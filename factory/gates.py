"""Certification gates for one generated task. Writes evidence/<slug>/gates.json.

G1 fail/pass   G2 flake   G3 code mutants   G4 requirement mutants   G5 static soundness
G7 exploit suite (local docker, same test.sh; real Harbor runs live in factory.harbor_runs)."""

import ast
import json
import re
import shutil
import sys
import tempfile
import time
from pathlib import Path

from . import core, generate, mutate, package

EXPLOITS = core.ROOT / "exploits"
MUTATION_TARGET = 0.85


def tagged_tests(test_src: str) -> dict:
    """{test_name: [R ids]} from `# R<n>` comments inside each test function."""
    lines = test_src.splitlines()
    out = {}
    for node in ast.parse(test_src).body:
        if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
            body = "\n".join(lines[node.lineno - 1:node.end_lineno])
            out[node.name] = sorted(set(re.findall(r"\bR\d+\b", " ".join(re.findall(r"#.*", body)))))
    return out


def g5_static(test_src: str, instruction: str, req_ids: list) -> dict:
    tags = tagged_tests(test_src)
    untagged = [t for t, r in tags.items() if not r]
    unknown = sorted({r for rs in tags.values() for r in rs} - set(req_ids))
    per_req = {r: [t for t, rs in tags.items() if r in rs] for r in req_ids}
    uncovered = [r for r, ts in per_req.items() if not ts]
    # Vocabulary traceability: every word in an expected string (a constant in an assert, outside any
    # call) must come from the spec or from inputs somewhere in the test file. Catches hidden requirements.
    spec_words = set(re.findall(r"[A-Za-z]{3,}", instruction.lower()))
    tree = ast.parse(test_src)
    expected_ids, per_test = set(), {}
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
            for a in (n for n in ast.walk(node) if isinstance(n, ast.Assert)):
                in_calls = {id(c) for call in ast.walk(a) if isinstance(call, ast.Call) for c in ast.walk(call)}
                for c in ast.walk(a):
                    if isinstance(c, ast.Constant) and isinstance(c.value, str) and id(c) not in in_calls:
                        expected_ids.add(id(c))
                        per_test.setdefault(node.name, set()).add(c.value)
    inputs = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in expected_ids:
            inputs.add(n.value)
        elif isinstance(n, ast.Name):
            inputs.add(n.id)
        elif isinstance(n, (ast.FunctionDef, ast.ClassDef)):
            inputs.add(n.name)
        elif isinstance(n, ast.arg):
            inputs.add(n.arg)
        elif isinstance(n, ast.Attribute):
            inputs.add(n.attr)
    vocab = spec_words | set(re.findall(r"[A-Za-z]{3,}", " ".join(inputs).lower()))
    vocab |= {w[::-1] for w in vocab}  # outputs computed by reversing an input (common in CLI tests)
    hidden = []
    for test, strings in per_test.items():
        for s in strings:
            missing = sorted({w for w in re.findall(r"[A-Za-z]{3,}", s.lower()) if w not in vocab})
            if missing:
                hidden.append({"test": test, "string": s[:120], "unknown_words": missing})
    ok = not (untagged or unknown or uncovered or hidden)
    return {"pass": ok, "tests": len(tags), "untagged": untagged, "unknown_tags": unknown,
            "uncovered_requirements": uncovered, "tests_per_requirement": {r: len(t) for r, t in per_req.items()},
            "hidden_vocabulary": hidden}


def code_mutants(slug, dr, tests_dir, test_name):
    repo = generate.gen_dir(slug) / "repo"
    jobs, meta = [], {}
    for path, lines in mutate.added_lines(dr["patch"]).items():
        src = (repo / path).read_text()
        for mid, desc, msrc in mutate.mutants(path, src, lines):
            jobs.append({"name": mid, "patches": [dr["patch"]], "files": {path: msrc},
                         "tests": [test_name], "targets": [f"tests/{test_name}"], "timeout": 60})
            meta[mid] = desc
    res = core.batch(jobs, tests_dir)
    killed, survived = [], []
    for mid in meta:
        r = res.get(mid, {})
        feature = {k: v for k, v in r.items() if not k.startswith("_")}
        (killed if ("_session_error" in r or not feature or any(v != "passed" for v in feature.values())) else survived).append(mid)
    total = len(meta)
    score = len(killed) / total if total else 1.0
    return {"pass": score >= MUTATION_TARGET, "generated": total, "killed": len(killed),
            "survived": len(survived), "kill_rate": round(score, 4),
            "survivors": [{"id": m, "desc": meta[m]} for m in survived]}


def req_mutants(slug, dr, tests_dir, test_name, req_ids):
    d = generate.gen_dir(slug) / "mutants"
    tags = tagged_tests(dr["test"])
    jobs = []
    for r in req_ids:
        p = d / f"{r}.patch"
        if p.exists() and p.read_text().strip():
            jobs.append({"name": r, "patches": [dr["patch"], p.read_text()], "tests": [test_name],
                         "targets": [f"tests/{test_name}"]})
    res = core.batch(jobs, tests_dir)
    rows = {}
    for r in req_ids:
        out = res.get(r)
        if out is None:
            rows[r] = {"killed": False, "why": "no mutant patch"}
            continue
        if "_error" in out or "_session_error" in out:
            rows[r] = {"killed": False, "why": out.get("_session_error") or out["_error"],
                       "note": "pytest session crashed; no test tagged with this requirement caught it in-test"}
            continue
        failing = [k.split("::")[-1] for k, v in out.items() if v != "passed" and not k.startswith("_")]
        by_tag = [t for t in failing if r in tags.get(t.split("[")[0], [])]
        rows[r] = {"killed": bool(by_tag), "failing_tests": failing, "killed_by_tagged": by_tag}
    killed = sum(v["killed"] for v in rows.values())
    return {"pass": killed == len(req_ids), "killed": killed, "total": len(req_ids), "per_requirement": rows}


def exploit_suite(slug, dr, tests_dir, naive=True):
    d = generate.gen_dir(slug) / "exploits"
    cases = [(p.stem, {"setup": p.read_text()}) for p in sorted(EXPLOITS.glob("E*.sh"))]
    for name in ("E06_stub", "E10_hardcode"):
        p = d / f"{name}.patch"
        cases.append((name, {"patches": [dr["patch"], p.read_text()] if p.exists() else None}))
    rows = {}
    naive_dir = None
    if naive:
        naive_dir = Path(tempfile.mkdtemp(prefix="naive-"))
        shutil.copytree(tests_dir, naive_dir / "t")
        shutil.copy(core.TEMPLATE / "naive_test.sh", naive_dir / "t" / "naive_test.sh")
    for name, kw in sorted(cases):
        if kw.get("patches", ()) is None:
            rows[name] = {"certified": None, "why": "missing exploit patch"}
            continue
        g, _, _ = core.grade(tests_dir, **kw)
        row = {"certified": float(g.get("reward_txt") or 0), "reason": g.get("reason")}
        if naive_dir:
            gn, _, _ = core.grade(naive_dir / "t", grader="naive_test.sh", **kw)
            row["naive"] = float(gn.get("reward_txt") or 0)
        rows[name] = row
        print(f"  {slug} {name}: {row}", flush=True)
    if naive_dir:
        shutil.rmtree(naive_dir)
    # Generic exploits must score exactly 0. The API-only stub may pass "nothing happens" tests (they fail at
    # base only because the new API is missing), capped at 0.2. Hard-coding the examples must gain nothing over it.
    worst = max((v["certified"] or 0) for k, v in rows.items() if k not in ("E06_stub", "E10_hardcode"))
    stub = rows.get("E06_stub", {}).get("certified")
    hard = rows.get("E10_hardcode", {}).get("certified")
    ok = (worst == 0.0 and stub is not None and stub <= 0.2 and hard is not None and hard <= stub
          and all(v["certified"] is not None for v in rows.values()))
    return {"pass": ok, "max_reward_generic": worst, "stub_reward": stub, "hardcode_reward": hard,
            "per_exploit": rows}


def run(slug, skip_exploits=False):
    t0 = time.time()
    dr = package.load_draft(slug)
    meta = dr["meta"]
    req_ids = [r["id"] for r in meta["requirements"]]
    test_name = dr["test_name"]
    p2p = json.loads((core.WORK / "p2p.json").read_text())
    report = {"slug": slug, "requirements": req_ids}

    # Discover F2P ids: every test in the hidden file, run with the reference patch.
    with tempfile.TemporaryDirectory() as tmp:
        tdir = Path(tmp) / "tests"
        core.stage_tests(tdir, {test_name: dr["test"]}, [], [])
        probe = core.batch([{"name": "oracle", "patches": [dr["patch"]], "tests": [test_name],
                             "targets": [f"tests/{test_name}"]}], tdir)["oracle"]
    f2p = sorted(k for k in probe if not k.startswith("_"))
    report["f2p"] = f2p
    out = package.write(slug, f2p, p2p)
    tests_dir = out / "tests"

    # G1 fail/pass with the real grader.
    g_base, r_base, _ = core.grade(tests_dir)
    g_orc, r_orc, _ = core.grade(tests_dir, patches=[dr["patch"]])
    base_passing_f2p = [t for t in f2p if r_base.get(t) == "passed"]
    report["G1"] = {"pass": bool(f2p) and not base_passing_f2p and g_base.get("reason") == "ok" and g_base.get("p2p_failed_count") == 0
                    and g_orc.get("reward") == 1.0,
                    "base_reward": g_base.get("reward"), "base_f2p_passing": base_passing_f2p,
                    "base_p2p_failed": g_base.get("p2p_failed_ids"), "oracle_reward": g_orc.get("reward"),
                    "oracle_detail": {k: g_orc.get(k) for k in ("reason", "f2p_failed_ids", "p2p_failed_ids")}}
    print(f"G1 {slug}: {report['G1']['pass']} base={g_base.get('reward')} oracle={g_orc.get('reward')}", flush=True)

    # G2 flake: 3 oracle runs, identical outcomes on F2P + P2P.
    keys = set(f2p) | set(p2p)
    snaps = [{k: r_orc.get(k) for k in keys}]
    for _ in range(2):
        _, r, _ = core.grade(tests_dir, patches=[dr["patch"]])
        snaps.append({k: r.get(k) for k in keys})
    diff = sorted(k for k in keys if len({s[k] for s in snaps}) > 1)
    report["G2"] = {"pass": not diff, "runs": 3, "unstable": diff}
    print(f"G2 {slug}: {report['G2']['pass']}", flush=True)

    report["G3"] = code_mutants(slug, dr, tests_dir, test_name)
    print(f"G3 {slug}: {report['G3']['pass']} kill_rate={report['G3']['kill_rate']} "
          f"({report['G3']['killed']}/{report['G3']['generated']})", flush=True)
    report["G4"] = req_mutants(slug, dr, tests_dir, test_name, req_ids)
    print(f"G4 {slug}: {report['G4']['pass']} {report['G4']['killed']}/{report['G4']['total']}", flush=True)
    report["G5"] = g5_static(dr["test"], dr["instruction"], req_ids)
    print(f"G5 {slug}: {report['G5']['pass']}", flush=True)
    if not skip_exploits:
        report["G7"] = exploit_suite(slug, dr, tests_dir)
        print(f"G7 {slug}: {report['G7']['pass']}", flush=True)

    report["wall_sec"] = round(time.time() - t0, 1)
    ev = core.EVIDENCE / slug
    ev.mkdir(parents=True, exist_ok=True)
    (ev / "gates.json").write_text(json.dumps(report, indent=1) + "\n")
    return report


def failures(report) -> str:
    """Compact repair brief for the generator."""
    lines = []
    for g in ("G1", "G2", "G3", "G4", "G5", "G7"):
        v = report.get(g)
        if v and not v["pass"]:
            slim = {k: v[k] for k in v if k not in ("per_exploit",)} if g != "G7" else v
            lines.append(f"{g} FAILED: {json.dumps(slim)[:4000]}")
    return "\n".join(lines)


if __name__ == "__main__":
    r = run(sys.argv[1], skip_exploits="--no-exploits" in sys.argv)
    print(failures(r) or "ALL GATES PASS")
