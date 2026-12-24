"""Read-only hypothesis exploration of the pinned graph; never an execution engine."""
from collections import Counter, defaultdict, deque
from decimal import Decimal, InvalidOperation
import io
import json
import zipfile

try:
    from . import graph as source
except ImportError:
    import graph as source

CAUSAL = {"CAUSAL_CANDIDATE", "FEEDBACK_CANDIDATE"}
CLASSES = CAUSAL | {"PREDICTOR", "EDGE_MODIFIER", "CONSISTENCY_CONSTRAINT"}
UNKNOWN = "UNKNOWN"


def clean(row):
    """Retain source field names and values; empty CSV fields become JSON null."""
    return {k: v if v != "" else None for k, v in row.items()} if row else None


def grouped(rows, key):
    index = defaultdict(list)
    for row in rows:
        index[row[key]].append(row)
    return {k: sorted(v, key=lambda x: x.get("Link_ID", "")) for k, v in index.items()}


def lag_total(edges):
    """Only add forward exact-hour intervals; calendar months require an anchor."""
    if any(e.get("Temporal_Mode") != "FORWARD" for e in edges):
        return {"status": UNKNOWN, "reason": "NON_FORWARD_OR_EPISODE_LAG"}
    enc = {e.get("Lag_Encoding") for e in edges}
    if enc != {"HOURS_EXACT"}:
        return {"status": UNKNOWN, "reason": "CALENDAR_ANCHOR_OR_UNKNOWN_LAG"}
    try:
        pairs = [(Decimal(e["Lag_min_hours"]), Decimal(e["Lag_max_hours"])) for e in edges]
        if any(not a.is_finite() or not b.is_finite() or a < 0 or a > b for a, b in pairs):
            raise ValueError
        return {"status": "CONDITIONAL_SUM", "unit": "hours",
                "min": float(sum(a for a, _ in pairs)), "max": float(sum(b for _, b in pairs))}
    except (KeyError, InvalidOperation, ValueError, TypeError):
        return {"status": UNKNOWN, "reason": "MISSING_OR_INVALID_LAG"}


