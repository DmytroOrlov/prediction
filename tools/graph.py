"""Read the pinned graph from a clean checkout. No state, network or pip needed."""
import argparse
import csv
import hashlib
import io
import json
import zipfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GRAPH = ROOT / "graph"
FILE = "market_events_v0441_graph.zip"
SHA = "39275d4287878315e8c7f72bcaba5c1b6fba1a96e6ff97f84693fe8db9bf437e"
NAME = "Событие / триггер"
INDEX = GRAPH / "index"


def require(value, message):
    if not value:
        raise ValueError(message)


def archive():
    data = (GRAPH / "releases" / FILE).read_bytes()
    require(hashlib.sha256(data).hexdigest() == SHA, "Graph archive SHA-256 mismatch")
    return data


def rows(z, name):
    with z.open(name) as raw, io.TextIOWrapper(raw, encoding="utf-8-sig", newline="") as stream:
        yield from csv.DictReader(stream)


def unique(items, key):
    result = {}
    for row in items:
        k = row[key]
        require(k and k not in result, f"Duplicate or missing {key} {k}")
        result[k] = row
    return result


def check(z):
    require(len(set(z.namelist())) == len(z.namelist()) == 260, "Archive inventory")
    require(z.testzip() is None, "Bad ZIP member")
    for name in ("nodes.csv", "edges.csv"):
        require((GRAPH / "data" / name).read_bytes() == z.read(name), f"Release mismatch: {name}")
    for p in (GRAPH / "source").iterdir():
        if p.is_file() and p.name in z.namelist():
            require(p.read_bytes() == z.read(p.name), p.name)
    require(all((GRAPH / "source" / n).exists() for n in z.namelist() if n.endswith(".py")), "Missing source")
    nodes = unique(rows(z, "nodes.csv"), "Event_ID")
    edges = unique(rows(z, "edges.csv"), "Link_ID")
    geo = unique(rows(z, "geo_entities_v0441.csv"), "Geo_ID")
    relations = list(rows(z, "geo_relations_v0441.csv"))
    require((len(nodes), len(edges), len(geo), len(relations)) == (15136,15437,454,478), "Counts")
    for r in relations:
        require(r["From_Geo_ID"] in geo and r["To_Geo_ID"] in geo, "Unknown geographic endpoint")
    bindings = unique(rows(z, "node_geo_bindings_v0441.csv"), "Event_ID")
    require(bindings.keys() == nodes.keys(), "Geography alignment")
    for k, r in bindings.items():
        require(all(i in geo for i in r["Geo_IDs"].split("|") if i), k)
    for k, r in edges.items():
        require(r["From_Event_ID"] in nodes and r["To_Event_ID"] in nodes, k)
        require(not r["Target_Link_ID"] or r["Target_Link_ID"] in edges, k)
        require(r["Execution_Status"] == "HYPOTHESIS_ONLY", k)
    for name in ["edge_geo_context_v0441.csv","hypothesis_registry_v0433b333.csv","edge_routes_v0433b4.csv"]:
        visited = set()
        for r in rows(z, name):
            k = r["Link_ID"]
            require(k in edges and k not in visited, name + " " + k)
            visited.add(k)
            for field in ["From_Event_ID", "To_Event_ID"]:
                if field in r:
                    require(r[field] == edges[k][field], k)
            if "Production_policy" in r:
                require(r["Production_policy"] == "BLOCK_PENDING_TEST", k)
        require(visited == edges.keys(), name)
    return dict(sha256=SHA, members=len(z.namelist()), nodes=len(nodes), edges=len(edges),
                categories=len({n["Категория"] for n in nodes.values()}),
                node_kind=Counter(n["Node_Kind"] for n in nodes.values()),
                relation_class=Counter(e["Relation_Class"] for e in edges.values()),
                geo_entities=len(geo), geo_relations=len(relations), executable_edges=0)


def event(z, key, limit):
    item = next((r for r in rows(z, "nodes.csv") if r["Event_ID"] == key), None)
    require(item, "Unknown Event_ID " + key)
    binding = next(r for r in rows(z, "node_geo_bindings_v0441.csv") if r["Event_ID"] == key)
    links = [r for r in rows(z, "edges.csv") if key in (r["From_Event_ID"],r["To_Event_ID"])]
    return dict(id=key, label=item[NAME], category=item["Категория"], binding=binding,
                incident=len(links), edges=[{k:r[k] for k in ("Link_ID","From_Event_ID","To_Event_ID",
                "Relation_Class","Target_Link_ID","Execution_Status")} for r in links[:limit]])


def bridge(z):
    report = []
    for x in rows(z, "node_geo_bindings_v0441.csv"):
        if x["Event_ID"] in ("E0527","E0528"):
            require(x["Geo_IDs"] == "GEO:AREA:PANAMA", "Pilot scope mismatch")
    for line in (ROOT / "pilot/snapshot/facts.jsonl").read_text(encoding="utf8").splitlines():
        doc = json.loads(line)
        for fact in doc["facts"]:
            if not fact.get("candidate"):
                continue
            record = event(z, fact["candidate"], 3)
            require(doc["scope"] in record["binding"]["Geo_IDs"].split("|"), doc["document_id"])
            report.append(dict(document=doc["document_id"], metric=fact["metric"], scope=doc["scope"],
                               template=record["id"], label=record["label"], incident=record["incident"],
                               policy="REFERENCE_ONLY"))
    return report


