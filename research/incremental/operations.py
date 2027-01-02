"""Elementary mechanisms. Values are exact, unknown is None. Units are checked before use."""
from collections import Counter
from fractions import Fraction

from research.transfer.algebra import check, tri_or
from .contracts import capacity


def dimension(unit):
    """Small multiplicative vocabulary. Dimensions do not license semantic joins."""
    check(unit not in ("bool", "%", "pp"), ("non-multiplicative unit", unit))
    numerator, *denominator = unit.split("/")
    counts = Counter(numerator.split("*"))
    for part in denominator:
        counts.subtract(part.split("*"))
    return {k: v for k, v in counts.items() if v and k not in ("1", "ratio")}


# Repeated letters require the same numeric unit. Special mechanisms have named roles.
SIGNATURES = {
    "sum": ("U U", "U"), "difference": ("U U", "U"), "gap": ("U U", "U"),
    "minimum": ("U U", "U"), "less": ("U U", "bool"), "enough": ("U U", "bool"),
    "choose": ("bool T T", "T"), "when": ("bool T", "T"), "allow": ("bool U", "U"),
    "not": ("bool", "bool"), "or": ("bool bool", "bool"),
    "capacity": ("U U U", "U"),
    "pool": ("U U U bool", "U U"),
}
NAMED = {
    "pool": (("budget", "a", "b", "first"), ("a", "b")),
    "capacity": (("limit", "held", "free"), ("result",)),
}


def check_units(op, inputs, outputs, params):
    check(not params, ("unexpected parameter", op))
    if op in ("product", "divide"):
        check(list(inputs) == ["0", "1"] and list(outputs) == ["result"], ("ports", op))
        a, b = inputs.values()
        left, right = (a, outputs["result"]) if op == "product" else (outputs["result"], a)
        check(product_units(left, b) == dimension(right), ("units", a, b, outputs))
        return
    check(op in SIGNATURES, ("unsupported operation", op))
    left, right = (s.split() for s in SIGNATURES[op])
    names = NAMED.get(op, (tuple(str(i) for i in range(len(left))), ("result",)))
    check(tuple(inputs) == names[0] and tuple(outputs) == names[1], ("roles", op, inputs, outputs))
    symbols = {}
    for kind, unit in zip(left + right, [*inputs.values(), *outputs.values()]):
        if kind in ("U", "T"):
            check((kind != "U" or unit != "bool") and symbols.setdefault(kind, unit) == unit,
                  ("unit mismatch", op, inputs, outputs))
        else:
            check(kind == unit, ("unit", op, unit))


def product_units(a, b):
    counts = Counter(dimension(a))
    counts.update(dimension(b))
    return {k: v for k, v in counts.items() if v}


def allocate(budget, a, b, first):
    """One issuing point. All possible priorities must agree to give a definite answer."""
    if None in (budget, a, b):
        return {"a": None, "b": None}
    check(min(budget, a, b) >= 0, "negative request or pool")
    if first is None:
        lower = allocate(budget, a, b, False)
        upper = allocate(budget, a, b, True)
        return {k: v if v == upper[k] else None for k, v in lower.items()}
    if first:
        issued_a = min(a, budget)
        issued_b = min(b, budget - issued_a)
    else:
        issued_b = min(b, budget)
        issued_a = min(a, budget - issued_b)
    check(issued_a + issued_b <= budget, "over-issued")
    return {"a": issued_a, "b": issued_b}


def operate(op, inputs, params):
    if op == "pool":
        return allocate(**inputs)
    if op == "capacity":
        return {"result": capacity(**inputs)}
    args = list(inputs.values())
    if op == "choose":
        condition, a, b = args
        result = a if condition is True or a == b else b if condition is False else None
    elif op in ("when", "allow"):
        condition, value = args
        result = value if condition is True else Fraction(0) if op == "allow" and condition is False else None
    elif op == "or":
        result = tri_or(args)
    elif None in args:
        result = None
    elif op == "not":
        result = not args[0]
    else:
        a, b = args
        result = {
            "sum": lambda: a + b, "difference": lambda: a - b, "product": lambda: a * b,
            "divide": lambda: a / b if b > 0 else None,
            "gap": lambda: max(Fraction(0), a - b), "minimum": lambda: min(a, b),
            "less": lambda: a < b, "enough": lambda: a >= b,
        }[op]()
    return {"result": result}
