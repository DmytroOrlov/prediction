"""Read-back tests on the actual compiled corpus. No converter functions are used."""
from collections import Counter
from copy import deepcopy
from fractions import Fraction
from .algebra import address, check, number, validate
from .dynamics import qty, first_miss_study, shipments, run_line, clean
from .reader import one

T0, T1, T2, T3 = ["2024-01-0%dT00:00:00Z" % x for x in range(1, 5)]


def invalid(fn, label):
    try:
        fn()
    except ValueError as exc:
        return str(exc)
    raise ValueError(("should reject", label))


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
    if tag in ("change", "deviation", "relative", "percentage_points", "directional_tail"):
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
    if tag == "directional_tail":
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
        if tag in ("relative", "directional_tail", "change", "deviation", "percentage_points", "high"):
            trial = fixture(p, origin, True)
            if tag == "directional_tail":
                trial["p95_magnitude"] = 10
                check(g.test(k, wire(p, trial))["candidate"] is False, ("on tail", k))
                trial.update(p95_magnitude=5, minimum=11)
                check(g.test(k, wire(p, trial))["candidate"] is False, ("minimum", k))
                trial.update(minimum=10, baseline_known=T2)
                check(g.test(k, wire(p, trial))["candidate"] is False, ("future", k))
                trial = fixture(p, origin, True)
                if "uses_forecast" in trial:
                    trial.update(uses_forecast=False, uses_past_norm=True)
                elif "previous_period" in trial:
                    trial["previous_period"] = "other"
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


