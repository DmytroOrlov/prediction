"""Build only. The reader and executor have no dependency on this package's import code."""
import csv
import io
import json
from collections import defaultdict, Counter
from zipfile import ZipFile

from research.graph_unification.sources import read_material
from research.graph_unification.importer import materialize
from research.graph_unification.incidence import Compact
from .inventory import (ARCHIVE, STAMP, VERSION, MANIFEST, LAYERS, collect, families,
                        census, select, require)
from .definitions import definition
from .relations import dependency, link
from .matching import align
from .refine import improve
from .conditions import downstream
from .arithmetic import compile_rule
from .storage import digest, stamp, write, load

EXTRA = ("families_all_expansion", "detection_all_expansion", "data_dictionary",
         "frequency_scale", "root_expansion", "historical_episodes",
         "rules_v0431", "rules_v0431b", "rules_v0431c", "edge_details_all_v0431ab",
         "edge_details_v0431c", "semantic_contract_v0433a", "family_semantics_v0433a",
         "parameter_contracts_v0433b31", "causal_parameter_contracts_v0433b321",
         "forecast_parameter_contracts_v0433b322", "dedup_groups_v0433b31",
         "sources_v0433b31", "sources_v0433b321", "sources_v0433b322")
CORE_FILES = {"nodes", "edges", "geography_entities", "geography_relations", "geography_sources"}
SNAPSHOT = "41677f818079ea85bde93cdf0ab1d7d26730dacb"


def read_layers():
    """All current CSV fields, including review metadata, but no old queues as new facts."""
    manifest = json.loads(MANIFEST.read_bytes())
    tables, catalogs = {}, {}
    selected = {k: v for k, v in manifest.items() if isinstance(v, str)
                and v.endswith(".csv") and "previous" not in k and k not in CORE_FILES
                and not (k.endswith(("_tests", "_test_results", "_audit", "_integrity"))
                         or k in ("regression_results", "integration_tests"))}
    selected.update({k: k + ".csv" for k in EXTRA})
    with ZipFile(ARCHIVE) as z:
        for name, filename in selected.items():
            with z.open(filename) as f:
                stream = csv.reader(io.TextIOWrapper(f, encoding="utf-8-sig", newline=""))
                columns, records = next(stream), list(stream)
                require(all(len(r) == len(columns) for r in records), filename)
                tables[name] = dict(file=filename, fields=columns, rows=records)
        for name in LAYERS:
            catalogs[name] = json.loads(z.read(manifest[name + "_catalog"]))
    return tables, catalogs


def table(tables, name):
    d = tables[name]
    for row in d["rows"]:
        yield dict(zip(d["fields"], row))


def fact(op, roles, p, source=None):
    result = dict(op=op, roles={k: v if isinstance(v, list) else [v] for k, v in roles.items() if v}, p=p)
    if source is not None:
        result["raw"] = source
    return result


def auxiliary(tables, put):
    for name, key, space in [
            ("geography_scope_map", "Scope_ID", "scope"),
            ("families_all_expansion", "Family_ID", "family"),
            ("family_routes", "Family_ID", "review"),
            ("mirror_pairs", "Pair_ID", "pair")]:
        for j, row in enumerate(table(tables, name)):
            roles = {}
            if space == "scope":
                roles["place"] = ["place/" + k for k in row["Geo_IDs"].split("|") if k]
            if space == "pair":
                roles["family"] = "review/" + row["Family_ID"]
                roles["link"] = ["L/" + row[k] for k in ("Priority_Link_ID", "Mirror_Link_ID")]
            put(space + "/" + row[key], fact("ref", roles, dict(role=space, layer=name, row=j)))
    for mod, field in LAYERS.items():
        for j, row in enumerate(table(tables, mod + "_specs")):
            put("spec/" + row[field], fact("ref", {"family": "review/" + row["Family_ID"]},
                dict(role="spec", layer=mod + "_specs", row=j, policy=row["Production_policy"])))
    for r in table(tables, "geography_aliases"):
        yield "place/" + r["Geo_ID"], r["Alias_normalized"]


def source_key(f):
    for old, new in (("cat/", "ref/"), ("geo/", "georef/"), ("doc/", "doc/"), ("location/", "geo/")):
        if f.uid.startswith(old):
            return new + f.uid[len(old):]
    if f.op in ("needs", "open"):
        return "B/" + f.uid + "@" + f.p["known"]
    if f.op != "ref":
        return "L/" + f.uid
    return {"place": "place/", "concept": "E/"}.get(f.p["role"], "object/") + f.uid


def attached(space, p, groups):
    ports = {}
    if space == "E":
        ports.update(scope="scope/" + p["scope"], place=["place/" + k for k in p["locations"]])
        if p["opposite"]:
            ports["opposite"] = "E/" + p["opposite"]
        if p.get("family"):
            ports["family"] = "family/" + p["family"]
        for group in p["groups"]:
            name, value = group.split("/", 1)
            if name == "scenario":
                ports[name] = ("family/" if value.startswith("F") else "E/") + value
            else:
                groups[group].append(p["canonical"])
    if space == "L":
        review = p["review"]
        if p["family"]:
            ports["family"] = "review/" + p["family"]
        if p["pair"]:
            ports["pair"] = "pair/" + p["pair"]
        if p["root"]:
            ports["root"] = "E/" + p["root"]
        ports["design"] = ["spec/" + review[mod] for mod in LAYERS if review.get(mod)]
        for field in ("Mirror_Link_ID", "Conditional_upstream_Link_ID"):
            if review[field]:
                ports[field] = ["L/" + key for key in review[field].split("|")]
    return ports


