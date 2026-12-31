"""Educational test inputs for every saved program. No source IDs, fixtures or original tables."""
from collections import Counter
from .algebra import check
from .dynamics import qty
from .reader import one

T0, T1, T2, T3 = ["2024-01-0%dT00:00:00Z" % x for x in range(1, 5)]


def wire(program, values):
    result = {}
    for name, v in values.items():
        unit = program["in"][name]
        if unit.startswith("?"):
            unit = "trial" + ("/day" if unit.endswith("/day") else "")
        result[name] = v if unit in ("bool", "key", "instant") else qty(v, unit)
    return result


def simple_case(tree, value):
    """Two witnesses for purely propositional and binary guard forms."""
    if isinstance(tree, str):
        return {tree: value}
    op, terms = tree[0], tree[1:]
    if op in ("and", "or"):
        result = {}
        for expr in terms:
            result.update(simple_case(expr, value))
        return result
    if op == "not":
        return simple_case(terms[0], not value)
    a, b = terms
    if op == "same":
        return {a: "scope", b: "scope" if value else "other"}
    if op == "before":
        return {a: T0 if value else T1, b: T1}
    check(op in ("above", "at_least", "below"), tree)
    return {a: 1 if value == (op == "below") else 3, b: 2}


def fixture(p, r, yes):
    """Data, not executable formulae. Positives and negatives depend on the original direction."""
    tag = p["rule"].split("/")[0]
    raw = r["raw"]
    sign = raw.get("Direction")
    unit_cases = {}
    if tag in ("change", "deviation", "relative", "percentage_points", "directional_tail", "vintage_deviation"):
        down = sign == "DOWN"
        downwards = sign == "CONDITIONAL" and yes
        now = (90 if down or downwards else 110) if yes else 100
        data = dict(base=100, now=now, threshold=5, cutoff_pct=5, cutoff_pp=5, minimum=10,
                    p95_magnitude=5, baseline_known=T0 if yes else T1, release=T1, new_episode=True,
                    uses_forecast=True, forecast_available=True, uses_past_norm=False,
                    correct_vintages=True, previous_directed_deviation=5, reentry_valid=True,
                    window_valid=True, horizon="h", previous_horizon="h", period="p", previous_period="p")
        return {k: data[k] for k in p["in"]}
    if tag == "rate_surprise":
        change = 25 if "повышение" in raw["Metric_or_Event"].casefold() else -25
        return dict(before=100, after=100+change, expected_change=0 if yes else change)
    if tag == "surprise":
        return dict(actual=(3 if "выше" in raw["Metric_or_Event"].casefold() else 1) if yes else 2, expected=2)
    if tag == "auction":
        return dict(demand=(3 if "сильный" in raw["Metric_or_Event"].casefold() else 1) if yes else 2, threshold=2)
    if tag == "forecast_revision":
        return dict(now=(3 if "усиливается" in raw["Metric_or_Event"].casefold() else 1) if yes else 2,
                    prior=2, prior_period="p", period="p", prior_issued=T0, issued=T1)
    if tag == "alternative_capacity":
        return {k: (10 if k == "adjusted" else (10 if yes else 11) if k == "request" else True)
                for k in p["in"]}
    if tag == "joint_failure":
        return dict(dict.fromkeys(p["in"], True), a_start=T0, a_end=T2, b_start=T1 if yes else T2, b_end=T3)
    if tag == "pit":
        return dict(received=T0 if yes else T2, decision=T1, physical_start=T1)
    if tag == "disclosure":
        return dict(confirmed=True, first=True, scope_matches=True, published=T1, effective=T2, cutoff=T2 if yes else T0)
    if tag == "channel_quota":
        return dict(channel="x", reference_channel="x", code="c", reference_code="c",
                    share=20, historical=100, order=20 if yes else 21, exception=not yes)
    if tag == "transit":
        return dict(congestion=yes, previous=10, limit=9 if yes else 10)
    if tag == "capacity_shortage":
        return dict(capacity=9 if yes else 10, previous=10, demand=10, supply=9 if yes else 10)
    if tag == "critical_drop":
        return dict(now=1 if yes else 2, previous=2, critical=2)
    if tag == "overlap":
        return dict(a0=T0, a1=T2, b0=T1 if yes else T2, b1=T3)
    if tag == "inspection_then_permit":
        return dict(scheduled=True, inspected=T0, reviewed=T1, granted=T2 if yes else T1,
                    jcc=True, turkish_waters=True)
    if tag == "annual_share":
        return dict(eligible=80 if yes else 79, additional=True, after_six_years=True, auditable=True)
    if tag == "transfer":
        return dict(held=3, remaining=2, released=2 if yes else 3)
    if tag == "slot_access":
        return dict(booking=True, compatible=True, ordinary=True, free=6, requested=6 if yes else 7)
    if tag == "subset_share":
        return dict(part=2 if yes else 5, total=4)
    if tag == "days":
        return dict(stock=8, use=4 if yes else 0)
    if tag == "ratio":
        return dict(a=2, b=4 if yes else 0)
    if tag == "gap":
        return dict(a=2, b=4 if yes else 1)
    if tag == "multiple":
        return dict(price=4, eps=2 if yes else -1)
    for term in p["out"].values():
        unit_cases.update(simple_case(term, yes))
    return unit_cases


