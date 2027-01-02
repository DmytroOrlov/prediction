"""Compile human-readable additions once, into roles of the *same* saved G."""
from pathlib import Path

from research.transfer.algebra import check
from research.transfer.reader import one
from research.transfer.storage import load, stamp
from .revisions import corrections

HERE = Path(__file__).resolve().parent
CASES = HERE / "cases"
BASE = "c2402b975b0fce97034772105d44ea5b302d74d64db1e7fd8edf9decb2eabef5"


def ports(spec):
    if isinstance(spec, str):
        return {"result": spec}
    if isinstance(spec, list):
        return {str(i): v for i, v in enumerate(spec)}
    return spec


def extend(rows, source):
    case = source["case"]
    root = "question/" + case

    def key(kind, name):
        check(name and "/" not in name, ("local name", name))
        return f"{kind}/{case}/{name}"

    def put(k, op, roles, **props):
        check(k not in rows, ("duplicate", k))
        rows[k] = dict(op=op, roles=roles, p=dict(origin="X009", **props))

    put(root, "ref", {"context": source["context"]}, label=source["question"], version=source["version"])
    for name, label in source["actors"].items():
        put(key("actor", name), "ref", {"question": [root]}, label=label)
    for name, declaration in source["values"].items():
        unit, measure, *supplied = declaration
        options = dict(supplied[0]) if supplied else {}
        owner = options.pop("owner", source["owner"])
        roles = dict(question=[root], owner=[owner if "/" in owner else key("actor", owner)])
        props = dict(unit=unit, measure=measure, window="day", place=source["place"],
                     base=source["base"], version=source["version"], domain="nonnegative")
        if "episode" in options:
            roles["pattern"] = [options.pop("episode")]
        if "bind" in options:
            definition, part = options.pop("bind")
            template = one(rows[definition], "quantity." + part)
            roles.update(definition=[definition], template=[template])
            props.update(scope=rows[definition]["p"]["scope"], part=part)
        check(len(supplied) <= 1 and options.keys() <= {"base", "place", "window", "version", "domain"},
              ("X options", name, options))
        props.update(options)
        put(key("value", name), "value", roles, **props)
    for rule in source["rules"]:
        r = dict(rule)
        outputs, inputs = ports(r.pop("out")), ports(r.pop("in", {}))
        roles = dict(question=[root])
        for prefix, mapping in (("in.", inputs), ("out.", outputs)):
            for role, name in mapping.items():
                roles[prefix + role] = [key("value", name)]
        if "need" in r:
            need, user, resource = r.pop("need")
            versions = [k for k in rows if k.startswith(need + "@")] if "@" not in need else [need]
            check(len(versions) == 1, ("specify exact version", need))
            roles.update(need=versions, user=[user], resource=[resource])
        for role in ("document", "program"):
            if role in r:
                roles[role] = [r.pop(role)]
        name = r.pop("name", next(iter(outputs.values())))
        put(key("step", name), "step", roles, operator=r.pop("do"), inputs=list(inputs),
            outputs=list(outputs), params=r.pop("params", {}), mode=r.pop("mode", "scenario"))
        check(not r, ("unknown rule property", name, r))
    if "objective" in source:
        roles = {role: [key("value", x)] for role, x in source["objective"].items()}
        put(key("objective", "plan"), "objective", dict(roles, question=[root]), rule="full_plan/1")


def upgrade(data, models=None):
    check(data["schema"] == "X008/1" and stamp(data) == BASE, "wrong source graph")
    data.update(schema="X009/1", baseline=BASE)
    for path in sorted(CASES.glob("*/model.json")) if models is None else models:
        extend(data["facts"], load(path))
    for key, row in corrections(data["facts"]):
        check(key not in data["facts"], ("revision collision", key))
        data["facts"][key] = row
    return data
