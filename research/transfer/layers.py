"""Reconcile each field, every auxiliary table and sandbox contracts, including negative vectors."""
from collections import Counter, defaultdict
from zipfile import ZipFile
import csv
import io
import json
import math
from .arithmetic import arithmetic
from .inventory import ARCHIVE, DATA, MANIFEST, LAYERS, rows, sha
from .ledger import csv_file
from .algebra import check
from .storage import load

CORE_FIELDS = {
    "E": {
        "identity": ["Event_ID", "Canonical_Event_ID", "Версия", "Node_Kind", "Событие / триггер"],
        "group": ["Opposite_ID", "Pair_Group_ID", "Scenario_ID"],
        "predicate_or_residue": ["Direction", "Metric_or_Event", "Threshold_Value", "State_Validity_Window"],
        "context": ["Scope_Label_Raw"], "gate": ["Execution_Status", "Quality_Flags"],
        "evidence": ["URL источника", "Source_ID"],
        "text_and_partial_markers": ["Механизм / интерпретация"]},
    "L": {
        "identity": ["Link_ID", "Relation_Class", "Relation_Type"],
        "role": ["Root_Event_ID", "From_Event_ID", "To_Event_ID", "Target_Link_ID", "Orientation"],
        "timing": ["Lag_min", "Lag_max", "Lag_unit", "Lag_Encoding", "Lag_min_hours", "Lag_max_hours", "Temporal_Mode"],
        "hypothesis": ["Activation_Semantics", "Effect", "Metric_Effect_Sign"],
        "predicate_or_residue": ["Condition"], "gate": ["Execution_Status", "Quality_Flags"],
        "evidence": ["Source_ID"]},
    "B": {"identity": ["id", "product", "stage", "sector", "family", "scope"],
          "time_and_gate": ["recorded", "since", "until", "status"],
          "role": ["source", "consumers"], "evidence": ["evidence"],
          "text_and_partial_conditions": ["use", "limit", "check"]},
    "geo": {"role": ["From_Geo_ID", "To_Geo_ID", "Relation_type", "Source_ID"],
            "timing": ["Snapshot_date", "Time_policy", "Valid_from", "Valid_to"]},
    "place": {"identity": ["Geo_ID", "Entity_type", "Name_RU", "Source_ID", "Reference_status", "Snapshot_date"]},
    "ref": {"identity": ["Source_ID", "URL", "Организация / вход"]},
    "georef": {"identity": ["Source_ID", "URL", "Description"]},
}
REUSE = {
    "R31-013": "Учебный переход. Приход по факту приёмки, расход вместо sales, прочие статьи нулевые",
    "R31-032": "Композиция минимумов на одном выходе. Нужны отдельно заданные пределы",
    "R31-034": "Композиция пределов одного отправителя. Не складывать квоты продавцов одной партии",
    "R31-003": "Сравнить стоимость после получения цен и проверки пересечений",
    "R31-021": "Нужны вместимость и занятость одной базы, нет связи с резервом поставщика",
    "R31-184": "Граница экспортного контракта, не применять автоматически к внутреннему потоку",
}


