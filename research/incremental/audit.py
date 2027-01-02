"""Adversarial checks on a copy of the actual graph. No formulas here enter the interpreter."""
from copy import deepcopy

from research.transfer.algebra import check
from .contracts import identity
from .runtime import execute, numbers


def refuses(fn, message):
    try:
        fn()
    except ValueError as exc:
        check(message in str(exc), ("wrong refusal", message, str(exc)))
        return str(exc)
    raise ValueError(("missing refusal", message))


def audit(net, requests, modified):
    base = next(r for r in requests if r["case"] == "canal" and r["run"] == "cut")
    step = net.rows["step/canal/announced"]
    version, = step["roles"]["need"]
    slot = "test/" + version + "/slot"

    def ask(free, booking, on=base["on"]):
        unit = "slots/day"
        return net.apply(slot, dict(ordinary=True, compatible=True, booking=booking,
                         free=None if free is None else dict(n=free, unit=unit),
                         requested=dict(n=7 if free == 7 else 1, unit=unit)), on, base["known"])["eligible"]

    rejection = refuses(lambda: ask(7, True), "free exceeds limit")
    check([ask(None, True), ask(6, None), ask(6, False), ask(6, True), ask(6, True, "2024-01-01")]
          == [None, None, False, True, None], "booking distinct from capacity")
    limit = net.rows["value/canal/limit"]
    before = identity(net.rows, limit, base["on"])
    for field in ("place", "version", "measure", "unit", "base", "window", "owner", "time"):
        x = deepcopy(limit)
        on = base["on"]
        if field == "owner":
            x["roles"]["owner"] = ["object/US-LPG"]
        elif field == "time":
            on = "2023-12-06"
        else:
            x["p"][field] += "-other"
        try:
            different = identity(net.rows, x, on) != before
        except ValueError:
            different = True
        check(different, ("false identity", field))
    change = dict(key="step/canal/announced", path=["roles", "resource", 0])
    refuses(lambda: modified(net, {**change, "from": "object/NEO", "to": "object/GATUN"}), "unconfirmed")
    doc, = step["roles"]["document"]
    hidden = modified(net, dict(key=doc, path=["p", "known"],
                               **{"from": net.rows[doc]["p"]["known"], "to": "2026-12-27T00:00:00Z"}))
    answer = numbers(execute(hidden, base))
    check(answer["announced"] is None and answer["limit"] is None, "future evidence")
    injected = dict(base, assumptions=dict(base["assumptions"], limit=[7, "slots/day"]))
    refuses(lambda: execute(net, injected), "intermediate")
    link = net.rows["L/L01053"]
    check(link["p"]["policy"] == "BLOCK_PENDING_TEST" and link["p"]["status"] == "HYPOTHESIS_ONLY",
          "lost prohibitions")
    guard = "test/L/L01053/guard"
    refuses(lambda: net.apply(guard, {}, base["on"], base["known"]), "blocked")
    blocked = dict(key="step/canal/cut", path=["roles", "program", 0],
                   **{"from": "test/E/E0527/contrast", "to": guard})
    refuses(lambda: modified(net, blocked), "blocked source")
    map_change = dict(key="map/" + version + "/0", path=["p", "status"])
    downgraded = modified(net, {**map_change, "from": "applies", "to": "candidate"})
    check(numbers(execute(net, base)) == numbers(execute(downgraded, base)), "match activated")
    return dict(**check_line(net, requests, modified), R010_7=check_customers(net),
                R010_6=rejection, address_fields=8, distinct_booking=True,
                blocked_wrong_resource=True, input_injection_rejected=True, match_inert=True,
                future_evidence_hidden=True, blocked_guard=True)


