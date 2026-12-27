"""Только на входе опыта. Рабочие запросы не должны импортировать этот модуль."""
import io
import json
from collections import Counter
from dataclasses import dataclass
from zipfile import ZipFile

from dependencies import core
from tools import graph


@dataclass
class Material:
    nodes: dict
    edges: dict
    refs: dict
    bindings: dict
    contexts: dict
    geo: dict
    geo_refs: dict
    relations: list
    routes: dict
    semantics: dict
    detection: dict
    layers: dict
    registry: core.Registry


# Шесть пересекающихся наборов предложений из реестра. Один основной маршрут проверки.
MODULES = {"rule": "Rule_ID", "causal_study": "Study_ID", "forecast": "Model_ID",
           "metric": "Spec_ID", "common_factor": "Spec_ID", "direction": "Spec_ID"}


def read_material():
    with ZipFile(io.BytesIO(graph.archive())) as archive:
        manifest = json.loads(archive.read("manifest.json"))

        def rows(name):
            return graph.rows(archive, manifest.get(name, name))

        def keyed(name, field):
            return graph.unique(rows(name), field)

        nodes = keyed("nodes", "Event_ID")
        edges = keyed("edges", "Link_ID")
        refs = keyed("sources.csv", "Source_ID")
        bindings = keyed("geography_node_bindings", "Event_ID")
        contexts = keyed("geography_edge_context", "Link_ID")
        geo = keyed("geography_entities", "Geo_ID")
        geo_refs = keyed("geography_sources", "Source_ID")
        relations = list(rows("geography_relations"))
        routes = keyed("edge_routes", "Link_ID")
        detection = keyed("detection_all_expansion.csv", "Event_ID")
        integration = keyed("current_integration", "Event_ID")
        graph.require(integration.keys() == detection.keys() <= nodes.keys(), "Обнаружение")
        for key, row in detection.items():
            row["integration"] = integration[key]["Graph_status_v0431c"]

        # Не загружаем в память все промежуточные версии широкого реестра.
        semantics = {}
        for row in rows("hypothesis_registry"):
            key = row["Link_ID"]
            fields = ("From_Event_ID", "To_Event_ID", "Target_Link_ID", "Relation_Class",
                      "Execution_Status")
            graph.require(key not in semantics and all(row[k] == edges[key][k] for k in fields), key)
            semantics[key] = {k: row[k] for k in (
                "Rule_ID", "Mechanism", "Metric_slope_sign_prior", "Legacy_sign_role",
                "Mirror_Link_ID", "Conditional_upstream_Link_ID", "Normalization_status",
                "Sign_differs_from_legacy", "Test_status", "Evidence_status")}
        graph.require(edges.keys() == semantics.keys() == routes.keys() == contexts.keys(), "Слои L")
        graph.require(nodes.keys() == bindings.keys(), "Слой E")
        scopes = keyed("geography_scope_map", "Scope_ID")
        families = keyed("families_all_expansion.csv", "Family_ID")
        for uid, row in nodes.items():
            group = row["Scenario_ID"]
            graph.require(not group or group in nodes or group in families, uid)
            graph.require(bindings[uid]["Scope_ID"] in scopes, uid)
        layers = {}
        for module, name in MODULES.items():
            specs = keyed(module + "_specs", name)
            overlay = keyed(module + "_overlay", "Link_ID")
            graph.require(overlay.keys() <= edges.keys(), module)
            for key, row in overlay.items():
                graph.require(row[name] in specs and routes[key]["Family_ID"] == row["Family_ID"], key)
                semantics[key][module] = row[name]
            layers[module] = (len(specs), len(overlay))
        layers["rules"] = Counter(r["kind"] for r in json.loads(archive.read(manifest["rule_catalog"])))
        layers["scope"] = len(scopes)
        layers["aliases"] = sum(1 for _ in rows("geography_aliases"))
        layers["corridors"] = sum(1 for _ in rows("geography_corridors"))
        layers["families"] = len(keyed("mirror_families", "Family_ID"))
        layers["pairs"] = len(keyed("mirror_pairs", "Pair_ID"))
    return Material(nodes, edges, refs, bindings, contexts, geo, geo_refs, relations, routes,
                    semantics, detection, layers, core.load())


