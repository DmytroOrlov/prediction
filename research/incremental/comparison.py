"""Post-run checks of both source namespaces. No evidence in this file selects a calculation."""
from collections import Counter, defaultdict, deque
from itertools import product

from research.transfer.algebra import check
from research.transfer.reader import CORE, one, signature_counts, space, stable
from research.transfer.storage import load, stamp
from .compile import HERE
from .contracts import Knowledge
from .network import ports


def inventory(rows):
    """Count original namespaced identifiers, original versions and individual role targets."""
    counts, identifiers = defaultdict(Counter), defaultdict(set)
    for k, r in rows.items():
        name = space(k)
        if name not in CORE:
            continue
        identifiers[name].add(stable(k))
        counts[name].update(versions=1, raw=int("raw" in r), roles=sum(map(len, r["roles"].values())),
                            evidence=len(r["roles"].get("evidence", [])))
    for name, keys in identifiers.items():
        counts[name]["ids"] = len(keys)
    totals = sum(counts.values(), Counter())
    check(totals["versions"] == totals["raw"] == 32227 and totals["ids"] == 32214, "source keys")
    return dict(by_namespace=counts, totals=totals)


def topology(rows, snapshot):
    """The R-010 denominator and traversal. Never execute the resulting paths."""
    seen = Knowledge(rows, snapshot)
    latest = {seen.latest(k, snapshot) for k in seen.versions}
    confirmed = {k for k in latest if k and rows[k]["op"] == "needs" and rows[k]["p"]["status"] == "confirmed"}
    roots, parents = set(), defaultdict(set)
    hits, narrow, matches, sources = set(), set(), Counter(), set()
    blocked = 0
    for key, row in rows.items():
        if key.startswith("E/") and row["raw"]["Node_Kind"] == "PRIMARY_EVENT":
            roots.add(key)
        if key.startswith("L/"):
            check(row["p"]["policy"] == "BLOCK_PENDING_TEST" and row["p"]["status"] == "HYPOTHESIS_ONLY",
                  ("lost prohibition", key))
            blocked += 1
        if row["op"] == "cause":
            x, y = one(row, "x"), one(row, "y")
            sources.add(x)
            parents[y].add(x)
        if row["op"] != "match":
            continue
        check(row["p"]["executable"] is False, ("executable match", key))
        status = row["p"]["status"]
        matches[status] += 1
        if status == "applies":
            target = one(row, "concept")
            hits.add(target)
            if one(row, "case") in confirmed:
                narrow.add(target)

    def upstream(targets):
        distances, todo = dict.fromkeys(targets, 0), deque(sorted(targets))
        while todo:
            k = todo.popleft()
            for parent in sorted(parents[k] - distances.keys()):
                distances[parent] = 1 + distances[k]
                todo.append(parent)
        return dict(targets=sorted(targets), primary_min_hops={k: distances[k] for k in sorted(roots & distances.keys())})

    return dict(primary=len(roots), outgoing_cause=len(roots & sources), blocked=blocked, matches=matches,
                all_applies=upstream(hits), latest_needs_only=upstream(narrow),
                multiversion=sum(len(v) > 1 for v in seen.versions.values()),
                latest_status=Counter(rows[k]["p"]["status"] for k in latest))


def direct_connections(net):
    """Only a named output of a B-backed operation consumed as the same X by an E bind."""
    result = []
    for x, author in sorted(net.producer.items()):
        source, value = net.rows[author], net.rows[x]
        if "need" not in source["roles"] or "template" not in value["roles"]:
            continue
        for target in sorted(set(net.consumers.get(x, []))):
            receiver = net.rows[target]
            if "program" not in receiver["roles"]:
                continue
            program = net.rows[one(receiver, "program")]
            subject = one(program, "subject")
            for name, arg in ports(receiver, "in").items():
                if arg != x or name not in program["p"]["parts"] or not subject.startswith("E/"):
                    continue
                check(one(program, name) == one(value, "template") and
                      one(value, "owner") == one(source, "resource"), ("misbound series", x))
                result.append(dict(need=one(source, "need"), definition=subject, write=author, value=x,
                                   owner=one(value, "owner"), read=target, port=name,
                                   mode=source["p"]["mode"], **{k: value["p"][k] for k in
                                   ("measure", "unit", "window", "place", "base", "version")}))
    return result


