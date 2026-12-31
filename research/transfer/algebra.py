"""Closed, typed expression trees. No dynamic evaluation or catalogue-specific branches."""
from fractions import Fraction
from datetime import date, datetime
from calendar import monthrange


def check(ok, message):
    if not ok:
        raise ValueError(message)


def number(v):
    check(type(v) in (int, str, float, Fraction), "expected a number")
    return Fraction(str(v))


def canonical_number(v):
    if isinstance(v, Fraction):
        return v.numerator if v.denominator == 1 else str(v)
    return v


def tri_and(values):
    return False if False in values else None if None in values else True


def tri_or(values):
    return True if True in values else None if None in values else False


# Operator -> permitted signatures. U is the *same* unit on both sides.
# Numeric values and time stamps cannot be used as truth values.
OPS = {
    "difference": ("U U", "U"), "percent": ("U U", "%"), "share": ("U U", "%"),
    "coverage": ("U U/day", "day"), "ratio": ("U U", "ratio"), "subset": ("U U", "%"), "points": ("% %", "pp"),
    "above": ("U U", "bool"), "below": ("U U", "bool"),
    "at_least": ("U U", "bool"), "positive": ("U", "bool"),
    "negative": ("U", "bool"), "abs": ("U", "U"),
    "same": ("T T", "bool"), "before": ("instant instant", "bool"),
    "not": ("bool", "bool"), "and": ("bool+", "bool"), "or": ("bool+", "bool"),
    "overlap": ("instant instant instant instant", "bool")
}


def infer(node, inputs):
    if isinstance(node, str):
        check(node in inputs, ("unknown port", node))
        return inputs[node]
    check(isinstance(node, list) and node and node[0] in OPS, ("operation", node))
    op = node[0]
    args = [infer(child, inputs) for child in node[1:]]
    spec, ret = OPS[op]
    if spec == "bool+":
        check(len(args) >= 2 and set(args) == {"bool"}, node)
    else:
        expected = spec.split()
        check(len(args) == len(expected), ("arity", node))
        if "U" in expected:
            check(args[0] not in ("bool", "instant", "key"), ("number", node))
        for kind, actual in zip(expected, args):
            bound = {"U": args[0], "T": args[0], "U/day": args[0] + "/day"}.get(kind, kind)
            check(bound == actual, ("units", node, bound, actual))
    return args[0] if ret == "U" else ret


def validate(program):
    for name, tree in program["out"].items():
        check(infer(tree, program["in"]) == program["types"][name], ("output", name))
    check(program["types"].keys() == program["out"].keys(), "output names")
    for group in ("nonnegative", "maximum", "constants", "parts"):
        check(set(program.get(group, ())) <= program["in"].keys(), ("unknown port", group))
    check(bool(program["out"]) and all(isinstance(unit, str) and unit.strip() for unit in program["in"].values()),
          "empty output or untyped parameter")


def utc(t):
    check(isinstance(t, str) and len(t) == 20 and t.endswith("Z"), "UTC seconds")
    return datetime.strptime(t, "%Y-%m-%dT%H:%M:%SZ")


def evaluate(program, values):
    """Values are an explicit substitution for ONE template, never an observation in G."""
    validate(program)
    check(set(values) <= program["in"].keys(), ("unknown input", sorted(set(values) - program["in"].keys())))
    constants = program.get("constants", {})
    check(not set(constants).intersection(values), "override of source constant")
    values = dict(values, **constants)
    bound, variables = {}, {}
    for name, unit in program["in"].items():
        v = values.get(name)
        if v is None:
            bound[name] = None
        elif unit == "bool":
            check(type(v) is bool, name)
            bound[name] = v
        elif unit == "instant":
            bound[name] = utc(v)
        elif unit == "key":
            check(isinstance(v, str) and v.strip(), name)
            bound[name] = v
        else:
            check(isinstance(v, dict) and set(v) == {"unit", "n"}, ("quantity", name))
            actual = v["unit"]
            check(isinstance(actual, str) and actual.strip() and not actual.startswith("?") and
                  actual not in ("bool", "instant", "key"), name)
            if unit.startswith("?"):
                variable, _, suffix = unit.partition("/")
                suffix = "/" + suffix if suffix else ""
                check(actual.endswith(suffix) and len(actual) > len(suffix), name)
                unit = variables.setdefault(variable, actual[:len(actual)-len(suffix)]) + suffix
            check(unit == actual, ("unit", name, unit, actual))
            bound[name] = number(v["n"])
            if name in program.get("maximum", {}):
                check(bound[name] <= program["maximum"][name], ("above domain", name))
            if name in program.get("nonnegative", []):
                check(bound[name] >= 0, ("negative", name))

    def visit(node):
        if isinstance(node, str):
            return bound[node]
        op = node[0]
        a = [visit(n) for n in node[1:]]
        if op == "and":
            return tri_and(a)
        if op == "or":
            return tri_or(a)
        if None in a:
            return None
        x, y = a[0], a[1] if len(a) > 1 else None
        if op == "overlap":
            check(x < y and a[2] < a[3], "empty interval")
            return max(x, a[2]) < min(y, a[3])
        return {
            "difference": lambda: x - y, "points": lambda: x - y,
            "ratio": lambda: x / y if y > 0 else None,
            "subset": lambda: 100 * x / y if 0 <= x <= y and y > 0 else None,
            "share": lambda: 100 * x / y if y > 0 else None,
            "percent": lambda: 100 * (x - y) / y if y > 0 else None,
            "coverage": lambda: x / y if y > 0 else None,
            "above": lambda: x > y, "below": lambda: x < y,
            "at_least": lambda: x >= y, "same": lambda: x == y,
            "positive": lambda: x > 0, "negative": lambda: x < 0,
            "abs": lambda: abs(x), "before": lambda: x < y, "not": lambda: not x
        }[op]()

    return {k: canonical_number(visit(tree)) for k, tree in program["out"].items()}


def calendar_months(start, months):
    """Anniversary clipped to last day, an explicit scenario convention."""
    d = date.fromisoformat(start)
    check(type(months) is int and months >= 0, "calendar months")
    year, m = divmod(d.year * 12 + d.month - 1 + months, 12)
    return d.replace(year=year, month=m+1, day=min(d.day, monthrange(year, m+1)[1])).isoformat()


def address(template, binding):
    """Instantiate a quantity. A concept with a shared spelling alone is not a key."""
    required = {"owner", "unit", "time", "window", "base", "series_version", "scope", "measure"}
    check(set(binding) == required and all(isinstance(x, str) and x.strip() and
          not x.startswith("?") for x in binding.values()), "incomplete X")
    for field in ("measure", "scope", "unit", "window"):
        if not template[field].startswith("?"):
            check(binding[field] == template[field], ("wrong binding", field))
    # The framed identity includes the benchmark kind and source units as well.
    frame = tuple(sorted((k, v) for k, v in template.items() if k != "rule"))
    return tuple(binding[k] for k in sorted(required)) + (frame,)
