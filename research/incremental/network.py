"""Read G and derive a typed execution order. No access to import files or case definitions."""
from collections import defaultdict
from graphlib import TopologicalSorter

from research.transfer.algebra import check, validate
from research.transfer.reader import one
from .contracts import Knowledge, identity
from .measurement import index_revision
from .operations import check_units


def ports(row, side):
    return {name: one(row, side + "." + name) for name in row["p"][side + "puts"]}


def validate_application(net, step, inputs, outputs):
    rows = net.rows
    check(one(step, "program") not in net.revised, "reviewed substitution requires its measurement frame")
    program = rows[one(step, "program")]
    check(program["op"] == "bind" and one(program, "subject").startswith(("E/", "B/")), "blocked source")
    spec = net.specification(one(step, "program"))
    validate(spec)
    check(inputs.keys() <= spec["in"].keys() and outputs.keys() <= spec["types"].keys(), "program port")
    variables = {}
    bound = {}
    for name, key in ports(step, "in").items():
        x = rows[key]
        unit = spec["in"][name]
        variable, sep, suffix = unit.partition("/")
        if variable.startswith("?"):
            actual = inputs[name]
            if sep:
                check(actual.endswith("/" + suffix), ("unit suffix", name))
                actual = actual[:-(len(suffix) + 1)]
            unit = variables.setdefault(variable, actual) + sep + suffix
        check(unit == inputs[name], ("unit", name, inputs[name], unit))
        if name in spec["parts"]:
            template = one(program, name)
            check(x["roles"].get("template") == [template], ("unbound X", name))
            domain = (one(x, "owner"), x["p"]["place"], x["p"]["window"], x["p"]["base"])
            check(bound.setdefault(template, domain) == domain, ("incomparable series", name))
    for name, unit in outputs.items():
        check(spec["types"][name] == unit, ("program output", name, unit))