def index(z):
    INDEX.mkdir(exist_ok=True)
    nodes = list(rows(z, "nodes.csv"))
    lines = ["# Каталог событий по темам", "", "Проекция из архива 4.4.1. Все связи требуют проверки.", "",
             "| Тема | Узлов |", "|---|---:|"]
    for i, cat in enumerate(sorted({x["Категория"] for x in nodes}), 1):
        file = f"topic-{i:02}.csv"
        subset = [x for x in nodes if x["Категория"] == cat]
        fields = ["Event_ID", NAME, "Node_Kind", "Scope_Label_Raw"]
        with (INDEX/file).open("w", encoding="utf-8", newline="") as stream:
            w = csv.DictWriter(stream, fields, extrasaction="ignore", lineterminator="\n")
            w.writeheader()
            w.writerows(subset)
        lines.append(f"| [{cat}]({file}) | {len(subset)} |")
    lines += ["", "## Связи по классам", ""]
    edges = list(rows(z, "edges.csv"))
    for cls in sorted({x["Relation_Class"] for x in edges}):
        selected = [x for x in edges if x["Relation_Class"] == cls]
        file = cls.lower() + ".csv"
        with (INDEX/file).open("w", encoding="utf-8", newline="") as stream:
            w = csv.DictWriter(stream, ["Link_ID","From_Event_ID","To_Event_ID","Target_Link_ID",
                                         "Relation_Type","Execution_Status"], extrasaction="ignore",lineterminator="\n")
            w.writeheader()
            w.writerows(selected)
        lines.append(f"- [{cls}]({file}) · {len(selected)}")
    lines += ["", "Идентификаторы связывают таблицы с полными данными. [Описание и команды](../README.md)."]
    (INDEX/"README.md").write_text("\n".join(lines)+"\n",encoding="utf-8")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("action", choices=["verify","restore","find","event","link","bridge","index","explore","coverage","viewer"])
    p.add_argument("query", nargs="?")
    p.add_argument("--limit", type=int,default=5)
    p.add_argument("--depth", type=int, default=3)
    p.add_argument("--geo")
    p.add_argument("--max-paths", type=int, default=200)
    p.add_argument("--max-nodes", type=int, default=300)
    p.add_argument("--max-edges", type=int, default=600)
    p.add_argument("--format", choices=["json", "html"], default="json")
    p.add_argument("--output", type=Path)
    p.add_argument("--port", type=int, default=8765)
    args = p.parse_args()
    if args.action in ("explore", "coverage", "viewer"):
        from graph_api import GraphRepository
        g = GraphRepository.load()
        try:
            if args.action == "viewer":
                from graph_viewer import serve
                return serve(g, args.port)
            if args.action == "coverage":
                result = g.coverage()
            else:
                if not args.query:
                    p.error("Provide Event_ID")
                result = g.explore(args.query, args.depth, args.geo, args.max_paths,
                                   args.max_nodes, args.max_edges)
            if args.format == "html":
                if args.action != "explore" or not args.output:
                    p.error("HTML requires explore and --output")
                from graph_viewer import standalone
                args.output.write_text(standalone(result), encoding="utf-8")
                return
            output = json.dumps(result, ensure_ascii=False, indent=2)
            if args.output:
                args.output.write_text(output + "\n", encoding="utf-8")
            else:
                print(output)
            return
        except (KeyError, ValueError) as exc:
            p.error(str(exc))
    if args.action in ("event","link","find") and not args.query:
        p.error("Provide search text or ID")
    if not 1 <= args.limit <= 100:
        p.error("limit 1..100")
    data = archive()
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        if args.action == "restore":
            dest = ROOT/"build"/"v0441"
            dest.mkdir(parents=True,exist_ok=False)
            (dest/FILE).write_bytes(data)
            z.extractall(dest)
            return print(dest)
        if args.action == "verify":
            result = check(z)
        elif args.action == "index":
            return index(z)
        elif args.action == "bridge":
            result = bridge(z)
        elif args.action == "event":
            result = event(z,args.query,args.limit)
        elif args.action == "link":
            result = {}
            for name in ["edges.csv","edge_routes_v0433b4.csv","edge_geo_context_v0441.csv"]:
                result[name] = next((r for r in rows(z,name) if r["Link_ID"] == args.query),None)
            require(result["edges.csv"], "Unknown Link_ID")
        else:
            hits = [dict(id=r["Event_ID"],label=r[NAME]) for r in rows(z,"nodes.csv")
                    if args.query.casefold() in (r[NAME]+" "+r["Scope_Label_Raw"]).casefold()]
            result = dict(total=len(hits),sample=hits[:args.limit])
        print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__ == "__main__":
    main()
