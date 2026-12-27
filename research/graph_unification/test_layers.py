"""Дополнительные сверки P6. Включая ID справочных и архивных строк вне рабочего G."""
import argparse
import csv
import io
import json
import re
import unittest
from collections import Counter
from pathlib import Path
from zipfile import ZipFile

from tools import graph

from .audit import audit
from .incidence import Compact
from .model import BLOCKED, HYPOTHESIS, View
from .sources import MODULES
from .test_trials import source


def ledger(stream=None):
    """Имя файла и номер записи различают одноимённые ключи из разных выпусков."""
    tally = Counter()
    writer = csv.writer(stream, lineterminator="\n") if stream else None
    if writer:
        writer.writerow(("таблица", "запись", "поля ID", "представление", "ключ для поиска",
                         "автоматический расчёт"))
    with ZipFile(io.BytesIO(graph.archive())) as z:
        manifest = json.loads(z.read("manifest.json"))
        active = {v: k for k, v in manifest.items() if v.endswith(".csv")}
        main = {"nodes": "Event_ID", "edges": "Link_ID", "sources.csv": "Source_ID",
                "geography_entities": "Geo_ID", "geography_sources": "Source_ID",
                "geography_relations": None}
        properties = {"current_integration": "Event_ID", "detection_all_expansion.csv": "Event_ID",
                      "geography_node_bindings": "Event_ID", "geography_edge_context": "Link_ID",
                      "hypothesis_registry": "Link_ID", "edge_routes": "Link_ID",
                      "geography_scope_map": "Scope_ID", "mirror_pairs": "Pair_ID",
                      "mirror_families": "Family_ID", "families_all_expansion.csv": "Family_ID"}
        for mod, key in MODULES.items():
            properties[mod + "_specs"] = key
            properties[mod + "_overlay"] = "Link_ID"
        for name in sorted(n for n in z.namelist() if n.endswith(".csv")):
            table = active.get(name, name)
            tally["таблиц"] += 1
            if table in main:
                kind, field = "запись G", main[table]
            elif table in properties:
                kind, field = "ключ или поле в G", properties[table]
            elif name in active:
                kind, field = "сопровождение без отдельного переноса", None
            else:
                kind, field = "только архив", None
            with z.open(name) as raw, io.TextIOWrapper(raw, encoding="utf-8-sig", newline="") as src:
                rows = csv.reader(src)
                columns = next(rows)
                ids = [(i, s) for i, s in enumerate(columns)
                       if re.search(r"(^|_)ids?(_|$)", s, re.I)]
                idx = columns.index(field) if field else None
                for n, row in enumerate(rows, 1):
                    tally[kind] += 1
                    address = row[idx] if idx is not None else ""
                    if table == "geography_relations":
                        address = f"location/{n}"
                    if field:
                        graph.require(address, name)
                    if writer:
                        keys = {k: row[i] for i, k in ids if i < len(row) and row[i]}
                        writer.writerow([name, n, json.dumps(keys, ensure_ascii=False, sort_keys=True),
                                         kind, address, "нет"])
    return dict(tally)