def catalogue(g):
    """Regression of distinct questions, time, scope and units on the real anchors."""
    def test(name, **args):
        return g.test("test/E/" + name, args)

    def template(k):
        return one(g.rows["E/" + k], "quantity.measure")

    end, production = template("E2270"), template("E2271")
    check(end == template("E2272") and production == template("E2273") and
          len({end, production, template("E2274"), template("E6220")}) == 4, "X sharing")
    params = g.rows[end]["p"]
    binding = dict(owner="teaching/account", unit="day", measure=params["measure"], time=T0,
                   window="W", base="plan", series_version="1", scope=params["scope"])
    x = address(params, binding)
    for role, value in [("unit", "hour"), ("owner", "teaching/other"), ("time", T1),
                        ("window", "week"), ("base", "prior"), ("series_version", "2")]:
        check(address(params, {**binding, role: value}) != x, role)
    for role in ("scope", "measure"):
        invalid(lambda: address(params, {**binding, role: "different"}), role)
    invalid(lambda: address(params, dict(binding, owner="?unbound")), "template instance")
    check(set(g.slice().lookup("EIA")) == {"georef/EIA", "ref/EIA"}, "namesakes")
    signatures = {}
    for k, unit, high in (("E2270", "day", True), ("E2272", "day", False),
                          ("E2271", "product", False), ("E2273", "product", True)):
        signs = [test(k+"/change", now=qty(n, unit), base=qty(10, unit), threshold=qty(1, unit))["test"]
                 for n in (12, 10, 8)]
        check(signs == [high, False, not high], (k, signs))
        signatures[k] = signs
    xs = dict(previous=qty(100, "u"), capacity=qty(90, "u"), demand=qty(80, "u"), supply=qty(90, "u"))
    only_cut = test("E0651/contrast", **xs)
    xs.update(capacity=qty(100, "u"), demand=qty(110, "u"), supply=qty(100, "u"))
    only_short = test("E0651/contrast", **xs)
    check(only_cut == {"cut": True, "shortage": False} and only_short == {"cut": False, "shortage": True}
          and g.rows["E/E0651"]["p"]["loss"] == "slash", "E0651")
    stock = qty(200, "part")
    levels = [test("E6224/level", level=stock, threshold=qty(t, "part") if t is not None else None)["test"]
              for t in (None, 199, 200, 201)]
    check(levels == [None, True, False, False], "E6224 threshold")
    check(test("E6224/days", stock=stock, use=qty(100, "part/day")) == {"days": 2} and
          test("E6224/days", stock=stock, use=qty(0, "part/day")) == {"days": None}, "coverage")
    errors = {}
    for key, fn in (
            ("negative_use", lambda: test("E6224/days", stock=stock, use=qty(-1, "part/day"))),
            ("wrong_rate", lambda: test("E6224/days", stock=stock, use=qty(2, "kg/day"))),
            ("mixed_level", lambda: test("E6224/level", level=stock, threshold=qty(2, "day"))),
            ("wrong_port", lambda: test("E2270/change", earlier=qty(2, "day"))),
            ("bare_value", lambda: test("E2270/change", now=2)),
            ("unit_for_bp", lambda: test("E0001/rate", before=qty(2, "pp"))),
            ("flag_for_count", lambda: test("E2270/change", now=qty(True, "day"))),
            ("unit_parameter_not_bound", lambda: test("E2270/change", now=qty(1, "?u"))),
            ("no_quantity", lambda: test("E2270/change", now=qty(1, "bool")))):
        errors[key] = invalid(fn, key)
    bad = deepcopy(g.rows["test/E/E6224/level"]["p"])
    bad["in"]["threshold"] = "day"
    errors["bad_program"] = invalid(lambda: validate(bad), "mistyped predicate")
    for uid, basis in (("E0091", "expectation"), ("E0351", "seasonal_expectation"),
                       ("E0371", "availability_forecast"), ("E0051", "consensus")):
        row = g.rows["E/" + uid]
        forecast = g.rows[one(row, "quantity.forecast")]["p"]
        check(row["p"]["meaning"]["benchmark"] == forecast["benchmark"] == basis, uid)
    check("в реальном выражении" in g.rows[one(g.rows["E/E0091"], "quantity.actual")]["p"]["measure"],
          "real versus nominal")
    check(test("E0001/rate", before=qty(500, "bp"), after=qty(525, "bp")) ==
          dict(actual=25, surprise=None, test=None), "missing expectation")
    check(test("E0001/rate", before=qty(500, "bp"), after=qty(500, "bp"),
               expected_change=qty(-25, "bp")) == dict(actual=0, surprise=25, test=False), "no actual rise")
    pp = next(k for k, r in g.rows.items() if r["op"] == "bind" and
              r["p"]["rule"] == "percentage_points/1" and
              g.rows[one(r, "subject")]["p"]["direction"] == "UP")
    levels_pct = dict(now=qty(12, "%"), base=qty(10, "%"))
    check(g.test(pp, dict(levels_pct, cutoff_pp=qty(2, "pp"))) == {"points": 2, "test": False} and
          g.test(pp.replace("/points", "/relative"), dict(levels_pct, cutoff_pct=qty(2, "%"))) ==
          {"percent_change": 20, "test": True}, "points versus relative change")
    check(g.rows["E/E0751"]["p"]["meaning"]["action"] == "forecast" and
          g.rows["E/E0951"]["p"]["meaning"]["mode"] == "scenario", "pattern versus episode")
    role = {}
    for code, op, start, stop in [
            ("L00001", "cause", "E0001", "E1001"), ("L02002", "signal", "E2970", "E0001"),
            ("L10001", "conflict", "E0001", "E0002"), ("L07202", "signal", "E6220", "E0651"),
            ("L07208", "modify", "E6224", "E2271"), ("L01302", "cause", "E0651", "E2271"),
            ("L13375", "feedback", "E6221", "E0652"), ("L11109", "conflict", "E2271", "E2273"),
            ("L13503", "signal", "E12116", "E3169")]:
        r = role[code] = g.relation("L/" + code)
        check(r["op"] == op and r["endpoints"] == ["E/"+start, "E/"+stop] and not r["automatic"], code)
    check(role["L07208"]["target"] == ["L/L01302"] and role["L13503"]["timing"] == "FORWARD", "modifier")
    window = g.window("L/L01302", "2024-01-31")
    check(window == ["2024-02-29", "2024-07-31"], "calendar months")
    state = dict(high=True, valid_at_shock=True, applicable=True, observed=T0, shock=T1)
    eligible = [g.test("test/L/L07208/guard", dict(state, already_counted=x))["eligible_for_review"]
                for x in (False, True, None)]
    check(eligible == [True, False, None], "double use")
    return dict(status="учебное", rejection=errors, E0651=[only_cut, only_short], E6224=levels,
                opposite=signatures, percentage=pp, links=role, lag=window, modifier=eligible)


