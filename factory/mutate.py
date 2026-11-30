"""G3: diff-scoped code mutants. Only nodes on lines the reference patch adds are mutated (stdlib ast)."""

import ast
import re

CMP_FLIP = {ast.Eq: ast.NotEq, ast.NotEq: ast.Eq, ast.Lt: ast.GtE, ast.GtE: ast.Lt, ast.Gt: ast.LtE,
            ast.LtE: ast.Gt, ast.In: ast.NotIn, ast.NotIn: ast.In, ast.Is: ast.IsNot, ast.IsNot: ast.Is}


def added_lines(patch: str) -> dict:
    """{path: set(post-image line numbers added)} from a unified diff."""
    out, path, n = {}, None, 0
    for line in patch.splitlines():
        if line.startswith("+++ "):
            path = line[6:] if line.startswith("+++ b/") else None
            if path:
                out.setdefault(path, set())
        elif line.startswith("@@"):
            n = int(re.match(r"@@ -\S+ \+(\d+)", line).group(1))
        elif path and not line.startswith("---"):
            if line.startswith("+"):
                out[path].add(n)
                n += 1
            elif not line.startswith("-"):
                n += 1
    return {p: s for p, s in out.items() if s and p.endswith(".py")}


def _docstrings(tree):
    ids = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
                ids.add(id(first.value))
                ids.add(id(first))
    return ids


def _ops(node, skip):
    if id(node) in skip:
        return []
    if isinstance(node, ast.Compare):
        return [("cmp", i) for i, op in enumerate(node.ops) if type(op) in CMP_FLIP]
    if isinstance(node, ast.BoolOp):
        return [("boolop", None)]
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
        return [("drop_not", None)]
    if isinstance(node, ast.Constant):
        v = node.value
        if isinstance(v, bool):
            return [("bool", None)]
        if isinstance(v, (int, float)):
            return [("num", None)]
        if isinstance(v, str) and v:
            return [("str", None)]
    if isinstance(node, ast.Return) and node.value is not None:
        return [("ret_none", None)]
    if isinstance(node, ast.If):
        return [("neg_if", None)]
    if isinstance(node, (ast.Expr, ast.Assign, ast.AugAssign, ast.AnnAssign, ast.Raise, ast.Return)):
        return [("del_stmt", None)]
    return []


def _apply(tree, target, kind, arg):
    if kind == "cmp":
        target.ops[arg] = CMP_FLIP[type(target.ops[arg])]()
    elif kind == "boolop":
        target.op = ast.Or() if isinstance(target.op, ast.And) else ast.And()
    elif kind == "drop_not":
        return target.operand
    elif kind == "bool":
        target.value = not target.value
    elif kind == "num":
        target.value = target.value + 1
    elif kind == "str":
        target.value = ""
    elif kind == "ret_none":
        target.value = ast.Constant(None)
    elif kind == "neg_if":
        target.test = ast.UnaryOp(ast.Not(), target.test)
    elif kind == "del_stmt":
        return ast.Pass()
    return target


def _replace(tree, target, new):
    for parent in ast.walk(tree):
        for field, value in ast.iter_fields(parent):
            if isinstance(value, list):
                for i, v in enumerate(value):
                    if v is target:
                        value[i] = new
                        return
            elif value is target:
                setattr(parent, field, new)
                return


def mutants(path: str, source: str, lines: set):
    """Yield (mutant_id, description, mutated_source) for every operator on an added line."""
    tree = ast.parse(source)
    skip = _docstrings(tree)
    cands = []
    for i, node in enumerate(ast.walk(tree)):
        if getattr(node, "lineno", None) in lines:
            cands += [(i, node.lineno, type(node).__name__, k, a) for k, a in _ops(node, skip)]
    base = ast.unparse(tree)
    for i, lineno, nodetype, kind, arg in cands:
        t = ast.parse(source)
        target = list(ast.walk(t))[i]
        new = _apply(t, target, kind, arg)
        if new is not target:
            _replace(t, target, new)
        try:
            src = ast.unparse(ast.fix_missing_locations(t))
            compile(src, path, "exec")
        except (SyntaxError, ValueError, TypeError):
            continue
        if src != base:
            yield f"{path}:{lineno}:{kind}{'' if arg is None else arg}:{i}", f"{kind} on {nodetype} at line {lineno}", src


if __name__ == "__main__":
    src = "def f(x):\n    if x > 1 and x != 3:\n        return 'big'\n    return None\n"
    ms = list(mutants("m.py", src, {2, 3}))
    kinds = {m[0].split(":")[2] for m in ms}
    assert {"cmp0", "boolop", "neg_if", "str", "ret_none", "num"} <= kinds, kinds
    assert added_lines("+++ b/src/a.py\n@@ -1,2 +1,3 @@\n x\n+y\n z\n") == {"src/a.py": {2}}
    print(f"ok: {len(ms)} mutants")