class Layers(unittest.TestCase):
    def test_export_keys(self):
        data, rows = source()
        stored = tuple(Compact(rows).records())
        stream = io.StringIO()
        audit(data, stored, stream)
        stream.seek(0)
        seen, short, subjects = set(), Counter(), set()
        expected = {r.key: r.op for r in stored}
        for r in csv.DictReader(stream):
            op, uid = r["адрес в G"].split("/", 1)
            version = r["версия/знание"]
            self.assertNotIn((uid, version), seen)
            self.assertEqual(op, expected[uid, version])
            seen.add((uid, version))
            short[r["слой"], r["ID"], version] += 1
            subjects.add(uid)
            self.assertEqual(r["автоматический расчёт"], "нет")
            if uid in {"cat/EIA", "cat/ECB", "geo/EIA", "geo/ECB"}:
                self.assertEqual((op, r["ID"]), ("ref", uid.split("/")[1]))
        self.assertEqual({key for (_, key, _), n in short.items() if n > 1}, {"ECB", "EIA"})
        self.assertEqual((len(short), len(subjects), len(seen)), (32225, 32214, 32227))
        self.assertEqual(seen, expected.keys())

    def test_ledger(self):
        self.assertEqual(ledger(), {
            "таблиц": 184, "только архив": 224219, "сопровождение без отдельного переноса": 25141,
            "ключ или поле в G": 80872, "запись G": 31627})

    def test_scopes_and_routes(self):
        data, rows = source()
        g = View(Compact(rows).records(), None)
        self.assertEqual(sum(len(r.p.get("evidence", {})) for r in rows), 32571)
        self.assertEqual(len([r for r in rows if r.op == "ref"]), 16140)
        self.assertEqual(sum(1 for r in g.by_op["needs"] for _ in r.ports["user"]), 106)
        with (graph.ROOT / "dependencies/data/r003.csv").open(encoding="utf-8", newline="") as src:
            unlinked = graph.unique(csv.DictReader(src), "Event_ID")
        self.assertEqual(len(unlinked), 93)
        for key, row in unlinked.items():
            p = g.rows[key].p
            self.assertEqual((row["scope"], row["direction"], row["status"]),
                             (p["raw_scope"], p["direction"], p["integration"]), key)
            self.assertEqual((row["degree"], row["status"]), ("0", "UNLINKED_REVIEW"))
            self.assertFalse(any(g.links(key, kind, role) for kind, role in (
                ("cause", "x"), ("cause", "y"), ("signal", "x"), ("signal", "y"),
                ("feedback", "x"), ("feedback", "y"), ("modify", "state"), ("modify", "y"),
                ("conflict", "left"), ("conflict", "right"))))
        with ZipFile(io.BytesIO(graph.archive())) as z:
            names = json.loads(z.read("manifest.json"))

            def keyed(layer, key):
                return graph.unique(graph.rows(z, names.get(layer, layer)), key)

            scopes = Counter(r.p["scope"] for r in g.by_op["ref"] if r.p["role"] == "concept")
            for key, row in keyed("geography_scope_map", "Scope_ID").items():
                self.assertEqual(scopes[key], int(row["Node_count"]), key)
                self.assertEqual(row["Execution_status"], HYPOTHESIS)
            self.assertEqual(len(scopes), 1578)
            for row in graph.rows(z, names["geography_aliases"]):
                self.assertEqual(g.rows[row["Geo_ID"]].p["role"], "place")
                self.assertEqual(row["Status"], "REFERENCE_ONLY")
            for key, row in keyed("geography_corridors", "Corridor_ID").items():
                self.assertEqual(g.rows[key].p["role"], "place")
                self.assertTrue(set(filter(None, row["Endpoint_Geo_IDs"].split("|"))) <= data.geo.keys())
                self.assertEqual(row["Execution_status"], HYPOTHESIS)
            families = keyed("families_all_expansion.csv", "Family_ID")
            self.assertEqual(set(families), {g.rows[k].p["family"] for k in data.detection})
            self.assertEqual(len(families), 375)
            for key, row in data.detection.items():
                self.assertEqual(g.rows[key].p["detection"], row["Detection_rule_candidate"])
                self.assertEqual(g.rows[key].p["integration"], row["integration"])
            routes = keyed("family_routes", "Family_ID")
            self.assertEqual(routes.keys(), keyed("mirror_families", "Family_ID").keys())
            self.assertEqual(len(routes), 195)
            paired = set()
            pairs = keyed("mirror_pairs", "Pair_ID")
            for key, row in pairs.items():
                family = row["Family_ID"]
                self.assertEqual(routes[family]["Automatic_execution"], "NO")
                for column in ("Priority_Link_ID", "Mirror_Link_ID"):
                    k = row[column]
                    self.assertNotIn(k, paired)
                    p = g.rows[k].p
                    self.assertEqual((p["pair"], p["family"], p["policy"], p["route"]),
                                     (key, family, BLOCKED, routes[family]["Review_route"]), k)
                    paired.add(k)
            self.assertEqual((len(pairs), len(paired)), (945, 1890))
            self.assertEqual(paired, {k for k in data.edges if g.rows[k].p["pair"]})
            overlays = Counter()
            for mod, field in MODULES.items():
                specs = keyed(mod + "_specs", field)
                catalog = json.loads(z.read(names[mod + "_catalog"]))
                if mod == "rule":
                    expected = {r["rule_id"] for r in catalog}
                elif mod in ("forecast", "causal_study"):
                    expected = {r[field.lower()] for r in catalog.values()}
                else:
                    section = {"metric": "family_specs", "common_factor": "specs", "direction": "families"}
                    expected = {r[field] for r in catalog[section[mod]]}
                self.assertEqual(expected, set(specs), mod)
                addressed = set()
                for key, r in keyed(mod + "_overlay", "Link_ID").items():
                    code = g.rows[key].p["review"][mod]
                    self.assertEqual(code, r[field])
                    self.assertEqual(specs[code]["Production_policy"], BLOCKED)
                    self.assertEqual(specs[code]["Family_ID"], g.rows[key].p["family"])
                    self.assertEqual(r["Pair_ID"], g.rows[key].p["pair"])
                    addressed.add(code)
                    overlays[key] += 1
                self.assertEqual(addressed, expected, mod)
            self.assertEqual(set(overlays), paired)
            self.assertEqual(Counter(overlays.values()), {1: 1880, 2: 10})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="новый CSV с ID, включая исторические повторы")
    args = parser.parse_args()
    if args.out:
        with args.out.open("x", encoding="utf-8", newline="") as stream:
            print(ledger(stream))
    else:
        print(ledger())
