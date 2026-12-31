"""Full read-back checks. Independent register, joins and answers, no converter imports."""
from collections import Counter, defaultdict
from copy import deepcopy
from zipfile import ZipFile
import json
from .inventory import ARCHIVE, MANIFEST, LAYERS, STAMP, collect, rows, unique, norm, census
from .algebra import check
from .reader import space, one, stable, CORE
from .ledger import rows as ledger_rows


def source_register(g):
    """A second path to every primary key. No inventory.collect or X-007 converter."""
    from dependencies import core as m1
    import csv
    import io
    source = m1.load()
    expected = set()
    def take(key, raw):
        check(key not in expected and key in g.rows and g.rows[key]["raw"] == raw,
              ("primary record", key))
        expected.add(key)
    with ZipFile(ARCHIVE) as archive:
        index = json.loads(archive.read("manifest.json"))
        for ns, name, field in (("E", "nodes", "Event_ID"), ("L", "edges", "Link_ID"),
                                ("place", "geography_entities", "Geo_ID"),
                                ("geo", "geography_relations", None), ("ref", "sources.csv", "Source_ID"),
                                ("georef", "geography_sources", "Source_ID")):
            with archive.open(index.get(name, name)) as stream:
                seq = csv.reader(io.TextIOWrapper(stream, encoding="utf-8-sig", newline=""))
                fields = next(seq)
                check(len(fields) == len(set(fields)), name)
                for n, cells in enumerate(seq, 1):
                    check(len(cells) == len(fields), (name, n))
                    identity = cells[fields.index(field)] if field else str(n)
                    take(ns + "/" + identity, dict(zip(fields, cells)))
    for uid, raw in source.refs.items():
        take("doc/" + uid, raw)
    for uid, raw in source.objects.items():
        take("object/" + uid, raw)
    for (uid, registered), raw in source.versions.items():
        take("B/" + uid + "@" + registered, raw)
    check(expected == set(g.core), "source namespace mismatch")
    return source


def keys(core, graph):
    expected = {ns + "/" + uid for ns, table in core.items() for uid in table}
    actual = {k for k in graph.rows if space(k) in CORE}
    check(expected == actual, ("versions", len(expected - actual), len(actual - expected)))
    check(set(graph.core) == actual and len(graph.core) == len(actual), "core index")
    return len({stable(k) for k in actual}), len(actual)


def event(graph, uid, row, anchor, detection):
    key = "E/" + uid
    item = graph.rows[key]
    p, roles = item["p"], item["roles"]
    expected = {"event": "PRIMARY_EVENT", "condition": "STATE", "change": "METRIC_CHANGE",
                "scenario": "RARE_SCENARIO"}
    check(expected[p["kind"]] == row["Node_Kind"] and row["Execution_Status"] == p["status"] ==
          "HYPOTHESIS_ONLY" and p["version"] == row["Версия"] and item["op"] == "ref", key)
    for prop, field in [("label", "Событие / триггер"), ("definition", "Metric_or_Event"),
                        ("mechanism", "Механизм / интерпретация"), ("canonical", "Canonical_Event_ID"),
                        ("direction", "Direction"), ("opposite", "Opposite_ID"), ("raw_scope", "Scope_Label_Raw")]:
        check(p[prop] == row[field], (key, prop))
    check(p["scope"] == anchor["Scope_ID"] and p["geo_role"] == anchor["Binding_role"]
          and p["binding"] == anchor["Binding_status"] and "|".join(p["locations"]) == anchor["Geo_IDs"]
          and roles["scope"] == ["scope/" + anchor["Scope_ID"]], (key, "anchor"))
    check(roles.get("place", []) == ["place/" + g for g in p["locations"]], key)
    check(p["evidence"] == {"cat/" + row["Source_ID"]: row["URL источника"]}
          and roles["evidence"] == ["ref/" + row["Source_ID"]], (key, "evidence"))
    check(p["groups"] == [t + "/" + row[k] for t, k in
                          (("pair", "Pair_Group_ID"), ("scenario", "Scenario_ID")) if row[k]], (key, "group"))
    if row["Opposite_ID"]:
        check(roles["opposite"] == ["E/" + row["Opposite_ID"]], key)
    if row["Scenario_ID"]:
        check(one(item, "scenario").split("/")[1] == row["Scenario_ID"], key)
    if detection:
        check(roles["family"] == ["family/" + detection["Family_ID"]], ("family", key))
        check(p["detection"] == detection["Detection_rule_candidate"] and
              p["family"] == detection["Family_ID"] and p["unit_hint"] == detection["Единица / критерий"]
              and p["baseline"] == detection["Baseline"], key)
    check(p["threshold"] == (row["Threshold_Value"] or None)
          and p["window"] == (row["State_Validity_Window"] or None), key)
    if row["Node_Kind"] in ("METRIC_CHANGE", "STATE"):
        part = "quantity.measure" if row["Node_Kind"] == "METRIC_CHANGE" else "quantity.level"
        if part not in roles:
            check(row["Node_Kind"] == "STATE" and "quantity.component1" in roles
                  and "quantity.component2" in roles, (key, "decomposition"))
            return
        x = graph.rows[one(item, part)]
        check(x["p"]["measure"] == norm(row["Metric_or_Event"]) and
              x["p"]["scope"] == anchor["Scope_ID"] and x["p"]["vintage"] == row["Версия"]
              and key in x["roles"]["definition"], ("different X", key))
        if detection:
            check(x["p"]["unit_hint"] == detection["Единица / критерий"], (key, "unit"))