class GraphRepository:
    """Indexed in-memory view of one verified release. Returned records are copies."""

    @classmethod
    def load(cls):
        with zipfile.ZipFile(io.BytesIO(source.archive())) as z:
            manifest = json.loads(z.read("manifest.json"))
            def layer(key):
                return list(source.rows(z, manifest[key]))
            return cls(list(source.rows(z, "nodes.csv")), list(source.rows(z, "edges.csv")),
                       registry=layer("hypothesis_registry"), semantics=layer("causal_semantics"),
                       routes=layer("edge_routes"), economic=layer("economic_review"),
                       conditions=layer("conditional_queue"), entities=layer("geography_entities"),
                       aliases=layer("geography_aliases"), bindings=layer("geography_node_bindings"),
                       relations=layer("geography_relations"), geo_edges=layer("geography_edge_context"),
                       queue=layer("current_operationalization_queue"), followup=layer("current_followup"),
                       manifest=manifest, sha256=source.SHA)

    def __init__(self, nodes, edges, *, registry=(), semantics=(), routes=(), economic=(),
                 conditions=(), entities=(), aliases=(), bindings=(), relations=(),
                 geo_edges=(), queue=(), followup=(), manifest=None, sha256=None):
        nodes, edges = list(nodes), list(edges)
        self._nodes = source.unique(nodes, "Event_ID")
        self._edges = source.unique(edges, "Link_ID")
        for edge in self._edges.values():
            source.require(edge["Relation_Class"] in CLASSES, "Unknown relation class")
            source.require(edge["From_Event_ID"] in self._nodes and edge["To_Event_ID"] in self._nodes,
                           "Unknown edge endpoint")
        self._out = grouped(edges, "From_Event_ID")
        self._in = grouped(edges, "To_Event_ID")
        self._mod = grouped([e for e in edges if e["Relation_Class"] == "EDGE_MODIFIER"], "Target_Link_ID")
        self._layers = {k: source.unique(v, "Link_ID") for k, v in
                        (("registry", registry), ("semantics", semantics), ("route", routes),
                         ("economic_review", economic), ("geography", geo_edges))}
        self._conditions = grouped(conditions, "Link_ID")
        self._entities = source.unique(entities, "Geo_ID")
        self._bindings = source.unique(bindings, "Event_ID")
        self._relations = list(relations)
        self._aliases = defaultdict(set)
        for a in aliases:
            self._aliases[a["Alias_normalized"]].add(a["Geo_ID"])
        self._queue = grouped(queue, "Family_ID")
        self._followup = grouped(followup, "Family_ID")
        self.manifest = manifest or {}
        self.sha256 = sha256

    def get_event(self, event_id):
        return clean(self._nodes[event_id])

    def get_edge(self, link_id):
        return clean(self._edges[link_id])

    def search(self, text="", *, node_kind=None, category=None, limit=50):
        needle = text.casefold().replace("ё", "е")
        return [clean(n) for _, n in sorted(self._nodes.items())
                if (not node_kind or n.get("Node_Kind") == node_kind)
                and (not category or n.get("Категория") == category)
                and needle in " ".join(n.get(k, "") for k in ("Event_ID", source.NAME,
                    "Metric_or_Event", "Scope_Label_Raw")).casefold().replace("ё", "е")][:limit]

    def _incident(self, index, event_id, classes):
        self.get_event(event_id)
        if isinstance(classes, str):
            classes = {classes}
        return [clean(e) for e in index.get(event_id, []) if classes is None or e["Relation_Class"] in classes]

    def outgoing(self, event_id, classes=None):
        return self._incident(self._out, event_id, classes)

    def incoming(self, event_id, classes=None):
        return self._incident(self._in, event_id, classes)

    def modifiers(self, link_id):
        self.get_edge(link_id)
        return [clean(e) for e in self._mod.get(link_id, [])]

    def opposite(self, event_id):
        key = self.get_event(event_id).get("Opposite_ID")
        return self.get_event(key) if key in self._nodes else None

    def resolve_geography(self, text):
        import unicodedata
        if not text:
            return None
        if text in self._entities:
            return clean(self._entities[text])
        norm = " ".join(unicodedata.normalize("NFKC", text).casefold().replace("ё", "е").replace("’", "'").split())
        ids = self._aliases.get(norm, set())
        if not ids:
            # ISO English labels may use inverted official names, e.g. Venezuela, ...
            # Exact unique prefix only, never fuzzy matching or exposure inference.
            ids = {k for k, row in self._entities.items()
                   if row.get("Name_EN", "").split(",", 1)[0].casefold() == norm}
        return clean(self._entities[next(iter(ids))]) if len(ids) == 1 else None

    def geography(self, event_id, context=None):
        self.get_event(event_id)
        binding = self._bindings.get(event_id, {})
        ids = set(filter(None, binding.get("Geo_IDs", "").split("|")))
        entity = self.resolve_geography(context)
        status = UNKNOWN
        related = []
        if entity:
            key = entity["Geo_ID"]
            related = [clean(r) for r in self._relations if
                       (r["From_Geo_ID"] == key and r["To_Geo_ID"] in ids) or
                       (r["To_Geo_ID"] == key and r["From_Geo_ID"] in ids)]
            if key in ids and binding.get("Binding_status") == "DIRECT_REFERENCE":
                status = "REFERENCE_MATCH"
            elif key in ids:
                status = "CONTEXT_ANCHOR_ONLY"
            elif related:
                status = "RELATED_REFERENCE_ONLY"
            elif (binding.get("Binding_status") == "DIRECT_REFERENCE"
                  and binding.get("Scope_type") == "COUNTRY_OR_AREA"
                  and len(ids) == 1 and entity["Entity_type"] == "COUNTRY_OR_AREA"
                  and all(self._entities[i]["Entity_type"] == "COUNTRY_OR_AREA" for i in ids)):
                status = "REFERENCE_MISMATCH"
        return {"binding": clean(binding), "entities": [clean(self._entities[i]) for i in sorted(ids)],
                "context_status": status, "relations": related, "exposure_status": UNKNOWN}

    def edge_details(self, link_id):
        e = self.get_edge(link_id)
        layers = {k: clean(v.get(link_id)) for k, v in self._layers.items()}
        reg = layers["registry"] or {}
        route = layers["route"] or {}
        family = route.get("Family_ID")
        direction = reg.get("Target_direction")
        return {"link_id": link_id, "source": e, **layers,
                "conditions": {"text": e.get("Condition"), "status": UNKNOWN,
                               "conditional_queue": [clean(r) for r in self._conditions.get(link_id, [])]},
                "family_queue": [clean(r) for r in self._queue.get(family, [])],
                "family_followup": [clean(r) for r in self._followup.get(family, [])],
                "target_direction": direction if direction in ("UP", "DOWN") else UNKNOWN,
                "effect_role": reg.get("Legacy_sign_role") or UNKNOWN,
                "modifier_role": e.get("Activation_Semantics") if e.get("Relation_Class") == "EDGE_MODIFIER" else None,
                "lag": {k: e.get(k) for k in ("Lag_min", "Lag_max", "Lag_unit", "Lag_Encoding",
                                             "Lag_min_hours", "Lag_max_hours", "Temporal_Mode")},
                "execution_allowed": False, "quantitative_status": "BLOCKED_UNCALIBRATED",
                "modifier_ids": [m["Link_ID"] for m in self.modifiers(link_id)]}

    def coverage(self):
        counts = defaultdict(Counter)
        for key, n in self._nodes.items():
            c = counts[n.get("Категория")]
            c["nodes"] += 1
            es = self._out.get(key, [])
            c["with_causal_outgoing"] += any(e["Relation_Class"] == "CAUSAL_CANDIDATE" for e in es)
            c["with_feedback_outgoing"] += any(e["Relation_Class"] == "FEEDBACK_CANDIDATE" for e in es)
            for e in es:
                c[e["Relation_Class"]] += 1
        fields = ["nodes", "with_causal_outgoing", "with_feedback_outgoing"] + sorted(CLASSES)
        return {k: {f: v[f] for f in fields} for k, v in sorted(counts.items())}

    def explore(self, event_id, max_depth=3, geography=None, max_paths=200, max_nodes=300, max_edges=600):
        self.get_event(event_id)
        for key, val, low, high in (("max_depth", max_depth, 0, 20), ("max_paths", max_paths, 1, 10000),
                                     ("max_nodes", max_nodes, 1, 10000), ("max_edges", max_edges, 1, 20000)):
            if not isinstance(val, int) or not low <= val <= high:
                raise ValueError(f"{key} must be {low}..{high}")
        nodes, edges, paths, cycles, warnings = {event_id}, {}, [], [], set()
        reached = {event_id}
        todo = deque([((event_id,), ())])
        def include(e):
            key = e["Link_ID"]
            endpoints = {e["From_Event_ID"], e["To_Event_ID"]}
            if len(nodes | endpoints) > max_nodes or (key not in edges and len(edges) >= max_edges):
                warnings.add("SUBGRAPH_LIMIT")
                return False
            nodes.update(endpoints)
            edges[key] = e
            return True

        while todo:
            ns, ls = todo.popleft()
            outgoing = [e for e in self._out.get(ns[-1], []) if e["Relation_Class"] in CAUSAL]
            if len(ls) >= max_depth:
                if outgoing:
                    warnings.add("DEPTH_LIMIT")
                continue
            for e in outgoing:
                target, link = e["To_Event_ID"], e["Link_ID"]
                if len(paths) >= max_paths:
                    warnings.add("PATH_LIMIT")
                    break
                if not include(e):
                    continue
                new_nodes, new_links = ns + (target,), ls + (link,)
                feedback = e["Relation_Class"] == "FEEDBACK_CANDIDATE"
                repeated = target in ns
                reached.add(target)
                info = self.edge_details(link)
                # Check every prefix, not just the final edge. A dependency must
                # already occur before the dependent edge, not later in the path.
                unmet = []
                for i, key in enumerate(new_links):
                    dep = self._layers["registry"].get(key, {}).get("Conditional_upstream_Link_ID")
                    if dep and dep not in new_links[:i]:
                        unmet.append({"link_id": key, "required_link_id": dep})
                path = {"event_ids": list(new_nodes), "link_ids": list(new_links),
                        "depth": len(new_links), "target_direction": info["target_direction"],
                        "target_node_direction": self._nodes[target].get("Direction") or UNKNOWN,
                        "review_routes": [{"link_id": k,
                                           "route": (self._layers["route"].get(k) or {}).get("Review_route", UNKNOWN),
                                           "production_policy": (self._layers["route"].get(k) or {}).get("Production_policy", UNKNOWN)}
                                          for k in new_links],
                        "status": "CONDITIONAL_HYPOTHESIS", "execution_allowed": False,
                        "feedback": feedback, "repeated_node": repeated,
                        "dependency_status": UNKNOWN if unmet else "NO_UNMET_RECORDED_DEPENDENCY",
                        "unmet_dependencies": unmet,
                        "conditions": [{"link_id": k, "status": UNKNOWN,
                                        "text": self._edges[k].get("Condition") or None} for k in new_links],
                        "lags": [dict(link_id=k, **self.edge_details(k)["lag"]) for k in new_links],
                        "total_lag": lag_total([self._edges[k] for k in new_links])}
                paths.append(path)
                if repeated:
                    cycles.append(list(new_links))
                # NEXT_EPISODE never becomes a same-episode continuation.
                if not repeated and not feedback:
                    todo.append((new_nodes, new_links))
        # Attach informational edges only to reached nodes, not recursively to their endpoints.
        for key in sorted(reached):
            for e in sorted(self._in.get(key, []) + self._out.get(key, []), key=lambda r: r["Link_ID"]):
                if e["Relation_Class"] in {"PREDICTOR", "CONSISTENCY_CONSTRAINT", "FEEDBACK_CANDIDATE"}:
                    include(e)
                if e["Relation_Class"] == "EDGE_MODIFIER" and e["From_Event_ID"] == key:
                    target = self._edges.get(e.get("Target_Link_ID"))
                    if target and include(target):
                        include(e)
        for key in sorted(edges.copy()):
            for e in self._mod.get(key, []):
                include(e)
        alternatives = []
        for key in sorted(reached):
            opp = self.opposite(key)
            if opp:
                opposite_id = opp["Event_ID"]
                if opposite_id not in nodes and len(nodes) < max_nodes:
                    nodes.add(opposite_id)
                if opposite_id in nodes:
                    alternatives.append({"event_id": key, "opposite_event_id": opposite_id,
                                         "both_reached": opposite_id in reached})
                else:
                    warnings.add("SUBGRAPH_LIMIT")
        by_metric = defaultdict(list)
        for p in paths:
            n = self._nodes[p["event_ids"][-1]]
            if p["target_direction"] in ("UP", "DOWN") and n.get("Metric_or_Event") and n.get("Scope_Label_Raw"):
                by_metric[(n["Metric_or_Event"], n["Scope_Label_Raw"])].append(p)
        conflicts = [{"metric": k[0], "scope": k[1],
                      "paths": [{"link_ids": p["link_ids"], "direction": p["target_direction"]} for p in ps]}
                     for k, ps in sorted(by_metric.items()) if {p["target_direction"] for p in ps} == {"UP", "DOWN"}]
        details = [self.edge_details(k) for k in sorted(edges)]
        traversed = {k for p in paths for k in p["link_ids"]}
        for detail in details:
            detail["traversed"] = detail["link_id"] in traversed
        result_nodes = [{"event_id": k, "source": self.get_event(k), "geography": self.geography(k, geography),
                         "causally_reached": k in reached} for k in sorted(nodes)]
        if geography and not self.resolve_geography(geography):
            warnings.add("UNKNOWN_OR_AMBIGUOUS_GEOGRAPHY")
        return {"graph_version": "4.4.1", "graph_sha256": self.sha256, "mode": "HYPOTHESIS_EXPLORATION",
                "root_event": next(n for n in result_nodes if n["event_id"] == event_id),
                "context": {"geography": geography, "resolved_geography": self.resolve_geography(geography),
                            "max_depth": max_depth, "max_paths": max_paths, "max_nodes": max_nodes, "max_edges": max_edges},
                "summary": {"nodes": len(nodes), "edges": len(edges), "paths": len(paths),
                            "causally_reached": len(reached), "paths_by_depth": dict(Counter(p["depth"] for p in paths)),
                            "executable_edges": 0},
                "nodes": result_nodes, "edges": details, "causal_paths": paths,
                "predictors": [e for e in details if e["source"]["Relation_Class"] == "PREDICTOR"],
                "modifiers": [e for e in details if e["source"]["Relation_Class"] == "EDGE_MODIFIER"],
                "constraints": [e for e in details if e["source"]["Relation_Class"] == "CONSISTENCY_CONSTRAINT"],
                "alternatives": alternatives, "contradictions": conflicts, "cycles": cycles,
                "reached_constraint_candidates": [e["link_id"] for e in details
                    if e["source"]["Relation_Class"] == "CONSISTENCY_CONSTRAINT"
                    and {e["source"]["From_Event_ID"], e["source"]["To_Event_ID"]} <= reached],
                "warnings": sorted(warnings),
                "limitations": ["ALL_EDGES_HYPOTHESES_NOT_EXECUTABLE", "CONDITIONS_NOT_EVALUATED",
                                "NO_CALIBRATED_EFFECT_OR_PROBABILITY", "GEOGRAPHY_REFERENCE_NOT_EXPOSURE",
                                "NO_SAME_EPISODE_FEEDBACK_PROPAGATION", "NO_AUTOMATIC_SIGN_MULTIPLICATION",
                                "REVIEW_ROUTE_IS_NOT_CAUSAL_IDENTIFICATION",
                                "REFERENCE_MISMATCH_DOES_NOT_PROVE_NO_TRANSMISSION"]}