def periods(g):
    later = g.slice(on="2022-02-23")
    before = g.slice("2026-12-26T02:24:48Z", later.on)
    old = g.slice("2026-12-26T02:24:49Z", later.on)
    now = g.slice("2026-12-26T11:48:00Z", later.on)
    check(not before.query("B123") and "B/B123" in old.active and
          "object/TO-SPEC" in old.walk("object/TO-DOM") and "B/B123" not in now.active and
          "object/TO-SPEC" not in now.walk("object/TO-DOM"), "withdrawn")
    check(not old.query("TO-DOM") and not old.query("E0001") and not old.query("B143") and
          not old.query("doc/PKSEP") and not old.joins("E/E0527"), "future information")
    check(g.rows[now.latest["B/B123"]]["p"]["status"] == "candidate", "no fallback")
    full = g.slice(on="2021-11-03")
    check(set(g.rows[full.active["B/B090"]]["roles"]["user"]) ==
          {"object/NIP-UK", "object/BOC-UK", "object/AL-UK", "object/UK-CO2"}, "group B090")
    check("object/NIP-RES" in full.walk("object/CF-CO2", True), "reverse reserve")
    check(not g.slice("2021-11-03T23:59:59Z", full.on).query("NIP-RES"), "late directory")
    check("B/B143" not in g.slice("2026-12-26T11:49:58Z", "2022-09-01").active and
          "B/B143" not in g.slice(on="2022-10-01").active, "B143 edges")
    permission = g.rows[later.latest["B/B143"]]
    check(len(permission["roles"]["user"]) == 2 and permission["p"]["meaning"]["mode"] == "permission"
          and permission["p"]["meaning"]["common_volume_established"] is False, "permission only")
    joint = g.slice(on="2023-08-01")
    required = set(joint.up["object/ASML-EUV"])
    check({("object/ZEISS-OPT", joint.active["B/B003"]), ("object/TRUMPF-CO2", joint.active["B/B004"])}
          <= required, "two simultaneous inputs")
    ie = g.slice(on="2026-05-20")
    inputs = {k for k, _ in ie.up["object/IE-DC"]}
    check(inputs == {"object/IE-DISP", "object/IE-GREEN", "object/IE-SITE"}, ("IE", inputs))

    def evaluate(code, name, **kwargs):
        return g.test("test/" + ie.latest["B/" + code] + "/" + name, kwargs)

    tests = []
    for gen, store in ((False, False), (True, False), (False, True), (True, True)):
        p = dict(generation=gen, storage=store, local=True, adjusted=qty(4, "MVA"), request=qty(4, "MVA"),
                 metering=True, new=True, separate_connection=True, wholesale=True)
        tests.append(evaluate("B135", "availability", **p)["test"])
    check(tests == [False, True, True, True] and
          not evaluate("B135", "availability", **dict(p, local=False))["test"] and
          not evaluate("B135", "availability", **dict(p, adjusted=qty(3, "MVA")))["test"], "alternative")
    q = dict(additional=True, after_six_years=True, auditable=True)
    check([evaluate("B136", "annual", eligible=qty(t, "%"), **q)["test"] for t in (79, 80, 100)]
          == [False, True, True], "annual threshold")
    invalid(lambda: evaluate("B136", "annual", eligible=qty(101, "%"), **q), "annual cap")
    invalid(lambda: evaluate("B136", "annual", minimum=qty(70, "%"), **q), "source threshold")
    check(evaluate("B137", "site", operator_constrained=True)["test"] is False, "exclusion")
    check(evaluate("B090", "access", price_agreed=True, operating=False)["test"] is False, "access")
    check(evaluate("B093", "transfer", held=qty(10, "kg"), released=qty(5, "kg"),
                   remaining=qty(0, "kg"))["within"] is False, "right versus physical limit")
    ins = [g.rows["test/"+key+"/inspection"]["p"]["rule"] for key in g.versions["B/B082"]]
    check(ins == ["scheduled_inspection/1", "inspection_then_permit/1"], "inspection versions")
    return dict(known_change=[old.active["B/B123"], now.latest["B/B123"]], joint=sorted(required),
                alternatives=tests, screen=sorted(inputs), inspection=ins)