def catalogue_answers(graph, events, detection):
    """Reference verdicts from the release wording, not from expression tags or conversion rules."""
    counts = Counter()
    for uid, row in events.items():
        key = "E/" + uid
        kind, direction = row["Node_Kind"], row["Direction"]
        if kind == "STATE":
            check(direction == "HIGH_STATE", key)
            # Strict "high" is the stated interpretation, not a historical threshold.
            for addr in graph.guards[key]:
                if not addr.rsplit("/", 1)[1].startswith(("level", "component")):
                    continue
                for level in (3, 4, 5):
                    values = {"threshold": {"unit": "test", "n": 4}, "level": {"unit": "test", "n": level}}
                    check(graph.test(addr, values)["test"] is (level > 4), ("high", key))
                counts["level_comparisons"] += 1
            counts["states"] += 1
            continue
        if kind != "METRIC_CHANGE":
            continue
        change = "test/" + key + "/change"
        unit = graph.rows[change]["p"]["in"]["now"]
        if unit.startswith("?"):
            unit = "test"
        def value(x):
            return {"unit": unit, "n": x}
        # This additional comparison uses a base other than 100 to catch silent
        # replacement of relative change by absolute differences.
        rule = detection.get(uid)
        if rule:
            hint = rule["Единица / критерий"]
            if "п.п." in hint or "б.п." in hint:
                check(unit == ("pp" if "п.п." in hint else "bp"), ("points", key))
            elif hint.startswith("%"):
                check(unit == "%", ("percentage", key))
        relative = "test/" + key + "/relative"
        check((relative in graph.rows) == (unit not in ("pp", "bp")), ("relative", key))
        for x in (38, 42):
            aligned = (x > 40 if direction == "UP" else x < 40 if direction == "DOWN" else True)
            vals = {"now": value(x), "base": value(40)}
            answer = graph.test(change, dict(vals, threshold=value(1)))
            check(answer == {"direction": aligned, "delta": x-40, "test": aligned}, ("direction", key))
            if relative in graph.rows:
                pct = graph.test(relative, dict(vals, cutoff_pct={"unit": "%", "n": 3}))
                check(pct == {"percent_change": 5 if x > 40 else -5, "test": aligned},
                      ("percent", key))
        counts["metric_changes"] += 1
        anomaly = "test/" + key + "/anomaly"
        check((anomaly in graph.rows) == bool(rule), ("detectable", key))
        if not rule:
            continue
        wording = rule["Detection_rule_candidate"]
        check(rule["Direction"] == direction and wording.endswith(direction), ("source direction", key))
        mean = graph.rows[key]["p"]["meaning"]
        ports = graph.rows[anomaly]["p"]["in"]
        if "95-го процентиля" in wording:
            check(mean["percentile"] == 95 and "p95_magnitude" in ports and
                  ("previous_directed_deviation" in ports) == ("пересечение" in wording) and
                  ("horizon" in ports) == ("горизонте" in rule["Baseline"]), ("tail", key))
            counts["source_p95"] += 1
        else:
            check("двум винтажам" in wording and "процентил" not in wording and
                  "percentile" not in mean and not {"p95_magnitude", "minimum", "reentry_valid"} & ports.keys(),
                  ("not a percentile rule", key))
            at = {"period": "year-Q1", "previous_period": "year-Q1", "correct_vintages": True,
                  "baseline_known": "2020-04-30T00:00:00Z", "release": "2020-05-30T00:00:00Z",
                  "now": value(42 if direction == "UP" else 38), "base": value(40), "threshold": value(1)}
            for delta, verdict in [({}, True), ({"threshold": None}, None), ({"threshold": value(2)}, False),
                                   ({"period": "year-Q2"}, False), ({"correct_vintages": False}, False)]:
                check(graph.test(anomaly, dict(at, **delta))["candidate"] is verdict, ("vintage cutoff", key))
            counts["source_revision"] += 1
    check(counts["states"] + counts["metric_changes"] ==
          sum(r["Node_Kind"] in ("STATE", "METRIC_CHANGE") for r in events.values()), "metric coverage")
    return counts