def expected_numeric(p, vals):
    """Small exact boundary cases, independent of the expression tree."""
    tag = p["rule"].split("/")[0]
    if tag in ("deviation", "change"):
        return {"delta": vals["now"] - vals["base"]}
    if tag in ("directional_tail", "vintage_deviation"):
        return {"signed_magnitude": abs(vals["now"] - 100)}
    if tag == "percentage_points":
        return {"points": vals["now"] - 100}
    if tag == "relative":
        return {"percent_change": vals["now"] - 100}
    if tag == "subset_share":
        return {"percentage": 50 if vals["part"] == 2 else None}
    if tag == "days":
        return {"days": 2 if vals["use"] else None}
    if tag == "ratio":
        return {"ratio": "1/2" if vals["b"] else None, "percentage": 50 if vals["b"] else None}
    if tag == "gap":
        return dict(first_minus_second=-2, unsigned=2) if vals["b"] == 4 else dict(first_minus_second=1, unsigned=1)
    if tag == "multiple":
        return {"multiple": 2 if vals["eps"] == 2 else None}
    if tag == "rate_surprise":
        delta = vals["after"] - 100
        return dict(actual=delta, surprise=delta - vals["expected_change"])
    if tag == "surprise":
        return {"surprise": vals["actual"] - 2}
    if tag == "transfer":
        return {"left": 3 - vals["released"]}
    return {}


def exercise(g, emit):
    """Test every output for true/false/unknown or a numerical value/boundary and missing input."""
    checks, per_rule = Counter(), Counter()
    for k, r in g.rows.items():
        if r["op"] != "bind":
            continue
        p = r["p"]
        tag = p["rule"].split("/")[0]
        origin = g.rows[one(r, "subject")]
        missing = g.test(k, {})
        check(all(v is None for v in missing.values()), (k, missing))
        per_rule[p["rule"]] += 1
        checks["outputs"] += len(missing)
        checks["unknown"] += len(missing)
        probes = []
        for yes in (True, False):
            trial = fixture(p, origin, yes)
            sample = wire(p, trial)
            output = g.test(k, sample)
            probes.append(dict(values=sample, answer=output))
            expected = expected_numeric(p, trial)
            for name, unit in p["types"].items():
                if unit == "bool":
                    expected[name] = not yes if name == "nowcast_only" else yes
                    check(output[name] is expected[name], (k, name, trial, output, expected))
                    checks["true" if output[name] else "false"] += 1
                else:
                    check(name in expected and expected[name] == output[name], (k, name, expected, output))
                    checks["numeric_or_boundary"] += 1
        contrast = {}
        if tag == "readings":
            contrast = dict(left=True, right=False)
        elif tag == "capacity_shortage":
            contrast = dict(previous=100, capacity=90, demand=80, supply=90)
        elif tag == "transit":
            contrast = dict(congestion=False, previous=7, limit=6)
        elif tag == "critical_drop":
            contrast = dict(now=5, critical=3, previous=6)
        elif tag == "change" and origin["raw"].get("Direction") == "CONDITIONAL":
            contrast = dict(now=110, base=100, threshold=5)
        if contrast:
            sample = wire(p, contrast)
            response = g.test(k, sample)
            if tag != "change":
                check({False, True} <= set(response.values()), ("contrast", k))
            else:
                check(response["delta"] > 0 and probes[0]["answer"]["delta"] < 0, ("sign", k))
            probes.append(dict(values=sample, answer=response))
            checks["contrasts"] += 1
        emit(dict(address=k, source=one(r, "subject"), rule=p["rule"], status="учебное",
                  unbound=missing, substitutions=probes))
        if tag in ("relative", "directional_tail", "change", "deviation", "percentage_points", "high",
                   "vintage_deviation"):
            trial = fixture(p, origin, True)
            if tag == "vintage_deviation":
                for change, expected in [({"threshold": 10}, False), ({"previous_period": "other"}, False),
                                         ({"correct_vintages": False}, False), ({"baseline_known": T2}, False),
                                         ({"baseline_known": T1}, False)]:
                    check(g.test(k, wire(p, dict(trial, **change)))["candidate"] is expected, (k, change))
                del trial["threshold"]
                check(g.test(k, wire(p, trial))["candidate"] is None, ("unknown cutoff", k))
                checks["anomaly_boundaries"] += 1
                checks["vintage_only"] += 1
            elif tag == "directional_tail":
                trial["p95_magnitude"] = 10
                check(g.test(k, wire(p, trial))["candidate"] is False, ("on tail", k))
                trial.update(p95_magnitude=5, minimum=11)
                check(g.test(k, wire(p, trial))["candidate"] is False, ("minimum", k))
                trial.update(minimum=10, baseline_known=T2)
                check(g.test(k, wire(p, trial))["candidate"] is False, ("future", k))
                trial = fixture(p, origin, True)
                if "uses_forecast" in trial:
                    trial.update(uses_forecast=False, uses_past_norm=True)
                else:
                    trial["previous_horizon"] = "other"
                check(g.test(k, wire(p, trial))["eligible_base"] is False, ("basis", k))
                checks["anomaly_boundaries"] += 1
            elif tag == "relative":
                trial.update(base=0)
                check(g.test(k, wire(p, trial)) == {"percent_change": None, "test": None}, ("base=0", k))
                del trial["base"]
                check(g.test(k, wire(p, trial)) == {"percent_change": None, "test": None}, ("base=?", k))
                checks["relative_base"] += 1
            else:
                cutoff = "cutoff_pp" if tag == "percentage_points" else "threshold"
                trial[cutoff] = trial["level"] if tag == "high" else 10
                check(g.test(k, wire(p, trial))["test"] is False, ("threshold", k))
                del trial[cutoff]
                check(g.test(k, wire(p, trial))["test"] is None, ("missing threshold", k))
                checks["strict_boundaries"] += 1
    check(checks["true"] == checks["false"] and
          checks["true"] * 2 + checks["numeric_or_boundary"] == checks["outputs"] * 2, checks)
    return dict(programs=sum(per_rule.values()), rules=per_rule, checks=checks, status="учебное")