def check_line(net, requests, modified):
    from fractions import Fraction as Q
    from .runtime import trajectory
    from .planning import sample_losses
    base = next(r for r in requests if r["case"] == "chips" and r["run"] == "s3")

    def replay(stock, loss):
        inputs = dict(base["assumptions"], initial=[str(stock * 100), "part"],
                      capacity=[str((1 - loss) * 1200), "ccd"])
        _, history = trajectory(net, dict(base, assumptions=inputs), detail=False)
        output = [step["value/chips/output"] for step in history]
        first = next((i for i, v in enumerate(output, 1) if v < 100), None)
        theoretical = int(stock // loss) + 1 if loss else None
        check(first == (theoretical if theoretical and theoretical <= 14 else None)
              and sum(output) == min(1400, 100 * (stock + 14 * (1 - loss))),
              ("analytical stock check", stock, loss, first, sum(output)))
        return first, sum(output)

    checks = 0
    for opening in map(Q, ("0", "1", "2", "21/10", "11/5", "3", "14")):
        for j in range(29):
            replay(opening, Q(j, 28))
            checks += 1
    intervals = []
    pivot = Q(1, 7)
    for lo, hi in [("1/5", "3/10"), ("0", "1/10"), ("1/10", "3/10"),
                   ("1/7", "1/5"), ("1/10", "1/7"), ("1/7", "1/7"), ("1/5", "1/5")]:
        lower, upper = Q(lo), Q(hi)
        samples = sample_losses(lower, upper, pivot)
        check(samples[0] == lower and samples[-1] == upper and
              (pivot in samples) == (lower <= pivot <= upper), "interval boundary")
        results = []
        for point in samples:
            first, total = replay(Q(2), point)
            check(lower <= point <= upper and (first is None) == (point <= pivot), "range")
            results.append(dict(loss=str(point), first=first, total=str(total)))
        intervals.append(dict(bounds=[lo, hi], samples=results))

    # An unapproved/missing alternative starting after the horizon cannot taint today's receipts.
    options = dict(base["assumptions"])
    del options["approved"]
    known = execute(net, dict(base, assumptions=options))
    check(numbers(known)["total"] == 1320, "future unknown reserve")
    options["start"] = [4, "day"]
    inside = execute(net, dict(base, assumptions=options))
    check([numbers(inside, i)["output"] for i in range(4)] == [100, 100, 100, None], "activation")
    lag = modified(net, dict(key="step/chips/receipt", path=["p", "params", "days"],
                             **{"from": 0, "to": 1}))
    delayed = execute(lag, base)
    out = [numbers(delayed, i) for i in range(14)]
    check(out[0]["sent"] == 80 and out[0]["receipt"] == 0 and out[1]["receipt"] == 80 and
          sum(t["sent"] for t in out) - sum(t["receipt"] for t in out) == 80, "arrival timing")
    order = dict(port="competing", since="2023-06-04", until="2023-06-05",
                 known="2023-06-03T23:59:59Z", value=[20, "part"])
    changed = execute(lag, dict(base, updates=[order]))
    check(delayed["days"][:3] == changed["days"][:3] and
          (numbers(changed, 3)["sent"], numbers(changed, 3)["receipt"],
           numbers(changed, 4)["receipt"]) == (60, 80, 60), "dispatch and receipt are distinct")
    late = dict(order, known="2023-06-05T01:00:00Z")
    check(delayed["days"] == execute(lag, dict(base, updates=[late]))["days"], "future information")
    forced = dict(order, port="start", value=[5, "day"])
    refuses(lambda: execute(net, dict(base, updates=[forced])), "overridden")
    different = dict(forced, port="prep")
    refuses(lambda: execute(net, dict(base, updates=[different])), "one preparation time")
    future = dict(forced, since="2023-06-15", until="2023-06-16")
    check(execute(net, dict(base, updates=[future]))["plan"] == execute(net, base)["plan"],
          "decision outside horizon")
    contradiction = dict(order, value=[10, "part"])
    newer = dict(order, known="2023-06-04T01:00:00Z")
    for messages in ([order, contradiction, newer], [newer, contradiction, order]):
        refuses(lambda: execute(net, dict(base, updates=messages)), "conflicting reports")
    restored = dict(port="capacity", since="2023-06-02", until="2023-06-15",
                    known="2023-06-02T00:00:00Z", value=[1200, "ccd"])
    pulse = numbers(execute(net, dict(base, updates=[restored])))
    check(pulse["total"] == 1400 and pulse["closing"] == 180 and pulse["firstMiss"] is None,
          "temporary vs sustained constraint")
    options = {}
    for name, shortfall in (("s3", 20), ("heavy", 30)):
        req = next(r for r in requests if r["case"] == "chips" and r["run"] == name)
        plan = options[name] = execute(net, req)["plan"]
        expected = [min(1400, 200 + (100-shortfall)*14 + (15-i)*20) for i in range(1, 15)]
        check([v["total"] for v in plan["alternatives"].values()] == expected, ("schedule options", name))
    return dict(analytical=checks, R010_4=options, R010_5=intervals, delayed_in_transit=80,
                exogenous_decision_override_rejected=True,
                one_day_only=dict(total=pulse["total"], closing=pulse["closing"]))


def check_customers(net):
    """R-010, S5 historical interface. Reuse only its supplied query and original job semantics."""
    from pathlib import Path
    from research.transfer.dynamics import clean, customers
    from research.transfer.storage import load
    from .planning import order_prefixes
    query = load(Path(__file__).parents[1] / "transfer/scenarios.json")
    c = query["clients"]
    order = dict(to="A", rank=100, max=10, start=c["days"] + 1, pool=None, delay=0)
    changed = dict(c, orders=c["orders"] + [order])
    def replay(config):
        return order_prefixes(config, lambda prefix: customers(net, query, prefix))

    before = customers(net, query, c)["totals"]
    after = replay(changed)["totals"]
    check(before == after == {"A": 8, "B": 18, "C": None, "D": 18}, "future order")
    extended = replay(dict(changed, days=4))["daily"]
    for who, rows in replay(c)["daily"].items():
        check(extended[who][:3] == rows, ("prefix changed", who))
    check(extended["A"][3] is None and extended["B"][3] is None and extended["D"][3]["output"] == 6,
          "unknown order must affect only its competitors on day four")
    # At day 3 only six units become available. Dispatch all to A. Its goods
    # take a day to arrive. B cannot use that quota while A waits.
    orders = [dict(o, delay=1) if o["to"] == "A" else o for o in c["orders"]]
    delayed = replay(dict(c, orders=orders, pools=dict(c["pools"], fab=6), days=4))["daily"]
    a, b = delayed["A"], delayed["B"]
    check(a[2]["sent"] == [6] and a[2]["receipts"] == 0 and a[3]["receipts"] == 6 and
          b[2]["sent"] == [0] and a[2]["transit"] == 6, "dispatch vs delivery")
    return clean(dict(before=before, after=after, future=order, day4={k: v[3] for k, v in extended.items()},
                      delay={who: delayed[who][2:] for who in ("A", "B")}))
