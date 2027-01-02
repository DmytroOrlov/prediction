"""Optional offline Git replay of first attempts and the entire acceptance matrix."""
import argparse
from io import BytesIO
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from research.transfer.algebra import check
from research.transfer.storage import digest, load, stamp, write
from .compile import BASE, HERE


FIRST = ("e720317", "ce27919", "a29b741", "d801933", "1d8e42c")


def checkout(commit, destination):
    """Read a committed subtree. Do not change HEAD, working files, index or refs."""
    archive = subprocess.check_output(["git", "archive", "--format=zip", commit, "research"], cwd=HERE.parents[1])
    with ZipFile(BytesIO(archive)) as bundle:
        bundle.extractall(destination)
    return destination / "research/incremental"


def run(root, *args):
    return subprocess.check_output([sys.executable, "-E", "-s", "-B", "-m", *args], cwd=root.parents[1])


def engine(root):
    return {p.relative_to(root.parent).as_posix(): digest(p.read_bytes())
            for directory in (root, root.parent / "transfer") for p in directory.glob("*.py")}


def preserved(root, version, case):
    """Verify original inputs and expectations against the current files, before running any tests."""
    name = f"{version:02d}-{case}"
    early, now = (p / "cases" / name for p in (root, HERE))
    a, b = (load(p / "scenarios.json") for p in (early, now))
    x, y = (load(p / "expected.json") for p in (early, now))
    check(x.keys() == a["runs"].keys() and x.keys() <= y.keys(), ("missing expectation", case))
    for k in x:
        check(stamp(x[k]) == stamp(y[k]) and stamp(a["runs"][k]) == stamp(b["runs"][k]),
              ("original run or expectation changed", case, k))
    for k in a["assume"]:
        check(stamp(a["assume"][k]) == stamp(b["assume"][k]), ("original assumption changed", case, k))
    for field in a.keys() - {"runs", "assume"}:
        check(stamp(a[field]) == stamp(b[field]), ("original inputs changed", case, field))
    return dict(initial=len(x), added_runs=sorted(y.keys() - x.keys()),
                added_inputs=sorted(b["assume"].keys() - a["assume"].keys()))


def first(root, version, case, previous):
    here = root / "probes"
    prefix = f"{version:02d}"
    graph = previous / "G.json.gz"
    if version in (3, 4):
        # This observer reads inputs and outputs. It adds no operations to the archived interpreter.
        shutil.copyfile(HERE / "probes/inherited.py", here / "inherited.py")
        result = json.loads(run(root, "research.incremental.probes.inherited", graph, prefix + "-" + case))
        bad = result["mismatches"]
        if version == 3:
            check(len(bad) == 1 and bad["unknownPriority"] == load(here / "03-before.json"), "V2 transfer")
        else:
            check(bad["futureFleet"] == load(here / "04-fleet.json") and
                  result["details"] == (here / "04-before.txt").read_text(encoding="utf-8"), "V3 transfer")
        return result
    module = "banks" if version == 5 else case
    if version == 5:
        data = root / "cases/05-bank"
        trial = subprocess.run([sys.executable, "-E", "-s", "-B", "-m", "research.incremental",
                                "try", graph, data / "scenarios.json", "fade", "--model", data / "model.json"],
                               cwd=root.parents[1], capture_output=True, text=True)
        check(trial.returncode == 1 and trial.stderr.strip() == "X009: ('scenario', 'fade')",
              "new episode field unexpectedly accepted")
    answer = json.loads(run(root, "research.incremental.probes." + module, previous if version == 1 else graph))
    check(answer == load(here / (prefix + "-before.json")), ("first response", case))
    return answer


def daily(folder):
    """Exclude trace formatting. Compare every number, boolean, unit, date and plan."""
    out = {}
    for trace in load(folder / "traces.json.gz"):
        req = trace["request"]
        key = req["case"] + "/" + req["run"]
        if "error" in trace:
            out[key] = {"error": trace["error"]}
        else:
            ticks = {d["on"]: {k: [v["n"], v["unit"]] for k, v in d["values"].items()} for d in trace["days"]}
            out[key] = dict(ticks=ticks, plan=trace.get("plan"))
    return out


def history(folder, baseline, final):
    folder.mkdir(parents=True, exist_ok=False)
    if baseline is None:
        from research.transfer import workflow
        baseline = folder / "v0"
        workflow.build(baseline)
    check(stamp(load(baseline / "G.json.gz")) == BASE, "historical X-008 required")
    versions = load(HERE / "checkpoints.json")
    accepted, prior, matrix, earlier = {}, baseline, {}, {}
    with TemporaryDirectory() as tmp:
        engine_before = engine(checkout("9fc0e6a", Path(tmp)))
    for n, ((case, (commit, graph)), probe) in enumerate(zip(versions.items(), FIRST), 1):
        print("Replaying", probe, "then", commit, flush=True)
        with TemporaryDirectory() as tmp:
            root = checkout(probe, Path(tmp))
            check(engine(root) == engine_before, ("prior code changed before probe", case))
            fields = preserved(root, n, case)
            result = first(root, n, case, prior)
            write(folder / (case + "-before.json"), result)
        with TemporaryDirectory() as tmp:
            root = checkout(commit, Path(tmp))
            engine_before = engine(root)
            out = folder / f"v{n}"
            run(root, "unittest", "research.incremental.test_contracts")
            run(root, "research.incremental", "check", out, "--base", baseline)
            check(load(out / "manifest.json")["graph"] == graph, ("historical graph", case))
        results = load(out / "results.json")
        check(set(results) == set(accepted) | {case}, ("missing case", case))
        check(all(results[k] == v for k, v in accepted.items()), ("answers changed", case))
        values = daily(out)
        check(all(values[k] == v for k, v in earlier.items()), ("daily values changed", case))
        matrix[case] = dict(first=probe, commit=commit, graph=graph, daily=stamp(values), frozen=fields,
                            runs={k: len(v["runs"]) for k, v in results.items()},
                            mutations=sum(len(v["mutations"]) for v in results.values()))
        prior, accepted, earlier = out, results, values
        print(case, len(values), "answers including all daily values OK", flush=True)
    check(len(matrix) == len(FIRST) == len(versions), "historical stages")
    if final is not None:
        check(accepted == load(final / "results.json") and earlier == daily(final), "final version differs")
        matrix["final"] = dict(graph=load(final / "manifest.json")["graph"], daily=stamp(earlier))
    write(folder / "history.json", matrix)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--base", type=Path)
    parser.add_argument("--final", type=Path)
    args = parser.parse_args()
    history(args.folder.resolve(), args.base.resolve() if args.base else None, args.final)
