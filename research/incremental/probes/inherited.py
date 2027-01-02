"""External test harness for a clean historical V2 or V3 tree plus the next frozen inputs."""
import json
from pathlib import Path
import sys

from research.incremental.compile import CASES, extend
from research.incremental.network import Network
from research.incremental.play import play
from research.incremental.runtime import numbers, scenario
from research.transfer.storage import load


def trial(path, folder):
    data, case = load(path), CASES / folder
    extend(data["facts"], load(case / "model.json"))
    net = Network(data)
    book, expected = load(case / "scenarios.json"), load(case / "expected.json")
    errors, details = {}, []
    for name in book["runs"]:
        trace = play(net, scenario(book, name))
        actual = {"error": trace["error"]} if "error" in trace else numbers(trace)
        bad = {k: (v, actual.get(k, "missing")) for k, v in expected[name].items()
               if k not in actual or actual[k] != v}
        details.append(name + " " + (str(bad) if bad else "ok"))
        if bad:
            errors[name] = actual
    return dict(attempts=len(details), mismatches=errors, details="\n".join(details) + "\n")


if __name__ == "__main__":
    print(json.dumps(trial(Path(sys.argv[1]), sys.argv[2]), ensure_ascii=False, sort_keys=True))
