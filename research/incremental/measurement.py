"""Read-only substitutions and composition of reviewed measurement programs."""
from research.transfer.algebra import check, validate, utc
from research.transfer.reader import one


def index_revision(net, key):
    r = net.rows[key]
    p = r["p"]
    subject = one(r, "subject")
    check(key == "revision/" + subject and subject.startswith("E/") and subject in net.rows and
          p["permission"] == "substitution_only" and p["replace"], ("revision", key))
    edge = p["connect"]
    roles = {"subject", *p["replace"]}
    if edge:
        roles.add(edge["source"])
    check(set(r["roles"]) == roles, ("revision roles", key))
    for name, program in p["replace"].items():
        target = one(r, name)
        old = net.rows[target]
        check(old["op"] == "bind" and one(old, "subject") == subject and target not in net.revised
              and program["rule"] == p["rule"], ("program link", target))
        validate(program)
        net.revised[target] = (key, name)
    if edge:
        source = net.rows[one(r, edge["source"])]
        check(source["op"] == "bind" and one(source, "subject") == subject and
              set(edge["targets"]) == set(p["replace"]) and set(edge["ports"]) == {"base", "now"} and
              source["p"]["types"][edge["field"]] == edge["unit"] and
              all(p["replace"][target]["in"][port] == edge["unit"]
                  for target in edge["targets"] for port in edge["ports"]), ("typed connection", key))


def measure(net, subject, query):
    """Use one explicitly declared comparison frame. No automatic admission for a definition."""
    on, known = query["on"], query["known"]
    key = "revision/" + subject
    r = net.rows[key]
    edge = r["p"]["connect"]
    if not edge:
        check(set(query) == {"on", "known", "inputs"}, "unknown measurement")
        name, = r["p"]["replace"]
        return net.apply(one(r, name), query["inputs"], on, known)
    check(set(query) <= {"on", "known", "reading", "series", *edge["ports"], *edge["targets"]},
          "unknown measurement")
    if query.get("reading") != edge["reading"]:
        return {"result": None, "reason": "confirm comparable subset and population"}
    frame = query["series"]
    check(set(frame) == {"owner", "place", "basis", "version", "unit", "period"} and
          all(isinstance(v, str) and v.strip() and not v.startswith("?") for v in frame.values()),
          "one comparable series required")
    values, levels = {}, {}
    for port in edge["ports"]:
        raw = query[port]
        check(all(item is None or item["unit"] == frame["unit"] for item in raw.values()),
              "incomparable base and current units")
        levels[port] = net.apply(one(r, edge["source"]), raw, on, known)
        level = levels[port][edge["field"]]
        values[port] = None if level is None else {"n": level, "unit": edge["unit"]}
    result = dict(levels=levels, series=frame, revision=key)
    for name in edge["targets"]:
        extra = query.get(name, {})
        check(not extra.keys() & values.keys(), "cannot inject levels")
        for stamp in ("baseline_known", "release"):
            if extra.get(stamp) is not None:
                check(utc(extra[stamp]) <= utc(known), "future measurement")
        result[name] = net.apply(one(r, name), dict(extra, **values), on, known)
    return result
