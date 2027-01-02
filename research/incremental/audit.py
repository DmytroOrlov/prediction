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
    injected = dict(base, assumptions=dict(base["assumptions"], limit=[7, "slots/day"]))
    refuses(lambda: execute(net, injected), "intermediate")
    link = net.rows["L/L01053"]
    check(link["p"]["policy"] == "BLOCK_PENDING_TEST" and link["p"]["status"] == "HYPOTHESIS_ONLY",
          "lost prohibitions")
    map_change = dict(key="map/" + version + "/0", path=["p", "status"])
    downgraded = modified(net, {**map_change, "from": "applies", "to": "candidate"})
    check(numbers(execute(net, base)) == numbers(execute(downgraded, base)), "match activated")
    return dict(R010_6=rejection, address_fields=8, distinct_booking=True,
                blocked_wrong_resource=True, input_injection_rejected=True, match_inert=True)
