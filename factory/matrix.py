"""G8 variation: apply solution i, run hidden tests of task j. Identity matrix = tasks are orthogonal.
Also reports Jaccard overlap of the functions each reference patch touches."""

import ast
import json
import sys

from . import core, generate, mutate, package


def touched_functions(slug, patch):
    repo = generate.gen_dir(slug) / "repo"
    names = set()
    for path, lines in mutate.added_lines(patch).items():
        tree = ast.parse((repo / path).read_text())
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                if lines & set(range(node.lineno, node.end_lineno + 1)):
                    names.add(f"{path}:{node.name}")
    return names


def run(slugs):
    drafts = {s: package.load_draft(s) for s in slugs}
    jobs = [{"name": f"{i}|{j}", "patches": [drafts[i]["patch"]], "tests": [drafts[j]["test_name"]],
             "targets": [f"tests/{drafts[j]['test_name']}"]} for i in slugs for j in slugs]
    extra = {d["test_name"]: d["test"] for d in drafts.values()}
    res = core.batch(jobs, core.TASKS / slugs[0] / "tests", extra_tests=extra)
    m = {}
    for i in slugs:
        for j in slugs:
            r = {k: v for k, v in res.get(f"{i}|{j}", {}).items() if not k.startswith("_")}
            m.setdefault(i, {})[j] = round(sum(v == "passed" for v in r.values()) / len(r), 3) if r else 0.0
    fn = {s: touched_functions(s, drafts[s]["patch"]) for s in slugs}
    # Leaf functions only: shared enclosing classes (e.g. Option) are expected and not a sign of overlap.
    leaf = {s: {f for f in v if not f.split(":")[1][0].isupper()} for s, v in fn.items()}
    jac = {i: {j: round(len(leaf[i] & leaf[j]) / len(leaf[i] | leaf[j]), 3) if leaf[i] | leaf[j] else 0.0
               for j in slugs} for i in slugs}
    off = [m[i][j] for i in slugs for j in slugs if i != j]
    report = {"pass": all(m[s][s] == 1.0 for s in slugs) and max(off, default=0) == 0.0,
              "matrix_rows_solution_cols_tests": m, "off_diagonal_max": max(off, default=0),
              "function_jaccard": jac, "touched": {s: sorted(v) for s, v in fn.items()}}
    (core.EVIDENCE / "matrix.json").write_text(json.dumps(report, indent=1) + "\n")
    return report


if __name__ == "__main__":
    slugs = sys.argv[1:] or sorted(p.name for p in core.TASKS.iterdir())
    r = run(slugs)
    print(json.dumps({k: r[k] for k in ("pass", "matrix_rows_solution_cols_tests", "off_diagonal_max")}, indent=1))