def runs(g, d, scenario):
    from research.graph_unification.reserve import reserved_inputs
    from research.graph_unification.test_transfer import enumerate_reference
    check(d["status"] == "учебное", "scenario label")
    check([(i["actual"], i["surprise"], i["test"]) for i in d["S1"]["alternatives"]] ==
          [(25, 0, False), (25, 25, True)], "S1")
    s, source = d["S2"], "object/CF-CO2"
    check([k.split("@")[0] for k in s["2021-11-03"]["object/NIP-RES"][source]] == ["B/B093", "B/B090"]
          and [k.split("@")[0] for k in s["2021-11-03"]["object/NIP-UK"][source]] == ["B/B090"]
          and not s["2021-11-04"]["object/NIP-RES"] and not s["2022-02-01"]["object/NIP-UK"]
          and not any(s["2026-12-26"].values()), "S2")
    normal, normalized = d["S3"], d["normalized"]
    check((normal["first"], normal["total"], normal["ratio"]) == (11, 1320, "33/35") and
          normalized["first"] == 11 and normalized["ratio"] == normal["ratio"], "S3")
    check(normal["deadline_at_start"] == {"4": 7, "6": 5}, "preparation")
    check(all(r["significant"] is None for r in normal["daily"]), "no catalogue threshold")
    check([(d["S3_reserve"][k]["total"], d["S3_reserve"][k]["daily"][-1]["closing"])
           for k in ("8", "13")] == [(1400, 60), (1360, 0)], "S3 reserve")
    check(run_line(g, scenario, 2, 0)["total"] == run_line(g, scenario, "14/5", "1/5")["total"] == 1400,
          "S3 controls")
    check(d["bounds"]["extremes"] == [7, 21] and d["bounds"]["probability"] is None and
          d["bounds"]["loss_threshold_exclusive"] == "1/7", "S3 boundaries")
    grid = {Fraction(i, 1000) for i in range(100, 301)}
    grid.update([Fraction(1, 7) + Fraction(i, 100000) for i in (-1, 0, 1)])
    first_days = set()
    for loss in sorted(grid):
        result = run_line(g, scenario, 2, loss, horizon=21)
        first_days.add(result["first"])
        check(result["first"] == 2 // loss + 1 and (result["first"] <= 14) == (loss > Fraction(2, 14)),
              ("range", str(loss)))
        check(sum(r["output"] for r in result["daily"][:14]) == min(1400, 200+1400*(1-loss)), "prefix")
    check(first_days == set(range(7, 22)), "missing witness")
    inv = d["inverse"]
    check((inv["estimate"]["lower_inclusive"], inv["estimate"]["upper_exclusive"]) == (2, "11/5")
          and inv["probability"] is None, "inverse")
    witnesses = [(r["opening_days"], r["first"], r["total"], r["daily"][10]["output"]) for r in inv["checks"]]
    check(witnesses == [("19/10", 10, 1310, 80), (2, 11, 1320, 80), ("21/10", 11, 1330, 90),
                        ("11/5", 12, 1340, 100)], witnesses)
    free = inv["both_unknown"]["other_loss_witness"]
    check((free["opening_days"], free["loss"], free["first"], free["total"]) == (1, "1/10", 11, 1360),
          "also unknown loss")
    design = d["trace"]["design"]
    check(len({x["key"] for x in d["trace"]["X"]}) == 2 and
          d["trace"]["basis"]["unknown_under_observation"] == ["opening_days", "total"], "distinction")
    independent = first_miss_study(g, design, scenario["observation"])
    check(inv == clean(independent), "hidden inputs")
    errors = {}
    errors["with_truth"] = invalid(lambda: first_miss_study(g, scenario, scenario["observation"]), "hidden stock")
    errors["extra_observation"] = invalid(lambda: first_miss_study(g, design, dict(scenario["observation"],
                                           total=1320)), "hidden total")
    altered = deepcopy(design)
    altered["line"]["opening_days"] = 2
    errors["nested_truth"] = invalid(lambda: first_miss_study(g, altered, scenario["observation"]), "nested stock")
    # Same day-11 result, different preparation time does not change output.
    altered = deepcopy(design)
    altered["line"]["preparation"] = [6]
    shifted = run_line(g, altered, 2, "1/5")
    check(shifted["total"] == normal["total"] and shifted["deadline_at_start"] == {"6": 5}, "preparation")
    b = d["S4"]
    check([b[n]["total"] for n in ("normal", "stop", "independent", "stock", "share")] ==
          [70, 42, 60, 52, 42], "S4")
    check(b["stop"]["reports"] == 2 and b["stop"]["independent_shocks"] == 1 and
          b["stop"]["paths"][1]["pool"] == source and b["independent"]["paths"][1]["pool"] ==
          "training/outside" and source in b["stop"]["shared"] and not b["independent"]["shared"], "one edit")
    check(b["share"]["paths"][1]["shares"] == ["object/AL-UK"] and
          all(sum(r["sent"]) == 0 for r in b["share"]["daily"][1:4]), "no supply during closure")
    check(clean(shipments(g, scenario, stopped=True)) == b["stop"], "no branch mutation")
    for name, change in [
            ("bad_effect", lambda x: x["effect"].update(on="CF-COX")),
            ("bad_namespaced_effect", lambda x: x["effect"].update(on="object/CF-COX")),
            ("bad_episode", lambda x: x["effect"].update(episode="unrelated")),
            ("bad_unit", lambda x: x["pools"][0].update(unit="t")),
            ("same_pool_twice", lambda x: x["pools"].append(dict(x["pools"][0]))),
            ("intermediate_pool", lambda x: x["pools"].append(dict(x["pools"][0], at="object/AL-UK"))),
            ("same_rank", lambda x: x["orders"][1].update(rank=1)),
            ("missing_route", lambda x: x.update(on="2021-11-04"))]:
        changed = deepcopy(scenario)
        change(changed["supply"])
        errors[name] = invalid(lambda: shipments(g, changed, stopped=True), name)
    check("CF-COX" in errors["bad_effect"], "address rejection")
    check(d["S5"]["base"]["totals"] == {"A": 8, "B": 18, "C": None, "D": 18} and
          d["S5"]["gain"]["totals"] == {"A": 8, "B": 18, "C": None, "D": 27}
          and d["S5"]["conditional_margin"] == 18, "S5")
    z = d["S6"]
    check(z["quantity"] is False and z["roles"]["input"] == ["object/PK-SBP"] and
          set(z["roles"]["user"]) == {"object/PK-SUZ", "object/PK-IMC"} and
          set(z["roles"]["evidence"]) == {"doc/PKSEP", "doc/PKIMC", "doc/PKSUZ", "doc/PKDEC"}, "S6 permit")
    count = 0
    for sample, order, total in zip(z["synthetic"], [(0, 1), (1, 0)], (10, 8)):
        reference = enumerate_reference(reserved_inputs(), order)
        check(sum(sample["totals"].values()) == total, "S6 output")
        for i, expected in enumerate(reference):
            rows = sample["daily"][str(i)]
            check([(sum(r["sent"]), r["receipts"], r["output"], r["closing"], r["transit"])
                   for r in rows] == expected, ("S6 priority", order, i))
            count += len(rows)
    check(count == 24, "S6 skipped")
    real, what_if = d["mixed"]
    check(real["application"].startswith("B/B007@") and real["ordinary_limit"] == 6 and
          real["unserved_lower_bound"] == 1 and what_if["ordinary_limit"] == 7 and
          what_if["unserved_lower_bound"] == 0 and real["chain"] == what_if["chain"] and
          [k.split("@")[0] for k in real["chain"]["object/PCW-RAIN"]] == ["B/B007", "B/B008", "B/B009"]
          and all(r[k] is None for r in d["mixed"] for k in ("individual_booking", "congested", "quota_cut")),
          "mixed")
    return dict(status="учебное", regressions=list("123456"), S6_rows=count, S3_grid=len(grid),
                S3_first=sorted(first_days), inverse=witnesses, rejections=errors, mixed="E0527/B007")