def check_pairs(net, connections):
    """Independently labelled controls include every historical applies and deliberate near misses."""
    versions, mapped = defaultdict(list), {}
    for key, row in net.rows.items():
        if key.startswith(("B/", "object/")):
            versions[stable(key)].append(key)
        if row["op"] == "match":
            pair = one(row, "case"), one(row, "concept")
            check(pair not in mapped, ("duplicate mapping", pair))
            mapped[pair] = row["p"]["status"]
    direct = {(item["need"], item["definition"]): item["mode"] for item in connections}
    checked, cases = set(), []
    for sources, events, status, count, mode, explanation in load(HERE / "pairs.json"):
        matched = 0
        for source, event in product(sources, events):
            check(versions[source] and "E/" + event in net.rows, ("control", source, event))
            for key in sorted(versions[source]):
                pair = key, "E/" + event
                check(pair not in checked and mapped.get(pair, "absent") == status and direct.get(pair) == mode,
                      ("false connection or omission", pair))
                checked.add(pair)
                matched += 1
                cases.append(dict(source=key, target=pair[1], status=status, direct=mode, reason=explanation))
        check(matched == count, ("version count", sources, events))
    check({k for k, status in mapped.items() if status == "applies"} <= checked and direct.keys() <= checked,
          "unreviewed executable connection or match")
    return dict(rows=cases, tested=Counter(r["status"] for r in cases),
                direct=Counter(r["direct"] or "none" for r in cases))


def checkpoints(net, original):
    """Recover every historical G by projection, without rebuilding any mechanism."""
    stamps, facts, records = load(HERE / "checkpoints.json"), dict(original["facts"]), {}
    check(stamps.keys() == net.questions.keys(), "stage coverage")
    for case, (commit, expected) in stamps.items():
        added = {k: row for k, row in net.rows.items() if row["p"].get("origin") == "X009" and
                 row["op"] != "revision" and k.split("/")[1] == case}
        facts.update(added)
        digest = stamp(dict(net.data, facts=facts))
        check(digest == expected, ("historical projection changed", case, digest))
        counts = signature_counts(added)
        records[case] = dict(commit=commit, canonical=digest, added=counts["sorts"], roles=counts["roles"])
    check(len(facts) + sum(r["op"] == "revision" for r in net.rows.values()) == len(net.rows), "unassigned facts")
    return records


def compare_sources(net, original):
    old, new = original["facts"], net.rows
    measured, observations = [], load(HERE.parents[1] / "docs/simulation/transfer/review/X008_observations.json")
    for rows in (old, new):
        counts = signature_counts(rows)
        graph = topology(rows, net.snapshot)
        measured.append(dict(inventory=inventory(rows), topology=graph, sorts=counts["sorts"], roles=counts["roles"],
                             total=counts["total"], operators=counts["operators"]))
    a, b = measured
    for name in ("inventory", "topology"):
        check(a[name] == b[name], ("different snapshot", name))
    for key, result in a["topology"].items():
        if key in observations["bridges"]:
            control = observations["bridges"][key]
            if key in ("all_applies", "latest_needs_only"):
                control = {k: v for k, v in control.items() if k != "primary_full"}
            check(control == result, ("different R-010 measurement", key))
    for field in ("facts", "roles", "operations"):
        check(a[{"facts": "total", "operations": "operators"}.get(field, field)] == observations[field], field)
    past, today = sorted(net.versions["B/B123"])
    when = net.rows[past]["p"]["since"]
    check(net.active(past, when, net.rows[past]["p"]["known"]) and not net.active(past, when, net.snapshot)
          and not net.active(today, when, net.snapshot), "superseded confirmation")
    direct = direct_connections(net)
    bridges = {k: r for k, r in old.items() if r["op"] == "match"}
    check(bridges == {k: r for k, r in new.items() if r["op"] == "match"}, "mapping changed")
    return dict(snapshot=net.snapshot, projection=net.data["baseline"], before=a, after=b,
                maps_unchanged=len(bridges), superseded=[past, today], direct=direct,
                controls=check_pairs(net, direct), stages=checkpoints(net, original))