def inspect_layers(g, folder):
    tables = g.data["layers"]
    manifest = json.loads(MANIFEST.read_bytes())
    core = {f: k for k, f in g.data["source"]["files"].items()}
    live = {v["file"]: k for k, v in tables.items()}
    fields, files = [], []
    for ns in ("E", "L", "geo", "place", "ref", "georef", "object", "B", "doc"):
        raw = [g.rows[k]["raw"] for k in g.core if k.partition("/")[0] == ns]
        mapping = {field: kind for kind, names in CORE_FIELDS.get(ns, {}).items() for field in names}
        for field in sorted(set().union(*(set(r) for r in raw))):
            n = sum(field in r for r in raw)
            mode = mapping.get(field, "identity" if ns in ("doc", "object") else "source_only")
            fields.append((ns, field, n, sum(bool(r.get(field)) for r in raw), "facts/" + ns + "/*/raw", mode))
    with ZipFile(ARCHIVE) as z:
        for name in sorted(z.namelist()):
            data = z.read(name)
            count, use, address = "", "archive", ""
            if name in core:
                use, address = "core", "facts/" + core[name]
            elif name in live:
                use, address = "property", "layers/" + live[name]
            elif name in [manifest[k + "_catalog"] for k in LAYERS]:
                use, address = "draft", "catalogs/" + next(k for k in LAYERS if manifest[k + "_catalog"] == name)
            elif name == "manifest.json":
                use, address = "source", "source/hashes"
            elif name in manifest.values():
                use = "previous" if any("previous" in k and v == name for k, v in manifest.items()) else "control"
            if name.endswith(".csv"):
                iterator = csv.reader(io.TextIOWrapper(io.BytesIO(data), encoding="utf-8-sig", newline=""))
                headers = next(iterator)
                if name in live:
                    layer = live[name]
                    recorded = tables[layer]
                    check(recorded["fields"] == headers, name)
                    nonempty = [0] * len(headers)
                    count = 0
                    for count, source in enumerate(iterator, 1):
                        check(source == recorded["rows"][count-1], (name, count))
                        for j, x in enumerate(source):
                            if x:
                                nonempty[j] += 1
                    check(count == len(recorded["rows"]), name)
                    for j, field in enumerate(headers):
                        role = "property"
                        if layer.endswith(("_overlay", "_bindings", "_tracks")) or layer in (
                                "edge_routes", "mirror_pairs", "geography_aliases", "geography_edge_context"):
                            role = "binding"
                        elif layer in ("detection_all_expansion", "hypothesis_registry"):
                            role = "draft_and_partial_predicate"
                        elif "queue" in layer or "followup" in layer:
                            role = "review_metadata"
                        elif layer == "historical_episodes":
                            role = "documented_example_not_live_event"
                        fields.append((layer, field, count, nonempty[j], address + "/rows/*/" + str(j), role))
                else:
                    count = sum(1 for _ in iterator)
            files.append((name, use, address, count, len(data), sha(data)))
    for path in sorted(DATA.rglob("*")):
        if path.is_file() and path.suffix in (".csv", ".json"):
            batch = path.suffix == ".json"
            live_data = batch or path.name == "sources.csv"
            use = "core" if live_data else "index"
            addr = ("facts/object + facts/B" if batch else "facts/doc") if live_data else ""
            if batch:
                records = load(path)
                n = len(records["objects"]) + len(records["records"])
            else:
                with path.open(encoding="utf-8", newline="") as f:
                    n = sum(1 for _ in csv.DictReader(f))
            files.append(("dependencies/data/" + str(path.relative_to(DATA)), use, addr, n,
                          path.stat().st_size, sha(path.read_bytes())))
    csv_file(folder / "fields.csv", fields, ["layer", "field", "present", "nonempty", "path", "treatment"])
    csv_file(folder / "layers.csv", files, ["member", "treatment", "path", "rows", "bytes", "sha256"])
    return dict(fields=len(fields), tables=len(live), layer_rows=sum(len(x["rows"]) for x in tables.values()),
                disposition=Counter(r[1] for r in files))


def properties(d):
    return (dict(zip(d["fields"], row)) for row in d["rows"])


