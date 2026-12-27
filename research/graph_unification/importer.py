"""Поток фактов опыта. Импорт отделён от запросов и численных механизмов."""
from .model import Fact, SNAPSHOT

NODES = {"PRIMARY_EVENT": "event", "METRIC_CHANGE": "change",
         "RARE_SCENARIO": "scenario", "STATE": "condition"}
ROLES = {"CAUSAL_CANDIDATE": "cause", "PREDICTOR": "signal",
         "EDGE_MODIFIER": "modify", "FEEDBACK_CANDIDATE": "feedback",
         "CONSISTENCY_CONSTRAINT": "conflict"}


def catalog(data):
    for prefix, sources in (("cat/", data.refs), ("geo/", data.geo_refs)):
        for uid, row in sources.items():
            yield Fact(prefix + uid, "ref", {}, dict(
                known=SNAPSHOT, origin="4.4.1", role="reference", url=row["URL"],
                label=row.get("Организация / вход", row.get("Description"))))
    for uid, row in data.geo.items():
        yield Fact(uid, "ref", {}, dict(
            known=SNAPSHOT, origin="4.4.1", role="place", label=row["Name_RU"],
            kind=row["Entity_type"], status=row["Reference_status"], date=row["Snapshot_date"],
            evidence={"geo/" + ref: uid for ref in row["Source_ID"].split("|")}))
    for index, row in enumerate(data.relations, 1):
        yield Fact(f"location/{index}", "geo",
                   dict(part=row["From_Geo_ID"], whole=row["To_Geo_ID"]), dict(
                       known=SNAPSHOT, origin="4.4.1", kind=row["Relation_type"],
                       status=row["Time_policy"], date=row["Snapshot_date"],
                       start=row["Valid_from"], end=row["Valid_to"],
                       evidence={"geo/" + ref: str(index) for ref in row["Source_ID"].split("|")}))
    for uid, row in data.nodes.items():
        binding = data.bindings[uid]
        props = dict(
            known=SNAPSHOT, origin="4.4.1", role="concept", kind=NODES[row["Node_Kind"]],
            label=row["Событие / триггер"], definition=row["Metric_or_Event"],
            version=row["Версия"], direction=row["Direction"], canonical=row["Canonical_Event_ID"],
            opposite=row["Opposite_ID"], scope=binding["Scope_ID"], raw_scope=row["Scope_Label_Raw"],
            binding=binding["Binding_status"], geo_role=binding["Binding_role"],
            locations=list(filter(None, binding["Geo_IDs"].split("|"))),
            threshold=row["Threshold_Value"] or None, window=row["State_Validity_Window"] or None,
            quality=row["Quality_Flags"], status=row["Execution_Status"],
            evidence={"cat/" + row["Source_ID"]: row["URL источника"]},
            groups=[name + "/" + row[field] for name, field in (
                ("pair", "Pair_Group_ID"), ("scenario", "Scenario_ID")) if row[field]])
        if uid in data.detection:
            d = data.detection[uid]
            props.update(detection=d["Detection_rule_candidate"], family=d["Family_ID"],
                         integration=d["integration"], baseline=d["Baseline"],
                         unit_hint=d["Единица / критерий"])
        yield Fact(uid, "ref", {}, props)
    for uid, row in data.edges.items():
        kind = ROLES[row["Relation_Class"]]
        a, b = row["From_Event_ID"], row["To_Event_ID"]
        if kind == "modify":
            ports = dict(state=a, target=row["Target_Link_ID"], y=b)
        elif kind == "conflict":
            ports = dict(left=a, right=b)
        else:
            ports = dict(x=a, y=b)
        route = data.routes[uid]
        yield Fact(uid, kind, ports, dict(
            known=SNAPSHOT, origin="4.4.1", evidence={"cat/" + row["Source_ID"]: uid},
            status=row["Execution_Status"], policy=route["Production_policy"],
            route=route["Review_route"], family=route["Family_ID"], pair=route["Pair_ID"],
            timing=row["Temporal_Mode"], lag=[row[k] for k in (
                "Lag_Encoding", "Lag_min", "Lag_max", "Lag_unit")],
            condition=row["Condition"], activation=row["Activation_Semantics"],
            effect=row["Effect"], sign=row["Metric_Effect_Sign"], subtype=row["Relation_Type"],
            root=row["Root_Event_ID"], context=data.contexts[uid]["Context_comparison"],
            quality=row["Quality_Flags"], review=data.semantics[uid]))


def m1(registry):
    for uid, row in registry.refs.items():
        yield Fact("doc/" + uid, "ref", {}, dict(
            known=row["retrieved"], origin="M1", role="document", label=row["title"],
            url=row["url"], publisher=row["origin"], published=row["published"], kind=row["kind"]))
    # У названий нет времени первой регистрации. Показываем только в полном снимке.
    for uid, row in registry.objects.items():
        yield Fact(uid, "ref", {}, dict(known=SNAPSHOT, origin="M1", **row))
    for (uid, stamp), row in registry.versions.items():
        confirmed = row["status"] == "confirmed"
        ports = dict(user=sorted(row["consumers"]), input=row["source"]) if confirmed else {}
        props = {k: row[k] for k in ("sector", "family", "product", "stage", "scope",
                                     "since", "until", "status", "use", "limit", "check")}
        props.update(known=stamp, origin="M1", evidence={
            "doc/" + key: text for key, text in row["evidence"].items()})
        yield Fact(uid, "needs" if confirmed else "open", ports, props)


def materialize(data):
    yield from catalog(data)
    yield from m1(data.registry)
