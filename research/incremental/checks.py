"""Evidence and independent assertions. This module is excluded from isolated execution."""
from copy import deepcopy
import gc
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from research.transfer.algebra import check
from research.transfer.storage import load, stamp, write
from .audit import audit
from .balances import balances, terminal_grid, reactions
from .compile import BASE, CASES, HERE, upgrade
from .comparison import compare_sources
from .network import Network
from .play import play
from .renaming import check_renaming
from .reporting import paths, tables
from .review import audit_measurements
from .runtime import numbers, scenario
from .sources import sources
from .transmission import inspect_transmission


def original(data):
    """Exact projection, including all raw properties, old programs, roles and versions."""
    old = {k: v for k, v in data.items() if k != "baseline"}
    old.update(schema="X008/1", facts={k: v for k, v in data["facts"].items()
                                     if v["p"].get("origin") != "X009"})
    check(stamp(old) == BASE == data["baseline"], "baseline projection differs")
    return old


def isolated(folder):
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        for module, files in (
            ("incremental", "contracts operations network runtime planning play measurement"),
            ("transfer", "algebra reader storage"),
        ):
            dest = root / "research" / module
            dest.mkdir(parents=True)
            for name in files.split():
                file = name + ".py"
                shutil.copyfile(HERE.parent / module / file, dest / file)
        for name in ("G.json.gz", "requests.json"):
            shutil.copyfile(folder / name, root / name)
        command = "import sys;sys.path.insert(0,'.');from research.incremental.play import main;main()"
        subprocess.run([sys.executable, "-I", "-B", "-S", "-c", command], cwd=root, check=True)
        return load(root / "traces.json.gz")


def subset(expected, actual, label):
    check(expected, ("empty test", label))
    for key, value in expected.items():
        check(key in actual and type(value) is type(actual[key]) and actual[key] == value,
              (label, key, "expected", value, "got", actual.get(key, "<absent>")))


def compare(trace, expected, label):
    values = {"error": trace["error"]} if "error" in trace else numbers(trace)
    subset(expected, values, label)
    return {k: values[k] for k in expected}


def modified(net, change):
    """Copy just the path that changes. Rebuild all execution indices from the copy."""
    key = change["key"]
    rows = dict(net.rows)
    target = rows[key] = deepcopy(rows[key])
    *parents, leaf = change["path"]
    for field in parents:
        target = target[field]
    check(target[leaf] == change["from"] and change["to"] != change["from"], ("mutation", change))
    target[leaf] = change["to"]
    return Network(dict(net.data, facts=rows))


def experiments():
    requests, expected, mutations = [], {}, {}
    for folder in sorted(p.parent for p in CASES.glob("*/model.json")):
        book = load(folder / "scenarios.json")
        case = book["case"]
        expected[case] = load(folder / "expected.json")
        mutations[case] = load(folder / "mutations.json")
        check(mutations[case] and set(expected[case]) == set(book["runs"]), ("coverage", case))
        requests.extend(scenario(book, name) for name in sorted(book["runs"]))
    return requests, expected, mutations


def verify(net, requests, traces, expected, mutations):
    check(len(requests) == len(traces) and set(net.questions) == set(expected), "missing runs")
    results = {case: dict(runs={}, mutations=[]) for case in expected}
    copies = {case: [] for case in expected}
    for req, trace in zip(requests, traces):
        case, name = req["case"], req["run"]
        check(req == trace["request"] and play(net, req) == trace, ("isolated replay", case, name))
        answers = expected[case][name]
        results[case]["runs"][name] = compare(trace, answers, (case, name))
    for case, changes in mutations.items():
        for change in changes:
            req, = [r for r in requests if (r["case"], r["run"]) == (case, change["run"])]
            before = play(net, req)
            after = play(modified(net, change), req)
            outcome = compare(after, change["expect"], (case, "mutation", change["key"]))
            check(any(numbers(before).get(k) != v for k, v in outcome.items()), "ineffective mutation")
            results[case]["mutations"].append(dict(change=change, actual=outcome))
            copies[case].append(after)
    return results, copies


def run(folder, base=None):
    folder.mkdir(parents=True, exist_ok=False)
    with TemporaryDirectory() as tmp:
        if base is None:
            from research.transfer import workflow
            base = Path(tmp) / "baseline"
            workflow.build(base)
        graph = upgrade(load(base / "G.json.gz"))
        digest = write(folder / "G.json.gz", graph)
        del graph
        gc.collect()
    check_graph(folder, digest)


def check_graph(folder, digest):
    from . import test_contracts
    from .verification import manifest
    tests = unittest.defaultTestLoader.loadTestsFromModule(test_contracts)
    unit = unittest.TextTestRunner().run(tests)
    check(unit.wasSuccessful() and not unit.skipped and unit.testsRun > 0, "contract tests")
    requests, expected, mutations = experiments()
    write(folder / "requests.json", requests)
    traces = isolated(folder)
    net = Network(load(folder / "G.json.gz"))
    baseline = original(net.data)
    results, copies = verify(net, requests, traces, expected, mutations)
    write(folder / "mutations.json.gz", copies)
    evidence = inspect_transmission(net, traces, copies)
    write(folder / "transmission.json", evidence)
    write(folder / "comparison.json", compare_sources(net, baseline))
    source_index = sources(net, traces)
    write(folder / "sources.json", source_index)
    report = audit(net, requests, modified)
    report["contract_tests"] = unit.testsRun
    report["renaming"] = check_renaming(net, traces)
    summary, transitions = audit_measurements(net)
    report.update(summary)
    write(folder / "revisions.json", transitions)
    report.update(balances=balances(traces), terminal_grid=terminal_grid(net, requests),
                  feedback=reactions(traces))
    write(folder / "audit.json", report)
    write(folder / "traces.json.gz", traces)
    write(folder / "results.json", results)
    paths(folder, net, traces, evidence)
    tables(folder, results, source_index)
    for case, result in results.items():
        print(case, len(result["runs"]), "runs,", len(result["mutations"]), "mutations OK")
    registered = manifest(folder)
    check(registered["graph"] == digest, "graph changed after saving")
    write(folder / "manifest.json", registered)
    print("Isolated replay OK, G", digest)