def convert(source, variant, tables):
    d, core, grouping = source
    facts, groups, aliases = {}, defaultdict(list), defaultdict(list)

    def put(key, item):
        require(key not in facts, ("collision", key))
        facts[key] = item
    for target, alias in auxiliary(tables, put):
        aliases[target].append(alias)
    old_keys = {r.uid: source_key(r) for r in d.records()}
    programs = []
    detection = {r["Event_ID"]: r for r in table(tables, "detection_all_expansion")}
    for row in d.records():
        key = source_key(row)
        space, uid = key.split("/", 1)
        raw, p = core[space][uid], row.p.copy()
        ports = {k: [old_keys[x] for x in (v if isinstance(v, list) else [v])]
                 for k, v in row.ports.items()}
        ports["evidence"] = [old_keys[x] for x in p.get("evidence", {})]
        if space in ("place", "geo"):
            # D serializes the evidence dictionary in key order. Restore the
            # source order as well as the set of referenced documents.
            ports["evidence"] = ["georef/" + k for k in raw["Source_ID"].split("|")]
        ports.update(attached(space, p, groups))
        if space == "place":
            p["aliases"] = aliases[key]
        if space == "L":
            p.update(orientation=raw["Orientation"], hours=[raw["Lag_min_hours"], raw["Lag_max_hours"]])
            p["sign_role"] = p["review"]["Legacy_sign_role"] or {
                "modify": "ABS_INTERACTION", "signal": "SIGNAL_ONLY",
                "feedback": "RESPONSE_TEXT", "conflict": "NO_SLOPE"}[row.op]
        p["cluster"] = grouping.get(row.uid, key)
        if space in ("E", "B", "L"):
            if space == "E":
                p["mechanism"] = raw["Механизм / интерпретация"]
                f = definition(raw, detection.get(uid))
            elif space == "L":
                f = link(raw)
            else:
                f = dependency(raw)
            improve(f, space, raw, detection.get(uid), variant)
            p["has_test"] = bool(f["tests"])
            p["meaning_origin"] = "interpretation"
            p["meaning_rule"] = f["rule"]
            programs.append((key, f.pop("tests"), f.pop("quantities")))
            p.update(f)
        else:
            p["rule"] = "reference/1"
        put(key, fact(row.op, ports, p, raw))
    for target, tests, qs in programs:
        p = facts[target]["p"]
        xs = {}
        for role, q in qs.items():
            framed = dict(q, scope=p["scope"], vintage=p["version"])
            x = "X/" + stamp(framed if variant >= 3 else [target, role, framed])[:24]
            definition_props = dict(framed, rule="formal/1")
            if x in facts:
                require(variant >= 3 and facts[x]["p"] == definition_props, ("different X", x))
                require(target not in facts[x]["roles"]["definition"], ("duplicate X", target))
                facts[x]["roles"]["definition"].append(target)
            else:
                put(x, fact("template", {"definition": target}, definition_props))
            xs[role] = x
        for name, prog in tests.items():
            args = {"subject": target, **{port: xs[role] for port, role in prog["parts"].items()}}
            put("test/" + target + "/" + name, fact("bind", args, prog))
        if xs:
            facts[target]["roles"].update({"quantity." + name: [x] for name, x in xs.items()})
    if variant >= 4:
        downstream(facts)
    for src, links in align(core):
        for j, r in enumerate(links):
            put("map/" + src + "/" + str(j), fact("match", {"case": src, "concept": r["target"]},
                dict(r, rule=r["rule"] + "/1", origin="interpretation", executable=False)))
    return facts, groups


def generate(folder, variant):
    """Reproduce D separately, then enrich exactly its deserialized version keys."""
    import gc
    from pathlib import Path
    core, meta, aux = collect()
    grouping = families(core, aux)
    summary = dict(census=census(core), selection=select(core, grouping), inputs=meta["hashes"])
    require(json.loads(json.dumps(summary)) ==
            load(Path(__file__).with_name("register.json")), "frozen inputs or split changed")
    write(folder / "register.json", summary)
    old = read_material()
    d = Compact(materialize(old))
    del old
    encoded = d.dump()
    previous = dict(bytes=len(encoded.encode()), sha256=digest(encoded.encode()), counts=d.counts())
    d = Compact.load(encoded)
    del encoded
    gc.collect()
    tables, catalogs = read_layers()
    facts, groups = convert((d, core, grouping), variant, tables)
    for rule in catalogs["rule"]:
        facts["spec/" + rule["rule_id"]]["p"]["arithmetic"] = compile_rule(rule)
    if variant == 5:
        from .comparisons import compare
        compare(folder, (d, core, grouping), tables, facts, previous)
    return dict(schema="X008/1", base=SNAPSHOT, snapshot=STAMP, variant=variant, source=meta,
                control=previous, facts=facts, groups=groups, layers=tables, catalogs=catalogs)
