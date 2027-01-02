"""Execute typed mechanisms on the persisted rows alone. Keep a value-level audit trail."""
from datetime import timedelta
import re

from research.transfer.algebra import canonical_number, check, utc
from research.transfer.reader import one
from .contracts import day, identity, quantity, scalar
from .network import ports
from .operations import operate


def scenario(book, name):
    variant = book["runs"][name]
    check(variant.keys() <= {"only", "omit", "set", "on", "known", "days", "updates", "events"},
          ("scenario", name))
    given = book["assume"]
    selected = {k: given[k] for k in variant.get("only", given)}
    for k in variant.get("omit", []):
        del selected[k]
    selected.update(variant.get("set", {}))
    reports = [dict(book["events"][key], report=key) for key in variant.get("events", [])]
    return dict(case=book["case"], run=name, assumptions=selected, updates=variant.get("updates", []),
                reports=reports,
                **{k: variant.get(k, book[k]) for k in ("known", "on", "days")})


def current_inputs(net, keys, request, on):
    """Scenario revisions are causal. A later report cannot rewrite an earlier tick."""
    given, selected, observations = dict(request["assumptions"]), {}, {}
    cutoff = min(request["known"], on + "T23:59:59Z")
    for update in request.get("updates", []):
        check(set(update) == {"port", "since", "until", "known", "value"}, "update contract")
        check(day(update["since"]) < day(update["until"]), "empty interval")
        utc(update["known"])
        if not (update["since"] <= on < update["until"] and update["known"] <= cutoff):
            continue
        name = update["port"]
        check(name in keys and keys[name] not in net.producer, ("update port", name))
        check(observations.setdefault((name, update["known"]), update) == update,
              ("conflicting reports", name))
        previous = selected.get(name)
        if previous is None or previous["known"] < update["known"]:
            selected[name] = update
            given[name] = update["value"]
    return given, selected


def episodes(net, request, on):
    """Reports about one episode are evidence for a single flow, not extra flows."""
    case = request["case"]
    available = net.episodes[case]
    cutoff = min(request["known"], on + "T23:59:59Z")
    seen, current = {}, {}
    for report in request.get("reports", []):
        check(set(report) in ({"report", "episode", "known", "on", "value"},
                              {"report", "episode", "known", "on", "value", "port"}), "report contract")
        utc(report["known"])
        day(report["on"])
        if report["on"] > on or report["known"] > cutoff:
            continue
        port = report.get("port")
        if port is None:
            check(len(available) == 1, "explicit episode port required")
            port, = available
        check(port in available and all(isinstance(report[k], str) and report[k]
                                        for k in ("episode", "report")), "unbound episode")
        key = net.values[case][port]
        row = net.rows[key]
        amount = checked(row, quantity(report["value"], row["p"]["unit"]))
        uid = report["episode"]
        token = (key, uid)
        check(seen.setdefault(token, (report["on"], amount)) == (report["on"], amount),
              "conflicting episode")
        if report["on"] == on:
            item = current.setdefault(port, {}).setdefault(uid, dict(n=canonical_number(amount), reports=[]))
            item["reports"].append(report["report"])
    return current


def substitute(net, step, args, on, known):
    values = {}
    for port, x in ports(step, "in").items():
        unit = net.rows[x]["p"]["unit"]
        v = args[port]
        values[port] = v if v is None or unit == "bool" else dict(n=canonical_number(v), unit=unit)
    raw = net.apply(one(step, "program"), values, on, known)
    return {port: raw[port] for port in step["p"]["outputs"]}


def extract(quote, before, after):
    pattern = re.escape(before) + r"(\d+)" + re.escape(after)
    hits = re.findall(pattern, quote)
    return int(hits[0]) if len(hits) == 1 else None


def evaluate(net, step, args, on, known, tick):
    op, params = step["p"]["operator"], step["p"]["params"]
    proof, missing = {}, []
    if "need" in step["roles"]:
        key = one(step, "need")
        if not net.visible_need(key, known):
            return dict.fromkeys(step["p"]["outputs"]), proof, ["need or evidence not known or superseded"]
        proof["need"] = net.witness(key, on, known)
        if op == "notice":
            doc = one(step, "document")
            publication = net.rows[doc]["p"]["published"]
            proof["notice"] = dict(document=doc, published=publication, known=net.rows[doc]["p"]["known"])
            reported = publication <= on
            proof["upstream"] = net.path(one(step, "user"), on, known)
            value = None
            if reported and proof["need"]["active"]:
                value = net.rows[key]["p"]["meaning"]["schedule"]["value"]
            if value is None:
                missing.append("schedule outside effective period")
            return {"public": reported, "value": value}, proof, missing
        if not proof["need"]["active"]:
            return dict.fromkeys(step["p"]["outputs"]), proof, ["inactive need"]
        if op == "documented":
            doc = one(step, "document")
            quote = net.rows[key]["raw"]["evidence"][doc.split("/", 1)[1]]
            value = extract(quote, params["before"], params["after"])
            proof.update(document=doc, quote=quote)
            if value is None:
                return {"result": None}, proof, ["missing or ambiguous document quantity"]
            return {"result": value}, proof, missing
        if op == "point":
            doc = one(step, "document")
            publication = net.rows[doc]["p"]["published"]
            quote = net.rows[key]["raw"][params["field"]]
            point = extract(quote, *params["x"][:2])
            value = extract(quote, *params["y"][:2])
            proof.update(document=doc, published=publication, quote=quote, at=point,
                         precision=params["precision"], date_rule=params["available"])
            if not publication or len(publication) != 10 or point is None or value is None:
                return {"result": None}, proof, ["missing date or calibration point"]
            future = day(on) < day(publication)
            if future and args["counterfactual"] is not True:
                return {"result": None}, proof, ["asset outside attested period"]
            if args["at"] != point:
                return {"result": None}, proof, ["no matching calibration point"]
            proof["counterfactual"] = future
            return {"result": value}, proof, missing
    if op == "started":
        t = args["start"]
        check(t is None or (t >= 1 and t.denominator == 1), "positive start day required")
        return {"result": None if t is None else tick >= t}, {"tick": tick}, missing
    if op == "apply":
        proof["program"] = one(step, "program")
        if known < net.snapshot:
            missing.append("definition not yet available")
        return substitute(net, step, args, on, known), proof, missing
    return operate(op, args, params), proof, missing