class Network(Knowledge):
    def __init__(self, data):
        check(data["schema"] == "X009/1", "X009 graph required")
        super().__init__(data["facts"], data["snapshot"])
        self.data = data
        self.values, self.steps, self.order = defaultdict(dict), defaultdict(dict), {}
        self.producer, self.consumers, self.questions, self.objectives = {}, defaultdict(list), {}, {}
        self.issuers = {}
        self.episodes = defaultdict(dict)
        for key, row in self.rows.items():
            if row["p"].get("origin") != "X009":
                continue
            if row["op"] == "revision":
                index_revision(self, key)
                continue
            kind, case, *name = key.split("/")
            check(kind in ("question", "actor", "value", "step", "objective") and
                  row["op"] == ("ref" if kind in ("actor", "question") else kind), ("type", key))
            for role, targets in row["roles"].items():
                check(isinstance(targets, list) and targets and len(set(targets)) == len(targets)
                      and (role == "context" or len(targets) == 1)
                      and all(t in self.rows for t in targets), ("reference", key, role))
            if kind == "question":
                check(not name and set(row["roles"]) == {"context"}, key)
                self.questions[case] = key
                continue
            check(len(name) == 1 and one(row, "question") == "question/" + case, ("group", key))
            if kind == "actor":
                check(set(row["roles"]) == {"question"}, ("actor roles", key))
            if kind == "value":
                self.values[case][name[0]] = key
            if kind == "step":
                self.steps[case][name[0]] = key
            if kind == "objective":
                check(case not in self.objectives, ("multiple objectives", case))
                self.objectives[case] = key
        addresses = {}
        for case in sorted(self.questions):
            for key in self.values[case].values():
                x = self.rows[key]
                roles = {"question", "owner"}
                if "template" in x["roles"]:
                    roles.update(("template", "definition"))
                if "pattern" in x["roles"]:
                    roles.add("pattern")
                    pattern = one(x, "pattern")
                    check(pattern.startswith("E/") and self.rows[pattern]["raw"]["Node_Kind"] == "PRIMARY_EVENT"
                          and x["p"]["unit"] != "bool", ("episode source", key))
                    self.episodes[case][key.rsplit("/", 1)[1]] = pattern
                check(set(x["roles"]) == roles, ("value roles", key))
                check(x["p"]["domain"] in ("signed", "nonnegative", "count", "zero", "positive_fraction"),
                      ("domain", key))
                sig = identity(self.rows, x, "day")
                check(addresses.setdefault(sig, key) == key, ("duplicate series", key, addresses[sig]))
            for key in self.steps[case].values():
                self.validate_step(key, case)
            check(not any(self.values[case][x] in self.producer for x in self.episodes[case]),
                  "episode cannot replace a calculated result")
            dependencies = {}
            for k in sorted(self.steps[case].values()):
                r = self.rows[k]
                sources = ports(r, "in")
                # Only a strictly earlier tick cuts an instantaneous cycle.
                if r["p"]["operator"] == "lag" and r["p"]["params"]["days"] > 0:
                    del sources["value"]
                dependencies[k] = sorted({self.producer[x] for x in sources.values() if x in self.producer})
            self.order[case] = tuple(TopologicalSorter(dependencies).static_order())
            if case in self.objectives:
                obj = self.rows[self.objectives[case]]
                check(obj["p"]["rule"] == "full_plan/1" and
                      set(obj["roles"]) == {"question", "actual", "target", "start", "lead"}, "plan roles")
                units = {}
                for port in ("actual", "target", "start", "lead"):
                    x = one(obj, port)
                    check(x in self.values[case].values(), ("objective binding", port))
                    units[port] = self.rows[x]["p"]["unit"]
                check(units["actual"] == units["target"] != "bool" and units["start"] == units["lead"] == "day"
                      and one(obj, "start") not in self.producer and one(obj, "actual") in self.producer,
                      "objective units or binding")

    def validate_step(self, key, case):
        r = self.rows[key]
        roles, p = r["roles"], r["p"]
        op, params = p["operator"], p["params"]
        required = {"question"}
        ins, outs = ports(r, "in"), ports(r, "out")
        check(outs and len(ins) == len(p["inputs"]) and len(outs) == len(p["outputs"]), ("arity", key))
        for side, refs in (("in", ins), ("out", outs)):
            for name, x in refs.items():
                required.add(side + "." + name)
                check(x in self.values[case].values(), ("value", key, x))
                if side == "out":
                    check(x not in self.producer, ("multiple writers", x))
                    self.producer[x] = key
                else:
                    self.consumers[x].append(key)
        if "need" in roles:
            check(op != "lag", ("a lag cannot silently bypass a need", key))
            required.update(("user", "need", "resource"))
            need = self.rows[one(r, "need")]
            check(need["op"] == "needs" and need["p"]["status"] == "confirmed" and
                  one(r, "user") in need["roles"]["user"] and one(r, "resource") == one(need, "input"),
                  ("unconfirmed participant", key))
        inputs = {a: self.rows[x]["p"]["unit"] for a, x in ins.items()}
        outputs = {a: self.rows[x]["p"]["unit"] for a, x in outs.items()}
        if op == "notice":
            required.add("document")
            check(not inputs and "need" in roles and p["mode"] == "record" and
                  one(r, "document") in need["roles"]["evidence"], ("schedule evidence", key))
            schedule = need["p"]["meaning"]["schedule"]
            check(outputs == {"public": "bool", "value": schedule["unit"]} and
                  one(self.rows[outs["value"]], "owner") == one(r, "resource") and
                  params == {k: schedule[k] for k in ("pool", "category")}, ("schedule scope", key))
        elif op == "documented":
            required.add("document")
            check("need" in roles and not inputs and p["mode"] == "record" and
                  one(r, "document") in need["roles"]["evidence"] and
                  set(params) == {"before", "after", "unit"} and outputs == {"result": params["unit"]}
                  and params["before"] and params["after"], ("quoted parameter", key))
        elif op == "point":
            required.add("document")
            check("need" in roles and one(r, "document") in need["roles"]["evidence"]
                  and set(params) == {"field", "x", "y", "available", "precision"}
                  and params["field"] in ("limit", "use")
                  and params["available"] == "publication_lower_bound"
                  and params["precision"] in ("nominal", "approximate")
                  and all(len(params[k]) == 3 and all(params[k]) for k in ("x", "y"))
                  and inputs == {"at": params["x"][2], "counterfactual": "bool"}
                  and outputs == {"result": params["y"][2]}, ("conditional point", key))
        elif op == "started":
            check(not params and inputs == {"start": "day"} and outputs == {"result": "bool"},
                  ("start day", key))
        elif op == "lag":
            check(set(inputs) == {"value", "initial"} and set(outputs) == {"result"}
                  and inputs["value"] == inputs["initial"] == outputs["result"]
                  and set(params) == {"days"} and type(params["days"]) is int and params["days"] >= 0,
                  ("lag contract", key))
        elif op == "apply":
            required.add("program")
            check(not params, ("program parameters", key))
            validate_application(self, r, inputs, outputs)
        else:
            check_units(op, inputs, outputs, params)
        if op in ("capacity", "pool"):
            # An unlimited number of steps can *read* this X. Only one step
            # can partition it. A later allocation needs its own residual.
            budget = ins["limit" if op == "capacity" else "budget"]
            check(budget not in self.issuers, ("multiple issuers", budget, key))
            self.issuers[budget] = key
        check(set(roles) == required and (op in ("notice", "documented") or p["mode"] == "scenario"),
              ("roles", key))