def edge(graph, uid, r, context, route):
    k = "L/" + uid
    item, result = graph.rows[k], graph.relation(k)
    p, roles = item["p"], item["roles"]
    source, destination = "E/" + r["From_Event_ID"], "E/" + r["To_Event_ID"]
    check(result["endpoints"] == [source, destination], ("endpoints", k))
    check(result["target"] == (["L/" + r["Target_Link_ID"]] if r["Target_Link_ID"] else []), ("target", k))
    check({"modify": "EDGE_MODIFIER", "conflict": "CONSISTENCY_CONSTRAINT", "signal": "PREDICTOR",
           "cause": "CAUSAL_CANDIDATE", "feedback": "FEEDBACK_CANDIDATE"}[result["op"]] ==
          r["Relation_Class"], ("class", k))
    check(("no_guard" not in p["flags"]) == bool(result["guard"]), ("guard coverage", k))
    check(roles.get("root", []) == (["E/" + r["Root_Event_ID"]] if r["Root_Event_ID"] else []),
          ("root", k))
    check(roles.get("family", []) == (["review/" + route["Family_ID"]] if route["Family_ID"] else []) and
          roles.get("pair", []) == (["pair/" + route["Pair_ID"]] if route["Pair_ID"] else []), ("group", k))
    for field in ("Mirror_Link_ID", "Conditional_upstream_Link_ID"):
        check(roles.get(field, []) == ["L/" + x for x in p["review"][field].split("|") if x], (field, k))
    if r["Orientation"] == "UNDIRECTED":
        check(p["meaning"]["symmetric"] and set(roles["left"] + roles["right"]) == {source, destination}, k)
    check(p["lag"] == [r[k] for k in ("Lag_Encoding", "Lag_min", "Lag_max", "Lag_unit")] and
          p["hours"] == [r["Lag_min_hours"], r["Lag_max_hours"]], ("lag", k))
    for prop, field in [("condition", "Condition"), ("sign", "Metric_Effect_Sign"),
                        ("activation", "Activation_Semantics"), ("orientation", "Orientation"),
                        ("subtype", "Relation_Type"), ("timing", "Temporal_Mode"),
                        ("effect", "Effect"), ("root", "Root_Event_ID"), ("status", "Execution_Status")]:
        check(p[prop] == r[field], (k, field))
    check(p["status"] == route["Execution_Status"] == "HYPOTHESIS_ONLY" and
          p["policy"] == route["Production_policy"] == "BLOCK_PENDING_TEST" and not result["automatic"], k)
    check(p["pair"] == route["Pair_ID"] and p["family"] == route["Family_ID"] and
          p["route"] == route["Review_route"], ("route", k))
    check(p["context"] == context["Context_comparison"], ("context", k))
    for field, node in (("From", source), ("To", destination)):
        target = graph.rows[node]["p"]
        check(context[field + "_Scope_ID"] == target["scope"] and
              context[field + "_Geo_IDs"] == "|".join(target["locations"]), (k, field))
    check(roles["evidence"] == ["ref/" + r["Source_ID"]], ("evidence", k))
    if r["Relation_Type"] == "DOWNSTREAM" and graph.data["variant"] >= 4:
        upstream = graph.rows[one(item, "via")]
        check(one(upstream, "x") == "E/" + r["Root_Event_ID"] and one(upstream, "y") == source and
              upstream["p"]["condition"] in r["Condition"], ("via", k))