def checked(row, raw):
    p = row["p"]
    value = scalar(raw, p["unit"])
    check(value is None or p["domain"] == "signed" or value >= 0, ("negative", p["measure"]))
    if value is not None and p["domain"] == "count":
        check(type(value) is not bool and value.denominator == 1, ("indivisible count", p["unit"]))
    if value is not None and p["domain"] == "positive_fraction":
        check(0 < value <= 1, "expected fraction in (0,1]")
    if value is not None and p["domain"] == "zero":
        check(value == 0, "expected zero baseline")
    return value


def delayed(step, current, history, on, start):
    days = step["p"]["params"]["days"]
    since = len(history) - days
    refs = ports(step, "in")
    if since < 0:
        key, at = refs["initial"], start.isoformat()
        value = history[0][0][key] if history else current[key]
    else:
        key, at = refs["value"], (start + timedelta(days=since)).isoformat()
        value = current[key] if days == 0 else history[since][0][key]
    missing = []
    if value is None:
        missing = [at + " " + key]
    return {"result": value}, dict(source=key, from_day=at, to_day=on, lag=days), missing


def trajectory(net, request, detail=True):
    case, known = request["case"], request["known"]
    start = day(request["on"])
    utc(known)
    check(case in net.questions and type(request["days"]) is int and request["days"] > 0, "case or horizon")
    keys = net.values[case]
    assumed = request["assumptions"]
    check(assumed.keys() <= keys.keys(), ("unknown input", sorted(assumed.keys() - keys.keys())))
    for name in assumed:
        check(keys[name] not in net.producer, ("cannot supply intermediate result", name))
    trace, history = [], []
    for offset in range(request["days"]):
        on = (start + timedelta(days=offset)).isoformat()
        given, revisions = current_inputs(net, keys, request, on)
        pulses = episodes(net, request, on)
        current, sources, reasons, steps = {}, {}, {}, []
        for name, key in sorted(keys.items()):
            if key in net.producer:
                continue
            row = net.rows[key]
            value = quantity(given[name], row["p"]["unit"]) if name in given else None
            current[key] = checked(row, value)
            sources[key] = "scenario" if value is not None else "unknown"
            if name in revisions:
                sources[key] = revisions[name]
            if name in pulses:
                sources[key] = dict(mode="scenario", pattern=net.episodes[case][name],
                                    background=canonical_number(value), episodes=pulses[name])
                amounts = [scalar(item["n"], row["p"]["unit"]) for item in pulses[name].values()]
                value = None if value is None or None in amounts else value + sum(amounts)
                current[key] = checked(row, value)
            if value is None:
                reasons[key] = [key]
        for mechanism in net.order[case]:
            step = net.rows[mechanism]
            ins, outs = ports(step, "in"), ports(step, "out")
            if step["p"]["operator"] == "lag":
                result, proof, missing = delayed(step, current, history, on, start)
            else:
                values = {port: current[x] for port, x in ins.items()}
                result, proof, missing = evaluate(net, step, values, on, known, offset + 1)
            check(result.keys() == outs.keys(), ("output", mechanism))
            for port, x in outs.items():
                current[x] = checked(net.rows[x], result[port])
                sources[x] = mechanism
                if current[x] is None:
                    used = list(ins.values())
                    if step["p"]["operator"] == "choose" and current[used[0]] is not None:
                        used = [used[1] if current[used[0]] else used[2]]
                    causes = sorted({why for k in used for why in reasons.get(k, [])})
                    reasons[x] = missing or causes or ["undefined at " + mechanism]
            if detail:
                steps.append(dict(key=mechanism, operator=step["p"]["operator"], inputs=ins, outputs=outs,
                                  mode=step["p"]["mode"], proof=proof))
        history.append((current, reasons))
        if not detail:
            continue
        trace.append(dict(on=on, steps=steps, values={
            name: dict(key=k, address=identity(net.rows, net.rows[k], on), source=sources[k],
                       unit=net.rows[k]["p"]["unit"], n=canonical_number(current[k]),
                       missing=reasons.get(k, [])) for name, k in sorted(keys.items())}))
    return trace, [values for values, _ in history]


def execute(net, request):
    trace, history = trajectory(net, request)
    result = dict(request=request, days=trace, activated_links=[], probability=None)
    objective = net.objectives.get(request["case"])
    if objective:
        from .planning import search
        result["objective"] = objective
        result["plan"] = search(net.rows[objective], request, history,
                                lambda variant: trajectory(net, variant, detail=False)[1])
    return result


def numbers(trace, tick=-1):
    values = {name: x["n"] for name, x in trace["days"][tick]["values"].items()}
    if tick == -1 and "plan" in trace:
        check(not values.keys() & trace["plan"].keys(), "ambiguous summary name")
        values.update(trace["plan"])
    return values
