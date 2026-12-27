"""Проверка запросами, независимо от формата сохранения графа."""
import csv
from collections import Counter

from . import examples as ex
from .model import BLOCKED, HYPOTHESIS, View, check

COLUMNS = ("ID", "версия/знание", "слой", "адрес в G", "основания", "структурный ответ",
           "предметная проверка", "автоматический расчёт", "граница интерпретации")
REVIEWED = {k: "S1" for k in ex.RATES}
REVIEWED.update({k: "S3" for k in ex.CHIPS})
REVIEWED.update({k: "S4" for k in ex.MIXED if k.startswith(("E", "L"))})
REVIEWED.update({k: "S2" for k in ("B090", "B093", "NIP-RES", "AL-UK", "CF-CO2", "NIP-UK")})


def catalog_answer(g, uid, r):
    """Проверяем аргументы в их действительной роли, в том числе адрес связи."""
    f = g.rows[uid]
    a, b = r["From_Event_ID"], r["To_Event_ID"]
    kind = r["Relation_Class"]
    if kind == "CAUSAL_CANDIDATE":
        ok = b in g.possible(a) and uid in g.links(a, "cause", "x") and f.ports["y"] == b
    elif kind == "PREDICTOR":
        ok = uid in g.links(b, "signal", "y") and f.ports["x"] == a
    elif kind == "CONSISTENCY_CONSTRAINT":
        ok = uid in g.links(a, "conflict", "left") and uid in g.links(b, "conflict", "right")
    elif kind == "FEEDBACK_CANDIDATE":
        ok = (uid in g.links(a, "feedback", "x") and f.ports["y"] == b and
              f.p["timing"] == "NEXT_EPISODE")
    else:
        target = r["Target_Link_ID"]
        ok = (kind == "EDGE_MODIFIER" and uid in g.links(target, "modify", "target") and
              uid in g.links(b, "modify", "y") and f.ports["state"] == a and g.rows[target].ports["y"] == b and
              f.p["activation"] == r["Activation_Semantics"])
    check(ok and f.p["condition"] == r["Condition"] and f.p["status"] == HYPOTHESIS
          and f.p["policy"] == BLOCKED and f.p["lag"] == [
              r[k] for k in ("Lag_Encoding", "Lag_min", "Lag_max", "Lag_unit")], uid)


def audit(data, records, output=None):
    """Объединение периодов используется исключительно для аудита структуры."""
    g = View(records, None)
    all_rows = {r.key: r for r in records}
    check(len(records) == len(all_rows), "Дубликаты версий")
    seen, counts = set(), Counter()
    writer = csv.writer(output, lineterminator="\n") if output else None
    if writer:
        writer.writerow(COLUMNS)

    def put(f, layer, answer, limit):
        check(f.key not in seen and all(k in g.rows for k in f.refs()), f.uid)
        seen.add(f.key)
        counts[layer] += 1
        check(f.p["origin"] in ("M1", "4.4.1"), f.uid)
        checked = REVIEWED.get(f.uid) if f == g.rows[f.uid] else None
        if checked:
            counts["контроль предметного ответа"] += 1
        if writer:
            writer.writerow([f.uid.split("/", 1)[-1] if f.uid.startswith(("doc/", "cat/", "geo/"))
                             else f.uid, f.p["known"], layer, f.op + "/" + f.uid,
                             "|".join(sorted(f.p.get("evidence", {}))) or f.p["origin"],
                             answer, checked or "не проверен отдельно", "нет", limit])

    for uid, row in data.nodes.items():
        f = g.rows[uid]
        props = f.p
        check(props["definition"] == row["Metric_or_Event"] and
              props["direction"] == row["Direction"] and props["opposite"] == row["Opposite_ID"]
              and props["scope"] == data.bindings[uid]["Scope_ID"]
              and props["locations"] == list(filter(None, data.bindings[uid]["Geo_IDs"].split("|")))
              and props["evidence"] == {"cat/" + row["Source_ID"]: row["URL источника"]}, uid)
        for field, role in (("Pair_Group_ID", "pair"), ("Scenario_ID", "scenario")):
            if row[field]:
                check(uid in g.members[role + "/" + row[field]], uid)
        put(f, "E", props["kind"] + " · " + props["direction"] + " · " + props["scope"],
            "составное определение" if uid == "E0651" else "шаблон без порога · " + props["binding"])
    for uid, row in data.edges.items():
        catalog_answer(g, uid, row)
        f = g.rows[uid]
        check(f.p["evidence"] == {"cat/" + row["Source_ID"]: uid} and
              f.p["route"] == data.routes[uid]["Review_route"] and
              f.p["context"] == data.contexts[uid]["Context_comparison"], uid)
        put(f, "L", str(f.ports), HYPOTHESIS + " · " + f.p["route"])
    reg = data.registry
    for uid, obj in reg.objects.items():
        f = g.rows[uid]
        check(f.p["role"] == obj["role"] and f.p["label"] == obj["label"], uid)
        put(f, "объект M1", obj["role"], "нет датированной версии названия")
    for (uid, stamp), row in reg.versions.items():
        f = all_rows[uid, stamp]
        check(all(f.p[k] == row[k] for k in ("status", "since", "until", "sector", "family",
                  "product", "stage", "scope", "use", "limit", "check")) and
              f.p["evidence"] == {"doc/" + k: v for k, v in row["evidence"].items()}, uid)
        current = f == g.rows[uid]
        if row["status"] == "confirmed":
            check(f.op == "needs" and set(f.ports["user"]) == set(row["consumers"])
                  and f.ports["input"] == row["source"], uid)
            if current:
                for user in row["consumers"]:
                    check((row["source"], uid) in g.up[user] and (user, uid) in g.down[row["source"]], uid)
            limit = "не задан объём"
        else:
            check(f.op == "open" and not f.ports, uid)
            limit = "нет допуска к обходу"
        put(f, "ограничение M1" if current else "прежняя версия M1",
            f.p["status"] + " " + str(f.ports), limit)
    for uid, r in reg.refs.items():
        f = g.rows["doc/" + uid]
        check((f.p["url"], f.p["known"], f.p["published"]) ==
              (r["url"], r["retrieved"], r["published"]), uid)
        put(f, "основание M1", f.p["publisher"], "происхождение требует проверки")
    for uid, row in data.geo.items():
        f = g.rows[uid]
        check(f.p["kind"] == row["Entity_type"], uid)
        put(f, "место", f.p["kind"], "справочный слой")
    for i, row in enumerate(data.relations, 1):
        f = g.rows[f"location/{i}"]
        check(f.uid in g.links(row["From_Geo_ID"], "geo", "part") and
              f.ports["whole"] == row["To_Geo_ID"] and f.p["kind"] == row["Relation_type"], f.uid)
        put(f, "геосвязь", f.p["kind"], "справочный слой")
    for name, sources in (("cat/", data.refs), ("geo/", data.geo_refs)):
        for uid, row in sources.items():
            f = g.rows[name + uid]
            check(f.p["url"] == row["URL"], uid)
            put(f, "справочник источников", name, "нет даты получения сообщения")
    check(seen == all_rows.keys(), "Пропуск в классификации")
    counts["всего версий"] = len(seen)
    return dict(counts)