def inventory(data):
    """Пересчёт по всем строкам. Числа из документации в расчёт не входят."""
    n, e, reg = data.nodes, data.edges, data.registry
    old = {"METRIC_CHANGE": "V", "STATE": "V", "PRIMARY_EVENT": "E", "RARE_SCENARIO": "E"}
    matrix, targets, temporal = Counter(), Counter(), Counter()
    touched = set()
    for key, row in n.items():
        opposite = row["Opposite_ID"]
        graph.require(not opposite or n[opposite]["Opposite_ID"] == key, key)
        graph.require(row["Canonical_Event_ID"] in n and row["Source_ID"] in data.refs, key)
        graph.require(row["Execution_Status"] == "HYPOTHESIS_ONLY", key)
        graph.require(all(g in data.geo for g in data.bindings[key]["Geo_IDs"].split("|") if g), key)
    for row in [*data.geo.values(), *data.relations]:
        graph.require(set(row["Source_ID"].split("|")) <= data.geo_refs.keys(), "Источник географии")
    for row in data.relations:
        graph.require(row["From_Geo_ID"] in data.geo and row["To_Geo_ID"] in data.geo, "География")
    for key, row in e.items():
        a, b = row["From_Event_ID"], row["To_Event_ID"]
        kind, target = row["Relation_Class"], row["Target_Link_ID"]
        graph.require(row["Execution_Status"] == "HYPOTHESIS_ONLY" and
                      data.routes[key]["Production_policy"] == "BLOCK_PENDING_TEST", key)
        graph.require(row["Source_ID"] in data.refs and
                      (not row["Root_Event_ID"] or row["Root_Event_ID"] in n), key)
        graph.require(bool(target) == (kind == "EDGE_MODIFIER"), key)
        if target:
            graph.require(e[target]["To_Event_ID"] == b and
                          e[target]["Relation_Class"] == "CAUSAL_CANDIDATE", key)
            targets[target] += 1
        matrix[kind + " " + old[n[a]["Node_Kind"]] + old[n[b]["Node_Kind"]]] += 1
        temporal[kind + " " + row["Temporal_Mode"]] += 1
        touched.update((a, b))
    facts = reg.records()
    pairs = [(consumer, record["source"]) for record in facts.values()
             for consumer in record.get("consumers", ())]
    return {
        "узлы": Counter(r["Node_Kind"] for r in n.values()),
        "узлы без рёбер": len(n.keys() - touched),
        "без порога": sum(not r["Threshold_Value"] for r in n.values()),
        "без окна": sum(not r["State_Validity_Window"] for r in n.values()),
        "пар противоположностей": sum(bool(r["Opposite_ID"]) for r in n.values()) // 2,
        "группы по размеру": Counter(Counter(r["Pair_Group_ID"] for r in n.values()
                                             if r["Pair_Group_ID"]).values()),
        "без группы": sum(not r["Pair_Group_ID"] for r in n.values()),
        "семейство вместо E": sum(bool(r["Scenario_ID"]) and r["Scenario_ID"] not in n
                                   for r in n.values()),
        "источники каталога": len(data.refs),
        "обнаружение": len(data.detection),
        "география": [len(data.geo), len(data.relations), len(data.geo_refs)],
        "привязки": Counter(r["Binding_status"] for r in data.bindings.values()),
        "контекст": Counter(r["Context_comparison"] for r in data.contexts.values()),
        "связи": Counter(r["Relation_Class"] for r in e.values()),
        "матрица": matrix,
        "время": temporal,
        "варианты связей": Counter(r["Relation_Type"] for r in e.values()),
        "по модификаторам на цель": Counter(targets.values()),
        "политика": Counter(r["Production_policy"] for r in data.routes.values()),
        "маршрут проверки": Counter(r["Review_route"] for r in data.routes.values()),
        "лаг": Counter(r["Lag_Encoding"] for r in e.values()),
        "вероятность или коэффициент": sum(any(r[k] for k in
            ("Conditional_Probability", "Baseline_Probability", "Effect_Coefficient"))
            for r in e.values()),
        "проектов на связь": Counter(sum(k in r for k in MODULES) for r in data.semantics.values()),
        "слои": data.layers,
        "роли M1": Counter(r["role"] for r in reg.objects.values()),
        "статус M1": Counter(r["status"] for r in facts.values()),
        "версии M1": Counter(r["status"] for r in reg.versions.values()),
        "потребителей в M1": Counter(len(r.get("consumers", ())) for r in facts.values()),
        "пар M1": [len(pairs), len(set(pairs))],
        "источники M1": len(reg.refs),
        "регистрация M1": [min(t for _, t in reg.versions), max(t for _, t in reg.versions)],
        "периоды M1 до": max(r["until"] for r in reg.versions.values() if r["status"] == "confirmed"),
        "направлений M1": len({r["sector"] for r in facts.values()}),
    }


if __name__ == "__main__":
    print(json.dumps(inventory(read_material()), ensure_ascii=False, indent=2, sort_keys=True))
