"""Explicit educational substitutions. No ID tables, inference of demand or source-path constants."""
from collections import defaultdict
from copy import copy, deepcopy
from fractions import Fraction
from .algebra import check, number, canonical_number, address
from .arithmetic import arithmetic
from .reader import one
from .storage import stamp


def qty(n, unit):
    return {"n": canonical_number(n), "unit": unit}


def close(spec, opening, receipts, used):
    """The only stock update, evaluated from the compiled sandbox spec in G."""
    amounts = {"opening": opening, "receipts": receipts, "sales": used,
               "production": 0, "imports": 0, "exports": 0, "adjustments": 0, "losses": 0}
    check(spec["output"] == "qty" and set(amounts) == set(spec["inputs"]), "balance schema")
    values = {k: qty(n, "signed_qty" if k == "adjustments" else "qty") for k, n in amounts.items()}
    return arithmetic(spec, values, educational=True, comparable=True)


def bound_x(g, src, role, owner, unit, time, base, version):
    template_id = one(g.rows[src], "quantity." + role)
    p = g.rows[template_id]["p"]
    binding = dict(owner=owner, unit=unit, time=time, base=base, series_version=version,
                   window="one_day", measure=p["measure"], scope=p["scope"])
    return dict(template=template_id, binding=binding, key=stamp(address(p, binding)))


def run_line(g, scenario, opening_days, loss, *, plan=None, horizon=None):
    """S3. An observation is deliberately not an argument to the forward operator."""
    p = scenario["line"]
    check(p["mode"] == "divisible" and p["delay"] == 0, "only receipts before use")
    days = p["days"] if horizon is None else horizon
    n, rate, opening_days = number(p["norm"]), number(loss), number(opening_days)
    plan = number(p["plan"] if plan is None else plan)
    check(n > 0 and 0 <= rate <= 1 and plan > 0 and opening_days >= 0 and
          type(days) is int and days > 0, "S3 domain")
    stock_id, output_id = p["stock"], p["output"]
    matrix = g.relation(p["modifier"])
    check(matrix["op"] == "modify" and matrix["endpoints"] == [stock_id, output_id], "modifier address")
    check(g.test(g.guards[p["modifier"]][0], {"already_counted": True})["eligible_for_review"] is False,
          "double counting")
    unit, need = p["unit"], n * plan
    stock = need * opening_days
    cover = g.test("test/" + stock_id + "/days",
                   dict(stock=qty(stock, unit), use=qty(need, unit + "/day")))["days"]
    check(number(cover) == opening_days, "coverage")
    spec = g.rows[scenario["balance"]]["p"]["arithmetic"]
    results, total, first = [], 0, None
    for t in range(1, days + 1):
        sent = need * (1 - rate)
        output = min(plan, (stock + sent) / n)
        closing = close(spec, stock, sent, n * output)
        comparison = g.test("test/" + output_id + "/change",
                            {"now": qty(output, "product"), "base": qty(plan, "product")})
        if comparison["direction"] and first is None:
            first = t
        results.append(dict(day=t, opening=stock, received=sent, output=output,
                            closing=closing, below_plan=comparison["direction"],
                            significant=comparison["test"]))
        stock = closing
        total += output
    choices = p["preparation"]
    check(all(type(x) is int and x >= 0 for x in choices), "preparation days")
    return dict(opening_days=opening_days, loss=rate, plan=plan, days=days, first=first, total=total,
                ratio=total / (days * plan), daily=results,
                deadline_at_start={str(x): first - x for x in choices} if first is not None else {})


