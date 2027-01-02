"""Measure actual transfer separately from reachability. Only runs AFTER independent execution."""
from collections import defaultdict, deque

from research.transfer.algebra import check, canonical_number
from research.transfer.storage import load
from .compile import HERE
from .contracts import scalar
from .runtime import evaluate


def observations(trace):
    return {(index, item["key"]): item for index, day in enumerate(trace["days"], 1)
            for item in day["values"].values()}


def inputs(step, index, days, obs):
    """Resolve actual tick for lag. Do not credit an unselected or suppressed branch."""
    op, proof, ins = step["operator"], step["proof"], step["inputs"]
    if op == "lag":
        tick = days[proof["from_day"]]
        x = proof["source"]
        name = "initial" if index <= proof["lag"] else "value"
        result = step["outputs"]["result"]
        check(ins[name] == x and tick == max(1, index - proof["lag"])
              and obs[tick, x]["n"] == obs[index, result]["n"], ("lag evidence", index, step))
        return {name: (tick, x)}
    active = {name: (index, x) for name, x in ins.items()}
    if op in ("choose", "when", "allow"):
        flag = obs[active["0"]]["n"]
        if op == "choose" and flag is not None:
            del active["2" if flag else "1"]
        elif op != "choose" and flag is False:
            del active["1"]
    return active


def transfers(net, traces):
    """The unit of the first count is a distinct series. The last count is a port at a tick."""
    counts = {}
    for case, names in net.values.items():
        xs = set(names.values())
        written = xs & net.producer.keys()
        shared = {x for x in written if set(net.consumers.get(x, [])) - {net.producer[x]}}
        read, alone, ports = set(), set(), 0
        for trace in traces:
            if trace["request"]["case"] != case or "error" in trace:
                continue
            check(not trace["activated_links"] and trace["probability"] is None, "automatic inference")
            obs = observations(trace)
            days = {d["on"]: i for i, d in enumerate(trace["days"], 1)}
            for i, day in enumerate(trace["days"], 1):
                for step in day["steps"]:
                    refs = inputs(step, i, days, obs)
                    if all(obs[i, key]["n"] is None for key in step["outputs"].values()):
                        continue
                    for loc in refs.values():
                        t, key = loc
                        if key in shared and obs[loc]["n"] is not None and net.producer[key] != step["key"]:
                            check(obs[t, key]["source"] == net.producer[key], ("wrong producer", loc))
                            ports += 1
                            read.add(key)
                            if trace["request"]["run"] == "records":
                                alone.add(key)
        counts[case] = dict(series=len(xs), template_bindings=sum("template" in net.rows[x]["roles"] for x in xs),
                            written=len(written), shared=len(shared), read=len(read), record_reads=len(alone),
                            port_uses=ports, not_read=sorted(shared - read))
    return counts


def sensitive(net, step, tick, on, known, obs, alt, output, port):
    """Local diagnostic only. Replace a single operand at one endpoint of the contrast.
    No modified intermediate value ever enters a scenario or is propagated downstream.
    """
    if step["operator"] == "lag":
        return True  # inputs() has already verified the exact copied source and day.
    row = net.rows[step["key"]]
    for current, other in ((obs, alt), (alt, obs)):
        args = {}
        for name, key in step["inputs"].items():
            item = (other if name == port else current)[tick, key]
            args[name] = scalar(item["n"], item["unit"])
        outputs, _, _ = evaluate(net, row, args, on, known, tick)
        changed = canonical_number(outputs[output])
        actual = current[tick, step["outputs"][output]]["n"]
        if changed is not None and changed != actual:
            return True
    return False


def differences(net, control, experiment, before, after):
    """Build a temporary index of *observed* changes, never a source of execution."""
    days = {d["on"]: i for i, d in enumerate(experiment["days"], 1)}
    known = experiment["request"]["known"]
    changed = {key for key, x in before.items()
               if x["n"] is not None and after[key]["n"] is not None and x["n"] != after[key]["n"]}
    edges = defaultdict(list)
    for i, day in enumerate(experiment["days"], 1):
        reference = control["days"][i - 1]
        check(day["on"] == reference["on"], "different dates")
        for step, prior in zip(day["steps"], reference["steps"]):
            check(step["key"] == prior["key"], "different operations")
            sources = inputs(prior, i, days, before)
            sources.update(inputs(step, i, days, after))
            for name, source in sorted(sources.items()):
                if source not in changed:
                    continue
                for out, key in sorted(step["outputs"].items()):
                    target = i, key
                    if target in changed and sensitive(net, step, i, day["on"], known, before, after, out, name):
                        edges[source].append((target, dict(step=step["key"], port=name, result=out)))
    return edges


