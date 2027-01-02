"""Finite-horizon plan protection. Every candidate replays the same steps and initial state."""
from research.transfer.reader import one
from research.transfer.algebra import check, canonical_number


def search(obj, request, history, simulate):
    actual, target, start, lead = [one(obj, role) for role in ("actual", "target", "start", "lead")]
    port = start.rsplit("/", 1)[1]
    days = len(history)
    duration = history[0][lead]
    check(duration is None or (duration >= 0 and duration.denominator == 1), "whole preparation days")
    check(all(step[lead] == duration for step in history), "one preparation time required")
    prep = int(duration) if duration is not None else None

    def score(series):
        pairs = [(step[actual], step[target]) for step in series]
        # A surplus in one period cannot make a late order on time.
        if any(a is None or b is None for a, b in pairs):
            return dict(total=None, firstMiss=None, fulfilment=None, loss=None)
        total = sum(a for a, _ in pairs)
        plan = sum(b for _, b in pairs)
        loss = sum(max(b - a, 0) for a, b in pairs)
        first = next((i for i, (a, b) in enumerate(pairs, 1) if a < b), None)
        return dict(total=total, firstMiss=first, fulfilment=total / plan if plan else None, loss=loss)

    def trial(day):
        assumptions = {**request["assumptions"], port: [day, "day"]}
        history = simulate(dict(request, assumptions=assumptions))
        check(all(t[start] == day and t[lead] == duration for t in history),
              "decision date or preparation overridden")
        return score(history)

    def clean(result):
        return {key: canonical_number(v) for key, v in result.items()}

    selected, off = score(history), trial(days + 1)
    result = dict(**clean(selected), needed=None, lastReceipt=None, readyBy=None, saveBy=None,
                  possible=None, bestLoss=None, nextTotal=None, atReadiness=None,
                  without=clean(off), alternatives={})
    if off["loss"] is None:
        return result
    if off["loss"] == 0:
        result.update(needed=False, possible=True, bestLoss=0)
        return result
    options = {i: trial(i) for i in range(1, days + 1)}
    result.update(needed=True, alternatives={str(i): clean(v) for i, v in options.items()})
    first = off["firstMiss"]
    result["atReadiness"] = canonical_number(options[first]["total"])
    if prep is not None:
        result["readyBy"] = first - prep
    if any(run["loss"] is None for run in options.values()):
        return result
    last = max((i for i, run in options.items() if run["loss"] == 0), default=None)
    result["lastReceipt"] = last
    if last is not None:
        result["nextTotal"] = canonical_number(options.get(last + 1, off)["total"])
    if prep is not None:
        if last is not None:
            result["saveBy"] = last - prep
        feasible = [run["loss"] for i, run in options.items() if i - prep >= 1]
        best = min([off["loss"], *feasible])
        result.update(possible=best == 0, bestLoss=canonical_number(best))
    return result


def sample_losses(lower, upper, threshold):
    """Interior witnesses and exact end points, including a boundary only if it belongs."""
    check(0 <= lower <= upper <= 1, "loss interval")
    anchors = sorted({lower, upper, min(upper, max(lower, threshold))})
    return sorted({*anchors, *((a + b) / 2 for a, b in zip(anchors, anchors[1:]))})


def dispatchable(config, day):
    """No advance reservation. Filter by dispatch BEFORE resolving access or competitors."""
    check(1 <= day <= config["days"], "outside order horizon")
    return dict(config, days=day, orders=[order for order in config["orders"] if order["start"] <= day])


def order_prefixes(config, schedule):
    """Answer each prefix using only orders eligible by then, including in a longer run.

    The historical scheduler resolves unknown competitors for the whole prefix.
    Only its last tick is valid for this query. Prior ticks were already settled.
    """
    daily = {who: [] for who in config["jobs"]}
    for day in range(1, config["days"] + 1):
        report = schedule(dispatchable(config, day))
        for who, rows in report["daily"].items():
            daily[who].append(rows[-1] if rows else None)
    totals = {who: None if None in rows else sum(row["output"] for row in rows)
              for who, rows in daily.items()}
    return dict(daily=daily, totals=totals)
