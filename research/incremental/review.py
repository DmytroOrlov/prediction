"""Audit the independent R-010 queue, including checks not used for selecting corrections."""
from collections import Counter
import csv
from copy import deepcopy
from pathlib import Path

from research.transfer.algebra import check
from research.transfer.storage import load
from .audit import refuses
from .measurement import measure

HERE = Path(__file__).resolve().parent
QUEUE = HERE.parents[1] / "docs/simulation/transfer/review/X008_candidates.csv"


def qty(n, unit="pp"):
    return {"n": n, "unit": unit}


def threshold_tests(net, key, question):
    for level, limit, below in ((5, 10, True), (10, 10, False), (20, 10, False), (5, None, None)):
        args = {"level": qty(level, "%"), "threshold": None if limit is None else qty(limit, "%")}
        result = measure(net, key, dict(question, inputs=args))
        check(result == {"low_raw": below, "test": None}, ("ambiguous threshold", key, args))


def ratio_tests(net, key, question):
    for a, b, ratio, percent in ((80, 100, "4/5", 80), (100, 100, 1, 100), (120, 100, "6/5", 120),
                                 (120, 0, None, None), (120, None, None, None)):
        args = {"part": qty(a, "MU"), "total": qty(b, "MU") if b is not None else None}
        result = measure(net, key, dict(question, inputs=args))
        check(result == dict(ratio=ratio, percentage=percent), ("not a subset", key, a, b))


def point_tests(net, key, question):
    direction = net.rows[key]["raw"]["Direction"]
    for rising, delta, relative in ((True, 5, 50), (False, -5, "-100/3")):
        args = question if rising else dict(question, base=question["now"], now=question["base"])
        result = measure(net, key, args)
        positive = rising == (direction == "UP")
        check(result["change"] == dict(delta=delta, relative=relative, direction=positive, test=positive)
              and result["anomaly"]["signed_magnitude"] == (5 if positive else -5)
              and result["anomaly"]["candidate"] is (None if positive else False),
              ("level and difference", key, result))
        if not positive:
            continue
        controls = dict(p95_magnitude=qty(4), previous_directed_deviation=qty(4), minimum=qty(5),
                        baseline_known="2026-12-19T00:00:00Z", release="2026-12-20T00:00:00Z",
                        forecast_available=False, uses_forecast=False, uses_past_norm=True,
                        new_episode=True, window_valid=True)
        for cutoff, expected in ((4, True), (5, False)):
            tail = dict(controls, p95_magnitude=qty(cutoff))
            out = measure(net, key, dict(args, anomaly=tail))["anomaly"]
            check(out["candidate"] is expected, ("strict p95 and inclusive minimum", key))


def audit_measurements(net):
    questions = {name: load(HERE / "measurements" / (name + ".json")) for name in ("low", "debt", "points")}
    checks = {"Порог": (threshold_tests, "low"), "Долг и резервы": (ratio_tests, "debt"),
              "Доли и пункты": (point_tests, "points")}
    with QUEUE.open(encoding="utf-8-sig", newline="") as f:
        candidates = list(csv.DictReader(f))
    chosen = {k.split("/", 1)[1] for k, r in net.rows.items() if r["op"] == "revision"}
    check({c["Ключ"] for c in candidates} == chosen and len(chosen) == len(candidates), "different review queue")
    transitions = {}
    for candidate in candidates:
        run, name = checks[candidate["Проверка"]]
        key = candidate["Ключ"]
        run(net, key, questions[name])
        row = net.rows["revision/" + key]
        transitions[key] = dict(cluster=candidate["Семейство"], v5=candidate["v5"],
                                reason=candidate["Вопрос"], rule=row["p"]["rule"],
                                changed=sorted(row["p"]["replace"]), permission=row["p"]["permission"])
    arguments = ("2026-12-20", net.snapshot)
    share = net.apply("test/E/E4023/share", dict(part=qty(120, "MU"), total=qty(100, "MU")), *arguments)
    check(share == dict(percentage=None, within=False), "subset must remain bounded")
    for a, high in [(5, False), (10, False), (20, True)]:
        out = net.apply("test/E/E6224/level", dict(level=qty(a, "part"), threshold=qty(10, "part")), *arguments)
        check(out["test"] is high, "high stock")
    points = questions["points"]
    key = "E/E9999"
    zero = dict(points, base=dict(part=qty(0, "orders"), total=qty(100, "orders")))
    check(measure(net, key, zero)["change"]["relative"] is None, "zero base")
    for numerator, denominator in ((100, 0), (120, 100), (10, None)):
        now = dict(part=qty(numerator, "orders"),
                   total=None if denominator is None else qty(denominator, "orders"))
        out = measure(net, key, dict(points, now=now))
        check(out["levels"]["now"]["percentage"] is None and out["change"]["delta"] is None
              and out["anomaly"]["candidate"] is None, "undefined share")
    check(measure(net, key, dict(points, reading=None))["result"] is None, "population")
    refuses(lambda: measure(net, key, dict(points, series=dict(points["series"], basis="?"))), "comparable")
    bad = deepcopy(points)
    bad["now"]["part"]["unit"] = "MU"
    refuses(lambda: measure(net, key, bad), "incomparable")
    refuses(lambda: measure(net, key, dict(points, change={"threshold": qty(2, "%")})), "unit")
    refuses(lambda: measure(net, key, dict(points, anomaly={"minimum": qty(2, "%")})), "unit")
    refuses(lambda: measure(net, key, dict(points, change={"now": qty(15, "%")})), "inject")
    refuses(lambda: measure(net, key, dict(points, anomaly={"release": "2027-01-01T00:00:00Z"})), "future")
    summary = dict(candidates=Counter(c["Проверка"] for c in candidates),
                   families=len({c["Семейство"] for c in candidates}), original=Counter(c["v5"] for c in candidates),
                   R010_1=measure(net, "E/E10197", questions["debt"]),
                   R010_2=measure(net, "E/E5223", questions["low"]), R010_3=measure(net, key, points))
    return summary, transitions
