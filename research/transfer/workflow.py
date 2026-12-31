"""Build and audit orchestration. Only the build path imports the converter."""
from collections import Counter, defaultdict
import gc
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import shutil
import time
from .algebra import check
from .inventory import ROOT
from .reader import Graph
from .storage import digest, load, write, index, encode
from . import comparisons, costs, held, isolate, layers, ledger, oracle, probes

HERE = Path(__file__).resolve().parent
GRAPH = "G.json.gz"
MANIFEST = "manifest.json"


def contract():
    names = [p for p in sorted(HERE.iterdir()) if p.suffix in (".py", ".json", ".jsonl")]
    names += [held.EXPECTED, held.EXPECTED.with_name("PROTOCOL.md")]
    return {p.relative_to(ROOT).as_posix(): digest(p.read_bytes()) for p in names}


def compare_ledger(g, folder):
    versions, checks = set(), defaultdict(Counter)
    transitions = load(folder / "comparisons.json")
    core = set(g.core)
    improved = lost = 0
    for r in ledger.rows(folder / "transitions.jsonl.gz"):
        key, grades = r["key"], r["grades"]
        check(key in core and key not in versions and set(grades) == set(transitions["stages"]),
              ("comparison", key))
        versions.add(key)
        for stage, (grade, reason) in grades.items():
            checks[stage][grade] += 1
            check((grade == "full") == (not reason), (stage, key))
        check(list(ledger.grade(key, g.rows[key])) == grades["v5"], ("final grade", key))
        improved += int(grades["v1"][0] != "full" and grades["v5"][0] == "full")
        lost += int(grades["v1"][0] == "full" and grades["v5"][0] != "full")
    check(versions == core and improved == transitions["resolved_since_first"] and
          lost == transitions["lost"] == 0, "transition coverage")
    for name, counts in checks.items():
        check(counts == transitions["stages"][name]["grade"], ("comparison totals", name))
    check(transitions["stages"]["v5"]["graph"] == load(folder / "graph-counts.json"), "graph counts")
    return dict(versions=len(versions), resolved=improved, lost=lost, stages=checks)


def diagnostics(folder, out):
    """Re-read everything, check after the isolated process returns. Never change the evidence."""
    graph = Graph.read(folder / GRAPH)
    validate = graph.validate()
    check(validate == load(folder / "graph-counts.json"), "isolated counts")
    report = dict(versions=oracle.audit(graph, folder), tables=layers.inspect_layers(graph, out),
                  joins=layers.joins(graph), crosswalk=oracle.correspondence(graph, folder))
    from .matching import RULES
    check(all(label+"/1" in report["crosswalk"]["by_rule"] for label, *_ in RULES), "unused dictionary rule")
    report["calculator"] = layers.calculator(graph, out)
    report["dictionary"] = comparisons.dictionary(graph, out)
    report["transitions"] = compare_ledger(graph, folder)
    report["complexity"] = costs.measure(graph, out)
    report["holdout"] = held.verify(graph, out)
    report["domains"] = load(folder / "domains.json")
    check(report["domains"]["programs"] == validate["operators"]["bind"], "unexercised programs")
    report["concepts"] = probes.catalogue(graph)
    report["periods"] = probes.periods(graph)
    report["examples"] = probes.runs(graph, load(folder / "runs.json"), load(folder / "scenarios.json"))
    check(report["versions"]["coverage"] == report["transitions"]["versions"], "unhandled key")
    write(out / "checks.json", report)
    (out / "costs.md").write_text(costs.render(load(folder / "comparisons.json"), report), encoding="utf-8")
    return graph.data["base"]


def summaries(folder):
    out = ledger.aggregate(folder)
    check(costs.recalculate(folder) == (folder / "costs.md").read_text(encoding="utf-8"), "costs")
    check(encode(out) == encode(load(folder / "summary.json")), "ledger summary")
    check(ledger.render(out) == (folder / "tables.md").read_text(encoding="utf-8"), "rendered summary")
    return out


def log(start, *args):
    print("%.2f s" % (time.perf_counter()-start), *args, flush=True)


def manifest(folder, base):
    return {"schema": "X008/manifest-1", "base": base, "inputs": load(folder / "register.json")["inputs"],
            "code": contract(), "graph": GRAPH, "compression": "gzip/6 mtime=0",
            "serialization": "JSON UTF-8, sorted keys, compact, no NaN. JSONL terminated by LF.",
            "files": index(folder)}


def build(folder, variant=5):
    from .importer import generate
    start = time.perf_counter()
    folder.mkdir(exist_ok=False, parents=True)
    g = generate(folder, variant)
    sha = write(folder / GRAPH, g)
    log(start, "G", len(g["facts"]), "sha256", sha)
    del g
    gc.collect()
    if variant != 5:
        graph = Graph.read(folder / GRAPH)
        counts = graph.validate()
        log(start, "intermediate graph", variant, counts["sorts"])
        return
    shutil.copyfile(HERE / "scenarios.json", folder / "scenarios.json")
    isolate.execute(folder)
    log(start, "isolated reader and export")
    base = diagnostics(folder, folder)
    summary = summaries(folder)
    log(start, "audited", summary["classes"]["ALL"]["versions"], "remainder", summary["remainder"])
    write(folder / MANIFEST, manifest(folder, base))
    check(load(folder / MANIFEST)["files"][GRAPH]["canonical"] == sha, "noncanonical graph")
    log(start, "complete", folder)


def verify(folder):
    start = time.perf_counter()
    registered = load(folder / MANIFEST)
    check(registered == manifest(folder, registered["base"]), "files, protocol or implementation differ")
    check((folder / "scenarios.json").read_bytes() == (HERE / "scenarios.json").read_bytes(), "scenario")
    check(load(folder / "register.json") == load(HERE / "register.json"), "registry")
    log(start, "manifest OK")
    isolate.execute(folder, verify=True)
    log(start, "isolated readback OK")
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        base = diagnostics(folder, root)
        check(registered["base"] == base, "base")
        files = index(root)
        for name, item in files.items():
            target = registered["files"][name]
            check(item.get("canonical", item["sha256"]) == target.get("canonical", target["sha256"]),
                  ("independent audit", name))
    summaries(folder)
    log(start, "audit OK", registered["files"][GRAPH]["canonical"])


def identical(first, second):
    """Compare canonical payloads (deflate byte streams can vary across zlib builds)."""
    a, b = (load(path / MANIFEST) for path in (first, second))
    for folder, record in ((first, a), (second, b)):
        check(record["files"] == index(folder), ("corrupt export", str(folder)))
    left, right = a.pop("files"), b.pop("files")
    check(a == b and left.keys() == right.keys(), "not the same inputs and code")
    for k, v in left.items():
        check(v.get("canonical", v["sha256"]) == right[k].get("canonical", right[k]["sha256"]), k)
    print(json.dumps(dict(identical_payloads=len(left), graph=left[GRAPH]["canonical"],
                          identical_files=sum(v == right[k] for k, v in left.items())), sort_keys=True))