def other(graph, ns, uid, row):
    k = ns + "/" + uid
    item = graph.rows[k]
    p, roles = item["p"], item["roles"]
    if ns == "B":
        check(all(p[field] == v for field, v in row.items()
                  if field not in ("id", "consumers", "source", "evidence", "recorded")), (k, "properties"))
        check(sorted(roles["evidence"]) == sorted("doc/" + e for e in row["evidence"])
              and p["evidence"] == {"doc/" + d: v for d, v in row["evidence"].items()}, ("evidence", k))
        check(p["known"] == uid.split("@")[1], ("known", k))
        if row["status"] == "confirmed":
            check(item["op"] == "needs" and roles["user"] == sorted("object/" + x for x in row["consumers"])
                  and one(item, "input") == "object/" + row["source"], (k, "group"))
        else:
            check(item["op"] == "open" and "user" not in roles and "input" not in roles, k)
    elif ns == "object":
        check(p["role"] == row["role"] and p["label"] == row["label"] and p["known"] == STAMP, k)
    elif ns == "doc":
        check((p["known"], p["label"], p["url"], p["publisher"], p["published"], p["kind"]) ==
              tuple(row[x] for x in ("retrieved", "title", "url", "origin", "published", "kind")), k)
    elif ns in ("georef", "ref"):
        check(p["url"] == row["URL"] and p["label"] == row.get("Description", row.get("Организация / вход")), k)
    elif ns in ("place", "geo"):
        check(roles["evidence"] == ["georef/" + x for x in row["Source_ID"].split("|")], k)
        if ns == "place":
            check(p["kind"] == row["Entity_type"] and p["label"] == row["Name_RU"], k)
        else:
            check(one(item, "part") == "place/" + row["From_Geo_ID"] and
                  one(item, "whole") == "place/" + row["To_Geo_ID"] and p["kind"] == row["Relation_type"]
                  and p["status"] == row["Time_policy"] and p["date"] == row["Snapshot_date"]
                  and p["start"] == row["Valid_from"] and p["end"] == row["Valid_to"], k)


def reachable(adj, node):
    reached = {node}
    while True:
        expanded = reached | {w for v in reached for w in adj.get(v, ())}
        if expanded == reached:
            return expanded - {node}
        reached = expanded


def calendar(core, g, registry):
    versions = core["B"]
    days = {"0001-01-01"} | {r[x] for r in versions.values() for x in ("since", "until")}
    moments = {STAMP, "2000-01-01T00:00:00Z"} | {k.split("@")[1] for k in versions}
    moments.update(r["retrieved"] for r in core["doc"].values())
    paths = 0
    for moment in sorted(moments):
        latest = {}
        for uid, r in versions.items():
            base, when = uid.split("@")
            if when <= moment and when > latest.get(base, ""):
                latest[base] = when
        current = {k: k + "@" + v for k, v in latest.items()}
        snap = g.slice(moment)
        for k, r in core["doc"].items():
            check(snap.visible("doc/" + k) == (r["retrieved"] <= moment), ("doc", k))
        for k in core["object"]:
            check(snap.visible("object/" + k) == (moment >= STAMP), ("future name", k))
        for k in versions:
            check(snap.visible("B/" + k) == (current.get(k.split("@")[0]) == k), ("future version", k))
        if moment < STAMP:
            check(not any(snap.visible(key) for key in g.rows if key.startswith("map/")), "future join")
        for day in sorted(days):
            wanted = {name: uid for name, uid in current.items() if
                      versions[uid]["status"] == "confirmed" and
                      versions[uid]["since"] <= day < versions[uid]["until"]}
            view = g.slice(moment, day)
            check(registry.snapshot(day, moment).facts == {k: versions[v] for k, v in wanted.items()},
                  ("source snapshot", day, moment))
            check(view.active == {"B/" + k: "B/" + v for k, v in wanted.items()}, ("active", day, moment))
            expected = set()
            direct, reverse = defaultdict(set), defaultdict(set)
            for uid in wanted.values():
                r = versions[uid]
                parent = "object/" + r["source"]
                for u in r["consumers"]:
                    user = "object/" + u
                    direct[user].add(parent)
                    reverse[parent].add(user)
                    expected.add((user, parent, "B/" + uid))
            for table, forward in ((view.up, True), (view.down, False)):
                check({(a, b, k) if forward else (b, a, k) for a, edges in table.items()
                       for b, k in edges} == expected, "adjacency")
                adj = direct if forward else reverse
                for origin in adj:
                    check(set(view.walk(origin, not forward)) == reachable(adj, origin), (origin, day, moment))
                    paths += 1
    return dict(days=len(days), moments=len(moments), grid=len(days)*len(moments), walks=paths)


