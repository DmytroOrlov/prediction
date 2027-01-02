"""Reproducible search boundary and usage index. Read-only, excluded from the isolated run."""
from collections import defaultdict
import json
import re

from research.transfer.algebra import check
from research.transfer.reader import one, space
from research.transfer.storage import load
from .compile import HERE


def selected(net, case, trace):
    """Where input records actually enter. Include pure context and explanatory upstream roles."""
    uses = defaultdict(list)
    root = net.questions[case]
    for key in net.rows[root]["roles"]["context"]:
        uses[key].append("context")
    for key in net.values[case].values():
        row = net.rows[key]
        for role in ("owner", "definition", "pattern"):
            if role in row["roles"]:
                name = one(row, role)
                if not name.startswith("actor/"):
                    uses[name].append(role + " " + key)
    for key in net.steps[case].values():
        row = net.rows[key]
        for role in ("need", "resource", "user", "document", "program"):
            if role not in row["roles"]:
                continue
            source = one(row, role)
            if role == "program":
                uses[one(net.rows[source], "subject")].append(source + " " + key)
            else:
                uses[source].append(role + " " + key)
    for step in trace["days"][0]["steps"]:
        for item in step["proof"].get("upstream", []):
            uses[item["key"]].append("upstream " + step["key"])

    def describe(key):
        r = net.rows[key]
        p, roles = r["p"], r["roles"]
        evidence = roles.get("evidence", [])
        result = dict(operator=r["op"], known=p["known"], use=sorted(uses[key]), evidence=evidence)
        for field in ("status", "since", "until", "policy", "published", "label", "stage", "condition"):
            if field in p:
                result[field] = p[field]
        for role in ("user", "input", "x", "y", "state", "target", "root"):
            if role in roles:
                result[role] = roles[role]
        if space(key) == "L":
            check(uses[key] == ["context"], ("link used beyond context", key))
        if space(key) == "B":
            result["documents"] = {d: {k: net.rows[d]["p"][k] for k in ("published", "known", "label")}
                                   for d in evidence}
        return result
    return {key: describe(key) for key in sorted(uses)}


def sources(net, traces):
    queries = load(HERE / "searches.json")
    check(set(queries) == net.questions.keys(), "incomplete search")
    records = {t["request"]["case"]: t for t in traces if t["request"]["run"] == "records"}
    corpus = {k: json.dumps(r["raw"], ensure_ascii=False, sort_keys=True) for k, r in net.rows.items()
              if space(k) in ("B", "object")}
    labels = {k: r["p"]["label"] for k, r in net.rows.items() if space(k) == "E"}
    links = {k: {x for role in ("x", "y", "state", "target", "root", "left", "right", "via")
                 for x in r["roles"].get(role, [])} for k, r in net.rows.items() if space(k) == "L"}
    check((len(labels), len(links), len(corpus)) == (15136, 15437, 328), "search source size")

    def hits(data, rule):
        pattern = re.compile(rule, re.I)
        return sorted(k for k, v in data.items() if pattern.search(v))

    out = {}
    for case, q in queries.items():
        source = selected(net, case, records[case])
        seeds = {k[0] + "/" + k for k in q["seeds"]}
        check(seeds <= source.keys(), ("missing seed", case))
        adjacent = sorted(k for k, ends in links.items() if seeds & ends)
        matches = sorted(k for k, r in net.rows.items() if r["op"] == "match" and
                         one(r, "concept") in seeds)
        found = {"labels": hits(labels, q["labels"]), "links": adjacent, "m1": hits(corpus, q["m1"])}
        if "strict" in q:
            found["strict"] = hits(corpus, q["strict"])
            check(not matches and not found["strict"] and not any(k.startswith("B/") for k in source),
                  ("revisit missing dependency", case))
        out[case] = dict(query=q, selected=source, matches_on_seeds=matches, found=found,
                         outside=sorted(set().union(*found.values()) - source.keys()))
    return out
