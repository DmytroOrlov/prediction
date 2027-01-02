"""Independent conservation tests on saved trajectories, never imported by the interpreter."""
from collections import Counter
from fractions import Fraction
from itertools import product

from research.transfer.algebra import check
from .runtime import numbers, trajectory


def numeric(values):
    return {k: Fraction(v) if v is not None and type(v) is not bool else v for k, v in values.items()}


def peru(values):
    v = values
    for k in ("cv", "lb"):
        a, b, c, d, e, f, g = [v[k + x] for x in
                               ("Opening", "Made", "End", "Start", "Ship", "Close", "Accepted")]
        check(a + b == c + g and d + g == e + f, ("local balance", k, v))
        check(0 <= g <= v[k + "Request"] and 0 <= e <= d + g, ("double issue", k))
    check(v["cvAccepted"] + v["lbAccepted"] == v["accepted"] <= v["admit"], "intake")
    check(v["cvShip"] + v["lbShip"] == v["exports"] <= v["quota"], "shipment")
    check(v["atOpen"] + v["accepted"] == v["exports"] + v["portEnd"] <= v["store"], "warehouse")
    check(v["portEnd"] == v["cvClose"] + v["lbClose"], "remaining ownership")


def balances(traces):
    checks = Counter()
    for trace in traces:
        if "error" in trace:
            continue
        case = trace["request"]["case"]
        for i in range(len(trace["days"])):
            v = numeric(numbers(trace, i))
            if case == "chips" and v["closing"] is not None:
                check(v["opening"] + v["received"] == v["closing"] + v["used"], "chip stock")
                check(v["opening"] == (v["initial"] if i == 0 else
                      Fraction(numbers(trace, i - 1)["closing"])), "carry")
            elif case == "peru" and v["cvShip"] is not None:
                peru(v)
            elif case == "canal" and v["client"] is not None:
                check(v["client"] + v["rivals"] <= v["available"] <= v["limit"], "window")
            elif case == "rhine" and v["delivered"] is not None:
                check(v["delivered"] == v["river"] + v["train"] <= v["orders"], "delivered mass")
                check(v["opening"] + v["delivered"] == v["used"] + v["closing"], "site balance")
                check(v["cost"] == v["river"] * (v["riverFee"] + v["price"]) +
                      v["train"] * (v["railFee"] + v["price"]), "transport costs")
                check(v["unitCost"] is None if not v["delivered"] else
                      v["unitCost"] * v["delivered"] == v["cost"], "zero denominator")
            elif case == "bank" and v["loss"] is not None:
                check(v["loss"] == v["fundingCost"] + v["sold"] - v["proceeds"], "cost is not principal")
                check(v["cashUsed"] + v["draw"] + v["proceeds"] == v["paid"] and
                      v["paid"] + v["unpaid"] == v["withdraw"] <= v["deposits"], "liquidity")
                for field, debit in (("cash", "cashUsed"), ("line", "draw"),
                                     ("assets", "sold"), ("deposits", "paid")):
                    if v[field] is None:
                        check(v[debit] == 0, "unknown available amount")
                        continue
                    close = field + "End"
                    check(v[field] == v[close] + v[debit], ("stock flow", field))
                    if i:
                        check(Fraction(numbers(trace, i - 1)[close]) == v[field], ("reused stock", field))
            else:
                continue
            checks[case] += 1
    return checks


def terminal_grid(net, requests):
    """Independent analytic oracle for two fully interchangeable, divisible consignments."""
    base = next(r for r in requests if r["case"] == "peru" and r["run"] == "control")
    count = 0
    for a, b, q, gate, first in product((0, 30, 60), (0, 40, 70), (0, 40, 70, 100), (50, 150), (True, False, None)):
        assumptions = dict(base["assumptions"], cvOre=[10*a, "ore_t"], lbOre=[10*b, "ore_t"],
                           window=[q, "TMH"], acceptance=[gate, "TMH"], cvFirst=[first, "bool"])
        _, history = trajectory(net, dict(base, assumptions=assumptions), detail=False)
        v = {k.rsplit("/", 1)[1]: x for k, x in history[0].items()}
        expected = min(a + b, q, gate)
        check(v["exports"] == expected and v["portEnd"] == min(a + b, gate) - expected,
              ("aggregate depends on order", a, b, q, gate, first))
        if first is not None:
            peru(v)
        count += 1
    return count


def reactions(traces):
    by_name = {t["request"]["run"]: t for t in traces if t["request"]["case"] == "bank" and "error" not in t}

    def series(name, field):
        trace = by_name[name]
        return [numbers(trace, i)[field] for i in range(len(trace["days"]))]

    for run, withdrawals in {
        "fade": [100, 22, 11, 0, 0], "strong": [100, 132, 396, 0, 0],
        "persistent": [100, 44, 44, 44, 44], "separate": [200, 72, 36, 18, 9],
        "repeat": [100, 22, 11, 0, 0], "later": [100, 22, 11, 10, 0],
        "noModel": [100, None, None, None, None], "noFeedback": [100, 0, 0, 0, 0],
    }.items():
        check(series(run, "withdraw") == withdrawals, ("response trajectory", run))
    # Compare full traces including provenance, with and without messages lying in the future.
    fade = by_name["fade"]["days"]
    early = by_name["earlyControl"]["days"]
    check(by_name["later"]["days"][:3] == fade[:3] and
          by_name["earlierKnowledge"]["days"] == early and
          by_name["shortHorizon"]["days"] == fade[:1], "future leakage")
    for earlier, full in zip(early, fade):
        differing = {k for k, val in earlier["values"].items() if val != full["values"][k]}
        check(differing == {"moreCost", "moreLoss"}, ("snapshot availability", differing))
    # Reordering reports and narrative labels is not how episodes are counted.
    first = by_name["repeat"]["days"][0]["values"]["external"]["source"]
    check(len(first["episodes"]) == 1 and len(first["episodes"]["A"]["reports"]) == 2, "episode count")
    return {"tested_trajectories": 8, "prefix": True, "distinct_reports": 2, "one_withdrawal": True}
