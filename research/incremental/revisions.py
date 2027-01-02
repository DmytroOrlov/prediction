"""Compile narrow semantic corrections. Historical rows and their original grades stay intact."""
from copy import deepcopy

from research.transfer.algebra import check, validate
from research.transfer.reader import one


def points(tree):
    if isinstance(tree, str):
        return tree
    op, *args = tree
    if op == "difference" and set(args) == {"base", "now"}:
        return ["points", *args]
    return [op, *map(points, args)]


def corrections(rows):
    """Classify on meaning, source direction, interfaces and unit, never an old identifier."""
    for subject in sorted(k for k in rows if k.startswith("E/")):
        row = rows[subject]
        meaning, slots = row["p"], row["roles"]
        terms = meaning["definition"].casefold()
        roles, revised, connection = {"subject": [subject]}, {}, {}

        def original(name):
            key = "test/" + subject + "/" + name
            check(one(rows[key], "subject") == subject, ("program origin", key))
            roles[name] = [key]
            return rows[key]["p"]

        if meaning["kind"] == "condition" and row["raw"]["Direction"] == "HIGH_STATE" and terms.startswith("низк"):
            rule = "ambiguous_threshold/1"
            level = original("level")
            # Only the low-raw reading can be evaluated. No transform to a scarcity index is supplied.
            revised["level"] = dict(level, **{
                "in": dict(level["in"], resolved="bool"), "constants": {"resolved": None},
                "out": {"test": "resolved", "low_raw": ["below", "level", "threshold"]},
                "types": {"test": "bool", "low_raw": "bool"}, "rule": rule})
        elif "quantity.subset" in slots and "quantity.measure" in slots:
            template = one(row, "quantity.measure")
            unit = rows[template]["p"]["unit"]
            if unit == "отношение" and " к " in terms:
                rule = "ratio_not_subset/1"
                old = original("share")
                revised["share"] = dict(old, rule=rule, parts={},
                    out={"ratio": ["ratio", "part", "total"], "percentage": ["share", "part", "total"]},
                    types={"ratio": "ratio", "percentage": "%"})
            elif unit == "pp":
                rule = "percent_levels_point_change/1"
                share = original("share")
                check(share["types"]["percentage"] == "%", ("level unit", subject))
                for name in ("change", "anomaly"):
                    program = deepcopy(original(name))
                    check(program["in"]["base"] == program["in"]["now"] == "pp", "point interface")
                    program["in"].update(base="%", now="%")
                    program["out"] = {k: points(v) for k, v in program["out"].items()}
                    program.update(parts={}, rule=rule)
                    revised[name] = program
                revised["change"]["out"]["relative"] = ["percent", "now", "base"]
                revised["change"]["types"]["relative"] = "%"
                # A non-positive directed deviation cannot exceed any admissible
                # (non-negative) percentile, even when its exact value is absent.
                tail = revised["anomaly"]["out"]
                for port in ("tail", "candidate"):
                    tail[port] = ["and", ["positive", tail["signed_magnitude"]], tail[port]]
                connection = dict(source="share", field="percentage", unit="%", reading="subset",
                                  targets=["change", "anomaly"], ports=["base", "now"])
            else:
                continue
        else:
            continue
        for spec in revised.values():
            validate(spec)
        yield "revision/" + subject, dict(op="revision", roles=roles, p=dict(
            origin="X009", rule=rule, replace=revised, connect=connection, permission="substitution_only"))
