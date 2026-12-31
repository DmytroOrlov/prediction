"""Closed numeric subset of the existing R31 contracts. No eval or network I/O."""
import ast
from operator import add, sub, mul, truediv, pow as power, neg
from .algebra import number, check

OPERATIONS = {ast.Add: "+", ast.Sub: "-", ast.Mult: "*", ast.Div: "/", ast.Pow: "**"}


def parse(text, names):
    def tree(n):
        if isinstance(n, ast.Constant) and type(n.value) in (int, float):
            return ["constant", str(n.value)]
        if isinstance(n, ast.Name) and n.id in names:
            return ["input", n.id]
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.USub):
            return ["neg", tree(n.operand)]
        if isinstance(n, ast.BinOp) and type(n.op) in OPERATIONS:
            return [OPERATIONS[type(n.op)], tree(n.left), tree(n.right)]
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in ("min", "max"):
            check(not n.keywords and len(n.args) >= 2, "invalid min/max")
            return [n.func.id] + [tree(a) for a in n.args]
        raise ValueError("unsupported arithmetic")
    return tree(ast.parse(text, mode="eval").body)


def compile_rule(r):
    check(r["production_execution"] == "BLOCK_PENDING_TEST" and r["scope_validation"] == "PENDING",
          r["rule_id"])
    if r["kind"] == "DEFERRED":
        return None
    return dict(expr=parse(r["expression"], r["inputs"]),
                guards=[parse(x, r["inputs"]) for x in r["guards"]], inputs=r["inputs"],
                output=r["output_unit"], nonnegative=r["nonnegative_output"], rule="R31-tree/1")


def arithmetic(spec, values, *, educational=False, comparable=False):
    check(educational is True and comparable is True, "explicit educational scope only")
    check(spec is not None and values.keys() == spec["inputs"].keys(), "deferred or wrong inputs")
    args = {}
    for k, unit in spec["inputs"].items():
        v = values[k]
        check(isinstance(v, dict) and v.get("unit") == unit, ("unit", k))
        x = number(v["n"])
        if unit == "fraction":
            check(0 <= x <= 1, "fraction")
        if unit == "side":
            check(x in (-1, 1), "direction")
        if unit.startswith("positive_"):
            check(x > 0, "denominator")
        if unit in ("count", "signed_count"):
            check(x.denominator == 1, "integer required")
        if unit not in ("rate", "side") and not unit.startswith("signed_"):
            check(x >= 0, "negative quantity")
        args[k] = x

    def visit(node):
        op = node[0]
        if op == "input":
            return args[node[1]]
        if op == "constant":
            return number(node[1])
        vals = [visit(arg) for arg in node[1:]]
        if op == "**":
            check(vals[1].denominator == 1 and abs(vals[1]) <= 10, "exponent")
            vals[1] = int(vals[1])
        if op == "/":
            check(vals[1] != 0, "division by zero")
        return {"+": add, "-": sub, "*": mul, "/": truediv, "**": power,
                "min": min, "max": max, "neg": neg}[op](*vals)
    check(all(visit(g) >= 0 for g in spec["guards"]), "joint domain")
    result = visit(spec["expr"])
    check(not spec["nonnegative"] or result >= 0, "negative output")
    return result
