"""Independent register census and deterministic family split (no semantic rules)."""
import csv
import hashlib
import io
import json
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
ARCHIVE = ROOT / "graph/releases/market_events_v0441_graph.zip"
DATA = ROOT / "dependencies/data"
MANIFEST = ROOT / "graph/source/manifest.json"
STAMP = "2026-12-26T23:59:59Z"
VERSION = "v0.4.4.1"
LAYERS = dict(rule="Rule_ID", causal_study="Study_ID", forecast="Model_ID",
              metric="Spec_ID", common_factor="Spec_ID", direction="Spec_ID")


def require(ok, error):
    if not ok:
        raise ValueError(error)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def norm(s):
    return " ".join(unicodedata.normalize("NFC", s).casefold().split())


def unique(pairs):
    result = {}
    for k, v in pairs:
        require(k and k not in result, ("duplicate", k))
        result[k] = v
    return result


def rows(z, name):
    with z.open(name) as file:
        yield from csv.DictReader(io.TextIOWrapper(file, encoding="utf-8-sig", newline=""))


def collect():
    """Primary keys, independent of dependencies.core and X-007 importer."""
    inputs = {}
    manifest = json.loads(MANIFEST.read_bytes())
    core = {}
    files = {}
    with ZipFile(ARCHIVE) as z:
        require(json.loads(z.read("manifest.json")) == manifest and manifest["version"] == VERSION,
                "manifest")
        for space, layer, key in [
                ("E", "nodes", "Event_ID"), ("L", "edges", "Link_ID"),
                ("place", "geography_entities", "Geo_ID"), ("geo", "geography_relations", ""),
                ("ref", "sources.csv", "Source_ID"), ("georef", "geography_sources", "Source_ID")]:
            name = manifest.get(layer, layer)
            files[space] = name
            core[space] = unique((r[key] if key else str(i), r)
                                 for i, r in enumerate(rows(z, name), 1))
        detection = unique((r["Event_ID"], r["Family_ID"])
                           for r in rows(z, "detection_all_expansion.csv"))
        routes = unique((r["Link_ID"], r["Family_ID"]) for r in rows(z, manifest["edge_routes"]))
        mirror = list(rows(z, manifest["mirror_pairs"]))
    with (DATA / "sources.csv").open(encoding="utf-8", newline="") as file:
        docs = core["doc"] = unique((r["id"], r) for r in csv.DictReader(file))
    objects, versions, location = {}, {}, {}
    batches = sorted((DATA / "batches").glob("*.json"))
    for batch in batches:
        d = json.loads(batch.read_bytes(), object_pairs_hook=unique)
        for key, obj in d["objects"].items():
            require(objects.setdefault(key, obj) == obj, key)
            location.setdefault("object/" + key, []).append(batch.name)
        for i, r in enumerate(d["records"], 1):
            dates = [docs[k]["retrieved"] for k in r["evidence"]]
            when = r.get("recorded", max(dates))
            key = r["id"] + "@" + when
            require(when >= max(dates) and key not in versions, key)
            versions[key] = r
            location["B/" + key] = [batch.name, i]
    core.update(object=objects, B=versions)
    files["doc"] = "dependencies/data/sources.csv"
    for path in [ARCHIVE, MANIFEST, DATA / "sources.csv", *batches]:
        inputs[str(path.relative_to(ROOT))] = sha(path.read_bytes())
    return core, dict(version=VERSION, files=files, hashes=inputs, location=location), (
        detection, routes, mirror)