def joins(g):
    tables = g.data["layers"]
    def indexed(t, key):
        values = {r[key]: r for r in properties(tables[t])}
        check(len(values) == len(tables[t]["rows"]), t)
        return values
    contracts = indexed("metric_dictionary", "Metric_ID")
    for r in properties(tables["metric_scope_bindings"]):
        for side in ("From_contract", "To_contract"):
            check(contracts[r[side]]["Family_ID"] == r["Family_ID"], "contract")
    for name in ("metric", "direction", "common_factor"):
        bindings = indexed("metric_scope_bindings" if name == "metric" else name + "_bindings", "Binding_ID")
        for r in properties(tables[name + "_overlay"]):
            b = bindings[r["Binding_ID"]]
            check(r["Family_ID"] == b["Family_ID"] and r["Pair_ID"] == b["Pair_ID"], "binding")
    tracks = indexed("forecast_tracks", "Track_ID")
    for r in properties(tables["forecast_overlay"]):
        check(all(tracks[x]["Model_ID"] == r["Model_ID"] for x in r["Track_IDs"].split(";")), "track")
    rules = {r["Rule_ID"] for n in ("rules_v0431", "rules_v0431b", "rules_v0431c") for r in properties(tables[n])}
    active = Counter(r["Rule_ID"] for r in properties(tables["hypothesis_registry"]) if r["Rule_ID"])
    check(active.keys() <= rules, "unresolved design rules")
    for r in properties(tables["historical_episodes"]):
        check("E/" + r["Event_ID"] in g.rows and "ref/" + r["Source_ID"] in g.rows, "episode")
    for r in properties(tables["root_expansion"]):
        check(all("E/" + v in g.rows for k, v in r.items() if k != "Family_or_scenario"), "expansion")
    for r in properties(tables["geography_corridors"]):
        check(all("place/" + k in g.rows for k in [r["Corridor_ID"], *filter(None, r["Endpoint_Geo_IDs"].split("|"))]),
              "corridor")
    for r in properties(tables["family_routes"]):
        check(r["Automatic_execution"] == "NO", "forbidden")
    return dict(rules=len(rules), used=len(active), uses=sum(active.values()), contracts=len(contracts),
                tracks=len(tracks))


def calculator(g, folder):
    from graph.source.calculator_v0433b31 import calculate
    raw = {r["rule_id"]: r for r in g.data["catalogs"]["rule"]}
    contract = defaultdict(dict)
    for row in properties(g.data["layers"]["parameter_contracts_v0433b31"]):
        contract[row["Family_ID"]][row["Parameter"]] = row["Unit_contract"]
    tests, counts = [], Counter()
    with ZipFile(ARCHIVE) as z:
        for row in rows(z, "synthetic_tests_v0433b31.csv"):
            uid, case, expected = row["Rule_ID"], row["Test"], row["Expected"]
            rule = raw[uid]
            provided = json.loads(row["Inputs_JSON"])
            args = {k: {"n": v, "unit": rule["inputs"].get(k)} for k, v in provided.items()}
            sandbox = case != "production_gate"
            scope = case != "scope_not_confirmed"
            spec = g.rows["spec/" + uid]["p"]["arithmetic"]
            try:
                ref = calculate(rule, provided, sandbox_only=sandbox, scope_confirmed=scope)
            except ValueError:
                ref = "REJECT"
            try:
                result = float(arithmetic(spec, args, educational=sandbox, comparable=scope))
            except ValueError:
                result = "REJECT"
            if expected == "REJECT":
                check(result == ref == expected, (uid, case, result, ref))
            else:
                check(math.isclose(result, float(expected), rel_tol=1e-10, abs_tol=1e-10) and
                      math.isclose(result, ref, rel_tol=1e-10, abs_tol=1e-10), (uid, case))
            tests.append((uid, case, expected, result))
            counts[uid] += 1
    review = []
    for uid, r in sorted(raw.items()):
        check(contract[r["family_id"]] == r["inputs"] and counts[uid] > 0, ("contract", uid))
        mode = "deferred" if not r["expression"] else "balance_in_trial" if uid == "R31-013" else "sandbox"
        review.append((uid, r["family_id"], r["kind"], mode, counts[uid], r["production_execution"],
                       REUSE.get(uid, r["assumptions"]), r["measurement_gate"], r["output_unit"],
                       json.dumps(r["inputs"], sort_keys=True, ensure_ascii=False)))
    csv_file(folder / "calculator.csv", review, ["id", "family", "kind", "reuse", "vectors", "gate",
                                                "limit", "measurement_required", "output", "inputs"])
    csv_file(folder / "vectors.csv", tests, ["id", "educational_case", "expected", "actual"])
    return dict(vectors=len(tests), rules=len(review), reuse=Counter(row[3] for row in review),
                kinds=Counter(row[2] for row in review), inputs=sum(len(x) for x in contract.values()))