def mutate(g, core, anchors, detection, contexts, routes):
    """Test independent checks on isolated copy-on-write records. Never weaken them."""
    from copy import copy
    checks = {}

    def fault(tag, key, damage, verify):
        branch = copy(g)
        branch.rows = dict(g.rows)
        branch.rows[key] = deepcopy(g.rows[key])
        damage(branch.rows)
        try:
            verify(branch)
        except ValueError as exc:
            checks[tag] = str(exc)
            return
        raise ValueError(("undetected", tag))

    def bad_target(rows):
        rows["L/L02005"]["roles"]["target"] = ["L/L00102"]
    def merged(rows):
        rows["E/E2271"]["roles"]["quantity.measure"] = g.rows["E/E2270"]["roles"]["quantity.measure"]
    def lost_doc(rows):
        rows[doc]["roles"]["evidence"].pop()
    def scope(rows):
        rows["E/E2270"]["p"]["scope"] = g.rows["E/E2274"]["p"]["scope"]
    def active(rows):
        rows["L/L01302"]["p"]["policy"] = "ALLOW"

    def check_link(v, key):
        edge(v, key, core["L"][key], contexts[key], routes[key])

    def check_event(v, key):
        event(v, key, core["E"][key], anchors[key], detection.get(key))

    doc = g.versions["B/B090"][-1]
    missing = g.versions["B/B123"][0]
    fault("target", "L/L02005", bad_target, lambda v: check_link(v, "L02005"))
    fault("merge", "E/E2271", merged, lambda v: check_event(v, "E2271"))
    fault("version", missing, lambda r: r.pop(missing), lambda v: keys(core, v))
    fault("evidence", doc, lost_doc, lambda v: other(v, "B", doc[2:], core["B"][doc[2:]]))
    fault("context", "E/E2270", scope, lambda v: check_event(v, "E2270"))
    fault("gate", "L/L01302", active, lambda v: check_link(v, "L01302"))
    return checks


def audit(g, folder):
    core, meta, _ = collect()
    check(g.data["source"] == meta, "provenance")
    registry = source_register(g)
    result = {"key_totals": keys(core, g), "census": census(core), "calendar": calendar(core, g, registry),
              "second_pass": "archive/csv.reader + dependencies.core snapshots"}
    manifest = json.loads(MANIFEST.read_bytes())
    groups, overlays = defaultdict(list), defaultdict(list)
    with ZipFile(ARCHIVE) as z:
        def by_id(name, field):
            return unique((r[field], r) for r in rows(z, manifest.get(name, name)))
        anchors = by_id("geography_node_bindings", "Event_ID")
        detection = by_id("detection_all_expansion.csv", "Event_ID")
        result["educational_predicates"] = catalogue_answers(g, core["E"], detection)
        integration = by_id("current_integration", "Event_ID")
        contexts = by_id("geography_edge_context", "Link_ID")
        routes = by_id("edge_routes", "Link_ID")
        for r in rows(z, manifest["hypothesis_registry"]):
            p = g.rows["L/" + r["Link_ID"]]["p"]
            check(all(r[k] == v for k, v in p["review"].items() if k not in LAYERS), "review")
            check(not r["Legacy_sign_role"] or r["Legacy_sign_role"] == p["sign_role"], "sign")
        for r in rows(z, manifest["geography_aliases"]):
            check("place/" + r["Geo_ID"] in g.by_alias[r["Alias_normalized"].casefold()], "alias")
        for mod, field in LAYERS.items():
            specs = by_id(mod + "_specs", field)
            for uid, r in specs.items():
                check(g.property_row("spec/" + uid) == r and r["Production_policy"] == "BLOCK_PENDING_TEST", uid)
            for r in rows(z, manifest[mod + "_overlay"]):
                uid = r["Link_ID"]
                check(specs[r[field]]["Family_ID"] == r["Family_ID"] == routes[uid]["Family_ID"]
                      and r["Pair_ID"] == routes[uid]["Pair_ID"], uid)
                overlays[uid].append("spec/" + r[field])
            check(g.data["catalogs"][mod] == json.loads(z.read(manifest[mod + "_catalog"])), mod)
        for r in rows(z, manifest["mirror_pairs"]):
            check(g.property_row("pair/" + r["Pair_ID"]) == r, "mirror")
        for key, row in core["E"].items():
            event(g, key, row, anchors[key], detection.get(key))
            if key in integration:
                check(integration[key]["Graph_status_v0431c"] == g.rows["E/" + key]["p"]["integration"], key)
            if row["Pair_Group_ID"]:
                groups["pair/" + row["Pair_Group_ID"]].append(key)
        check(dict(groups) == g.data["groups"], "pair membership")
        for key, row in core["L"].items():
            edge(g, key, row, contexts[key], routes[key])
            check(g.rows["L/" + key]["roles"].get("design", []) == overlays.get(key, []), key)
    for ns, data in core.items():
        for uid, r in data.items():
            k = ns + "/" + uid
            check(g.rows[k]["raw"] == r, ("raw", k))
            if ns not in ("E", "L"):
                other(g, ns, uid, r)
    result["mutations"] = mutate(g, core, anchors, detection, contexts, routes)
    result["specs"] = len({s for o in overlays.values() for s in o})
    result["overlay"] = Counter(len(x) for x in overlays.values())
    seen, addresses = set(), 0
    for record in ledger_rows(folder / "coverage.jsonl.gz"):
        k = record["key"]
        check(k not in seen and k in g.rows and space(k) in CORE,
              ("coverage", k))
        seen.add(k)
        check(g.addresses(k) == record["addresses"] and record["automatic"] is False, k)
        for a in record["addresses"]:
            check(a in g.rows, a)
            check(k in g.origins(a), ("inverse", k, a))
            addresses += 1
        check(g.properties.get(k, []) == record["layers"] and
              all(g.origins(a) == [k] for a in record["layers"]), ("layer inverse", k))
        if space(k) == "L":
            check(record["answer"]["answer"] == g.relation(k) and record["permission"] == "blocked", k)
    check(seen == set(g.core), "missing coverage")
    result.update(coverage=len(seen), addresses=addresses, layer_addresses=len(g.property_keys), automatic=0)
    return result


