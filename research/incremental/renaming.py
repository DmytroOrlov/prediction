"""Metamorphic audit. Change addresses, preserve roles. Never write the diagnostic copy to disk."""
from collections import Counter

from research.transfer.algebra import check
from research.transfer.reader import one, space, stable
from .network import Network
from .play import play


def renamed(net):
    """Opaque local names and old participant addresses. Preserve raw citations and effective dates."""
    names, selected = {}, set()
    cases = {case: f"q{i}" for i, case in enumerate(sorted(net.questions))}
    for key, row in net.rows.items():
        if row["p"].get("origin") != "X009" or row["op"] == "revision":
            continue
        kind, case, *tail = key.split("/")
        prefix = kind + "/" + cases[case]
        names[key] = prefix + (f"/n{len(names)}" if tail else "")
        for refs in row["roles"].values():
            selected.update(k for k in refs if space(k) in ("E", "L", "B", "test", "object", "X"))
    for key in sorted(selected):
        if space(key) == "test":
            selected.add(one(net.rows[key], "subject"))
        if space(key) == "B":
            selected.update(net.versions[stable(key)])
    bases = {}
    for k in sorted(selected):
        suffix = k[len(stable(k)):]
        prefix = bases.setdefault(stable(k), f"{space(k)}/r{len(bases)}")
        names[k] = prefix + suffix
    rows = {}
    for key, row in net.rows.items():
        roles = row["roles"]
        if any(x in names for keys in roles.values() for x in keys):
            row = dict(row, roles={k: [names.get(x, x) for x in refs] for k, refs in roles.items()})
        rows[names.get(key, key)] = row
    check(len(rows) == len(net.rows), "renaming collision")
    return Network(dict(net.data, facts=rows)), names, cases


def check_renaming(net, traces):
    renamed_net, names, cases = renamed(net)
    successes = 0
    for trace in traces:
        request = trace["request"]
        case = request["case"]
        lookup = {k: names[v].rsplit("/", 1)[1] for k, v in net.values[case].items()}

        def change_port(item):
            return dict(item, port=lookup[item["port"]]) if "port" in item else item

        renumbered = dict(request, case=cases[case], run="anonymous",
                          assumptions={lookup[k]: v for k, v in request["assumptions"].items()},
                          updates=list(map(change_port, request["updates"])),
                          reports=list(map(change_port, request["reports"])))
        other = play(renamed_net, renumbered)
        check(other.get("error") == trace.get("error") and other.get("plan") == trace.get("plan")
              and len(other.get("days", [])) == len(trace.get("days", [])), ("name dispatch", case))
        for before, after in zip(trace.get("days", []), other.get("days", [])):
            check(before["on"] == after["on"], "date dispatch")
            for k, v in before["values"].items():
                result = after["values"][lookup[k]]
                check(v["unit"] == result["unit"] and type(v["n"]) is type(result["n"]) and v["n"] == result["n"],
                      ("name-dependent value", request["run"], k))
        successes += 1
    return dict(requests=successes, changed_addresses=Counter(map(space, names)), questions=len(cases))