def census(core):
    nodes, edges = core["E"], core["L"]
    touched = {r[k] for r in edges.values() for k in ("From_Event_ID", "To_Event_ID")}
    require(touched <= nodes.keys(), "L references")
    versions = core["B"]
    latest = {versions[k]["id"]: versions[k] for k in sorted(versions)}
    def pairs(facts):
        return {(u, r["source"]) for r in facts if r["status"] == "confirmed"
                for u in r["consumers"]}
    for r in versions.values():
        if r["status"] == "confirmed":
            require({r["source"], *r["consumers"]} <= core["object"].keys(), r["id"])
        else:
            require(not {"source", "consumers"}.intersection(r), r["id"])
    n = sum(map(len, core.values()))
    metrics = [r["Metric_or_Event"] for r in nodes.values()
               if r["Node_Kind"] in ("METRIC_CHANGE", "STATE")]
    return dict(count={k: len(v) for k, v in core.items()}, versions=n,
                stable=n - len(versions) + len(latest), isolated=len(nodes.keys() - touched),
                E=Counter(r["Node_Kind"] for r in nodes.values()),
                L=Counter(r["Relation_Class"] for r in edges.values()),
                raw_names=len(set(metrics)), normalized=len(set(map(norm, metrics))),
                last=Counter(r["status"] for r in latest.values()),
                versions_by_status=Counter(r["status"] for r in versions.values()),
                pairs=len(pairs(latest.values())), all_pairs=len(pairs(versions.values())),
                groups=Counter(len(r.get("consumers", [])) for r in latest.values()))


class Families:
    def __init__(self):
        self.parent = {}
        self.tokens = {}

    def root(self, k):
        while k != self.parent.setdefault(k, k):
            k = self.parent[k]
        return k

    def join(self, key, *tokens):
        self.root(key)
        for tag, value in tokens:
            if value:
                a, b = self.root(key), self.root(self.tokens.setdefault((tag, value), key))
                self.parent[max(a, b)] = min(a, b)

    def export(self):
        return {k: self.root(k) for k in self.parent}


def families(core, aux):
    detection, routes, mirrors = aux
    e, l, b = Families(), Families(), Families()
    for k, r in core["E"].items():
        e.join(k, ("metric", norm(r["Metric_or_Event"])), ("pair", r["Pair_Group_ID"]),
               ("opposite", k), ("opposite", r["Opposite_ID"]), ("family", detection.get(k)))
    e = e.export()
    for k, r in core["L"].items():
        ends = (e[r["From_Event_ID"]], e[r["To_Event_ID"]])
        target = r["Target_Link_ID"]
        if target:
            t = core["L"][target]
            ends += (e[t["From_Event_ID"]], e[t["To_Event_ID"]])
        l.join(k, ("route", routes[k]), ("end", (r["Relation_Class"], *ends)))
    for m in mirrors:
        for key in ("Priority_Link_ID", "Mirror_Link_ID"):
            l.join(m[key], ("mirror", m["Pair_ID"]))
    for r in core["B"].values():
        b.join(r["id"], ("family", r["family"]))
    return dict(e, **l.export(), **b.export())


def select(core, fam):
    excluded = set(re.findall(r"\b[EBL]\d{3,5}\b", """
    E0001 E0002 E1001 E0751 E0951 E2970 E0651 E0652 E6220 E6221 E6224 E2270 E2271 E2272 E2273
    E0581 E2130 E5874 E0527 E0528 L00001 L02002 L10001 L01302 L07202 L07208 L13375 L11109
    L01161 L06647 L01053 B001 B007 B008 B009 B090 B091 B092 B093 B143"""))
    forbidden = {fam[k] for k in excluded}
    types = defaultdict(lambda: defaultdict(set))
    counts = Counter(fam.values())
    for space, field in (("E", "Node_Kind"), ("L", "Relation_Class"), ("B", "status")):
        for uid, r in {k.split("@")[0]: core[space][k] for k in sorted(core[space])}.items():
            types[fam[uid]][r[field]].add(uid)
    order = sorted(types, key=lambda k: (counts[k] > 40, sha(("X008-v1" + k).encode())))
    def pick(block):
        chosen = {}
        for kind in sorted({t for f in types.values() for t in f}):
            root = next(k for k in order if k not in block and kind in types[k])
            chosen[root] = dict(count=counts[root], examples={
                c: min(keys) for c, keys in types[root].items()})
        return chosen
    held = pick(forbidden)
    pilot = pick(set(held))
    return dict(held=held, pilot=sorted(set(pilot) | forbidden),
                total=Counter(k[0] for k in types), excluded_ids=sum(counts[k] for k in held))


if __name__ == "__main__":
    data, meta, auxiliary = collect()
    print(json.dumps(dict(census=census(data), selection=select(data, families(data, auxiliary)),
                          inputs=meta["hashes"]), indent=2, sort_keys=True))