def path(edges, start, end):
    back, queue = {start: None}, deque([start])
    while queue and end not in back:
        source = queue.popleft()
        for target, proof in edges[source]:
            if target not in back:
                back[target] = source, proof
                queue.append(target)
    check(end in back, ("no sensitive path", start, end))
    result = []
    while end != start:
        prior, proof = back[end]
        result.append((end, proof))
        end = prior
    return result[::-1]


def contrast(net, runs, copies, case, spec):
    """Compare a declared exogenous change, its control, a response and the record-only run."""
    label, name, action = (spec[k] for k in ("control", "run", "action"))
    trial, records, response = (runs[case, k] for k in (name, "records", action))
    change = not isinstance(label, str)
    base = copies[case][label["mutation"]] if change else runs[case, label]
    req, ref = trial["request"], base["request"]
    choice = response["request"]
    offered, taken = req["assumptions"], choice["assumptions"]
    check(offered.keys() == taken.keys() and all(choice[k] == req[k] for k in req if k not in ("assumptions", "run")),
          ("action changed context", case))
    differences_in_action = [k for k in offered if offered[k] != taken[k]]
    check(len(differences_in_action) == 1, ("action must change one input", case))
    lever, = differences_in_action
    driver, start, low, high = spec["driver"]
    effect, end, expected, affected, compensated = spec["outcome"]
    for field in ("on", "known", "days", "updates", "case"):
        check(req[field] == ref[field], ("non-comparable requests", field))
    if change:
        check(req == ref, "mutation must leave all assumptions unchanged")
    elif req["reports"] != ref["reports"]:
        check(req["assumptions"] == ref["assumptions"] and not ref["reports"] and len(req["reports"]) == 1
              and list(net.episodes[case]) == [driver], "not a single episode")
    else:
        a, b = req["assumptions"], ref["assumptions"]
        check(a.keys() == b.keys() and [k for k in a if a[k] != b[k]] == [driver], "not a single change")
    check(not any(records["request"][k] for k in ("assumptions", "updates", "reports")), "record contamination")
    xs = net.values[case]
    before, after = observations(base), observations(trial)
    source, target = (start, xs[driver]), (end, xs[effect])
    check([s[source]["n"] for s in (before, after)] == [low, high], ("driver", case))
    values = [s[target]["n"] for s in (before, after, observations(response), observations(records))]
    check(values == [expected, affected, compensated, None], ("client contrast", case, values))
    edges = differences(net, base, trial, before, after)
    route = [(source, {})]
    for loc in [*((tick, xs[k]) for k, tick in spec["through"]), target]:
        route.extend(path(edges, route[-1][0], loc))
    proof = []
    for loc, via in route:
        tick, key = loc
        item = after[loc]
        check(item["address"] == before[loc]["address"], ("incomparable address", key))
        proof.append(dict(value=key, day=tick, on=trial["days"][tick-1]["on"], unit=item["unit"],
                          control=before[loc]["n"], run=item["n"], **via))
    return dict(control=label, run=name, action=action, lever=lever, change=[offered[lever], taken[lever]],
                effect=effect, day=end, unit=after[target]["unit"],
                control_value=expected, run_value=affected, action_value=compensated, records=values[-1],
                known=req["known"], hops=len(proof)-1, path=proof)


def inspect_transmission(net, traces, copies):
    specs = load(HERE / "contrasts.json")
    runs = {(t["request"]["case"], t["request"]["run"]): t for t in traces}
    check(set(specs) == net.questions.keys() and len(runs) == len(traces), "missing contrasts")
    return dict(transfers=transfers(net, traces),
                contrasts={case: contrast(net, runs, copies, case, spec) for case, spec in specs.items()})