def correspondence(g, folder):
    """Cross-check both directions. An applicable question never asserts that two subjects coincide."""
    from .ledger import alignment
    view = g.slice()
    seen = set()
    supported, candidates = set(), set()
    types, rules = Counter(), Counter()
    for row in ledger_rows(folder / "matches.jsonl.gz"):
        key = row["key"]
        check(space(key) in ("object", "B") and key not in seen and row["identity"] == "unproved", key)
        seen.add(key)
        check(row["association"] == alignment(g, key), key)
        case = g.rows[key]["raw"]
        text = norm(case["label"] if space(key) == "object" else " ".join(
            case[x] for x in ("family", "product", "stage", "scope", "use")))
        for match in row["links"]:
            name, p = match["key"], match["p"]
            concept = one(match, "concept")
            check(one(match, "case") == key and p["target"] == concept and
                  norm(p["witness"]) in text and p["executable"] is False and p["limit"], name)
            check(name in g.maps[concept] and name in g.maps[key] and name in g.addresses(key), name)
            check((name in {r["address"] for r in view.joins(concept)}) == row["last"], name)
            check((name in {r["address"] for r in view.joins(key)}) == row["last"], name)
            types[p["status"]] += 1
            rules[p["rule"]] += 1
            if row["last"]:
                group = candidates if p["status"] == "candidate" else supported
                group.add((stable(key), concept))
    check(seen == {k for k in g.core if space(k) in ("B", "object")}, "cross-source coverage")
    check(sum(types.values()) == sum(r["op"] == "match" for r in g.rows.values()), "cross-source links")
    # Reviewed associations. Independent manual tests, no such ID table is sent to the reader.
    check({("B/B007", "E/E0527"), ("B/B009", "place/GEO:AREA:PANAMA"),
           ("B/B057", "E/E1779"), ("B/B078", "E/E0763"),
           ("B/B012", "E/E0655"), ("object/NEO", "E/E0527")} <= supported, "supported links")
    check({("B/B140", "E/E2879"), ("B/B138", "E/E15085"), ("B/B139", "E/E15081"),
           ("B/B001", "E/E0651"), ("B/B050", "E/E10443"), ("B/B002", "E/E14333")} <= candidates,
          "documented candidates")
    check(not any(k in {"B/B050", "B/B001", "B/B140"} for k, _ in supported), "false link")
    check(not any(k == "B/B134" and target == "E/E0935" for k, target in supported | candidates), "wrong cloud")
    return dict(assessed=len(seen), associations=types, by_rule=rules, identity=0,
                current_supported_pairs=len(supported), current_candidate_pairs=len(candidates))