def range_check(g, scenario):
    """Analytical boundaries and witnesses, all outcomes from run_line."""
    forward, p = scenario["forward"], scenario["line"]
    opening = number(forward["opening_days"])
    lo, hi = map(number, forward["loss_range"])
    check(0 < lo <= hi <= 1, "loss interval")
    boundary = opening / p["days"]
    cases = [run_line(g, scenario, opening, d, horizon=int(opening // d) + 1)
             for d in (hi, lo)]
    points = [lo, (lo + boundary) / 2, boundary, (boundary + hi) / 2, hi]
    tests = [run_line(g, scenario, opening, d) for d in points]
    for result in tests:
        check((result["first"] is not None) == (result["loss"] > boundary), "strict boundary")
    return dict(extremes=[a["first"] for a in cases], loss_threshold_exclusive=boundary,
                samples=[{k: r[k] for k in ("loss", "first", "total")} for r in tests], probability=None)


def first_miss_study(g, known_design, observation):
    """One inequality, no search. Input design does not contain the control opening or output."""
    check(set(known_design) == {"line", "balance", "version", "status"}, "unexpected information")
    check(set(observation) == {"status", "source", "first_miss", "known_arrival_share"},
          "expected the first miss only")
    day = observation["first_miss"]
    d = 1 - number(observation["known_arrival_share"])
    check(type(day) is int and 1 < day <= known_design["line"]["days"] and 0 < d <= 1, "not identifiable")
    low, high = (day - 1) * d, day * d
    witnesses = [run_line(g, known_design, x, d) for x in (low - d / 2, low, (low + high) / 2, high)]
    check([r["first"] for r in witnesses] == [day-1, day, day, day+1], "interval boundaries")
    check(witnesses[1]["total"] != witnesses[2]["total"], "non-identifiability witness")
    other_loss = d / 2
    other = run_line(g, known_design, (day - 1) * other_loss, other_loss)
    check(other["first"] == day, "free loss witness")
    return dict(observation=observation, unknown="initial stock in days",
                estimate=dict(status="conditional only", lower_inclusive=low, upper_exclusive=high,
                              basis="all prior days met and first deficient day", design=stamp(known_design)),
                checks=witnesses, both_unknown=dict(ratio_lower=day-1, ratio_upper_exclusive=day,
                                                      other_loss_witness=other), probability=None)


def natural(x, positive=False):
    check(type(x) is int and x >= int(positive), ("integer quantity or time", x))
    return x


def trial(g, scenario, on, uid, change):
    """A single fact is replaced in an ephemeral branch. No historical evidence transfers."""
    view = g.slice(scenario["known"], on)
    check(uid in view.active, ("not active", uid))
    key = view.active[uid]
    record = deepcopy(g.rows[key])
    change(record)
    record["p"].update(origin="учебное", replaces=key, evidence={}, status="counterfactual")
    record["roles"].pop("evidence")
    record.pop("raw")
    branch = copy(g)
    branch.rows = {**g.rows, key: record}
    # All paths in this branch are recomputed by Slice directly from roles.
    return branch.slice(scenario["known"], on)


def shipments(g, scenario, *, stopped, switch=False, larger=False, share=False):
    d = scenario["supply"]
    days = natural(d["assume_snapshot_days"], True)
    spec = g.rows[scenario["balance"]]["p"]["arithmetic"]
    check(type(stopped) is bool, "explicit scenario required")
    on = d["on"]
    view = g.slice(scenario["known"], on)
    pools, rights = {}, {}
    for pool in d["pools"] + ([d["local_right"]] if share else []):
        at = pool["at"]
        check((at.startswith("training/") or view.visible(at)) and pool["unit"] == d["unit"],
              ("unknown pool or unit", at))
        check(at not in pools and at not in rights and pool["kind"] in ("physical", "share"),
              "ambiguous or duplicate quota")
        natural(pool["max"])
        if pool["kind"] == "physical":
            check(natural(pool["held"]) <= pool["max"], "invalid reservation")
            pools[at] = pool
        else:
            rights[at] = pool
    c = d["counterfactual"]
    if switch:
        check(c["replace_input"] in pools and c["replace_input"].startswith("training/"),
              "independent origin required")
        def replace_input(r):
            r["roles"]["input"] = [c["replace_input"]]
            r["p"]["meaning"] = {"mode": "independent_training_supply"}
        view = trial(g, scenario, on, c["fact"], replace_input)
    ep, effects = d["episode"], d["effect"]
    check(view.visible(ep["pattern"]) and g.rows[ep["pattern"]]["p"]["role"] == "concept", "episode")
    check(natural(ep["start"], True) < natural(ep["end"], True), "episode bounds")
    check(all(m["about"] == ep["key"] for m in d["reports"]), "report")
    check(effects["on"] in pools and effects["episode"] == ep["key"], ("effect address", effects["on"]))
    natural(effects["ceiling"])
    routes, active_rights = [], set()
    for order in d["orders"]:
        current = order["via"]
        check(view.visible(current) and current.startswith("object/"), ("unavailable order address", current))
        natural(order["delay"])
        natural(order["max"])
        natural(order["start"], True)
        path, seen, limits = [], set(), []
        while current not in pools:
            check(current not in seen and len(view.up[current]) == 1, ("unresolved route", current))
            if current in rights:
                limits.append(current)
                active_rights.add(current)
            seen.add(current)
            current, key = view.up[current][0]
            path.append(key)
        routes.append(dict(start=order["via"], pool=current, chain=path, shares=limits))
    check(active_rights == set(rights), "unbound share")
    if stopped:
        check(effects["on"] in {r["pool"] for r in routes}, "unused effect")
    stock = natural(d["larger_stock"] if larger else d["initial"])
    plan, norm = natural(d["plan"], True), natural(d["norm"], True)
    receipts, rows = defaultdict(int), []
    for t in range(1, days + 1):
        available = {}
        for at, pool in pools.items():
            cap = pool["max"]
            if stopped and at == effects["on"] and ep["start"] <= t < ep["end"]:
                cap = min(cap, effects["ceiling"])
            available[at] = max(0, cap-pool["held"])
        available.update({k: x["max"] for k, x in rights.items()})
        demand, sent = plan * norm, []
        for order, route in zip(d["orders"], routes):
            accounts = [route["pool"], *route["shares"]]
            flow = min(demand, order["max"], *(available[x] for x in accounts)) if t >= order["start"] else 0
            demand -= flow
            for account in accounts:
                available[account] -= flow
            receipts[t + order["delay"]] += flow
            sent.append(flow)
        accepted = receipts.pop(t, 0)
        out = min(plan, natural(d["capacity"]), natural(d["packages"]), (stock+accepted)//norm)
        end = close(spec, stock, accepted, out*norm)
        rows.append(dict(day=t, opening=stock, sent=sent, receipts=accepted, closing=end,
                         output=out, transit=sum(receipts.values())))
        stock = end
    shared = set.intersection(*(set(view.walk(r["start"])) for r in routes))
    return dict(paths=routes, shared=sorted(shared), daily=rows, total=sum(r["output"] for r in rows),
                effect=effects if stopped else None, reports=len(d["reports"]), independent_shocks=int(stopped),
                status="учебное", frozen_on=on)


def passage(g, scenario, limit=None):
    """Join on the actual definition -> applicable historical need -> schedule."""
    p = scenario["mixed"]
    s = g.slice(scenario["known"], p["on"])
    path = s.walk(p["consumer"])
    reachable = {k for keys in path.values() for k in keys}
    hits = [link["roles"]["case"][0] for link in s.joins(p["definition"])
            if link["active"] and link["reason"]["status"] == "applies"]
    candidates = [k for k in hits if k in reachable and "schedule" in s.rows[k]["p"]["meaning"]]
    check(len(candidates) == 1, "not a unique applicable schedule")
    key = candidates[0]
    if limit is not None:
        def change(r):
            r["p"]["meaning"]["schedule"]["value"] = natural(limit)
        s = trial(g, scenario, p["on"], key.split("@")[0], change)
    schedule = s.rows[key]["p"]["meaning"]["schedule"]
    actual = qty(schedule["value"], schedule["unit"])
    tests = g.test("test/" + p["definition"] + "/contrast", {"limit": actual})
    demand = natural(p["ordinary_demand"], True)
    return dict(application=key, chain=path, ordinary_limit=schedule["value"], unit=schedule["unit"],
                provenance=s.rows[key]["p"]["origin"], teaching_demand=demand,
                unserved_lower_bound=max(0, demand - schedule["value"]), individual_booking=None, **tests)


def clean(value):
    if isinstance(value, Fraction):
        return canonical_number(value)
    if isinstance(value, dict):
        return {k: clean(v) for k, v in value.items()}
    if isinstance(value, list):
        return [clean(v) for v in value]
    return value


def replay(g, scenario):
    check(scenario["version"] == "X008-1" and scenario["status"] == "учебное", "scenario version")
    s3 = scenario["forward"]
    p = scenario["line"]
    design = {k: scenario[k] for k in ("version", "line", "balance", "status")}
    inverse = first_miss_study(g, design, scenario["observation"])
    d = 1 - number(s3["arrival_share"])
    normal = run_line(g, design, s3["opening_days"], d)
    normalized = run_line(g, design, s3["opening_days"], d, plan=1)
    bindings = [bound_x(g, p["stock"], "level", p["owner"], p["unit"], "start", "opening",
                        scenario["version"]),
                bound_x(g, p["output"], "measure", p["owner"], "product", "daily", "plan",
                        scenario["version"])]
    return clean(dict(version=scenario["version"], status=scenario["status"], S3=normal,
        normalized=normalized, inverse=inverse, bounds=range_check(g, scenario),
        trace=dict(X=bindings, operations=[scenario["balance"], "job", "test/" + p["stock"] + "/days",
                   "test/" + p["output"] + "/change"], excluded=[p["modifier"]],
                   dependencies={"total": ["opening", "arrival_share", "norm", "plan", "days", "delay"],
                                 "deadline": ["first", "preparation"]},
                   scenario_input=s3, observation=scenario["observation"], design=design),
        S4={tag: shipments(g, scenario, **kwargs) for tag, kwargs in [
            ("normal", dict(stopped=False)), ("stop", dict(stopped=True)),
            ("independent", dict(stopped=True, switch=True)), ("stock", dict(stopped=True, larger=True)),
            ("share", dict(stopped=True, share=True))]},
        mixed=[passage(g, scenario), passage(g, scenario, scenario["mixed"]["alternative_daily_limit"])]))
