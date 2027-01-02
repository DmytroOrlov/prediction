"""First transfer to a qualified order, on V1. Supply the saved V1 G."""
import json
from pathlib import Path
import sys

from research.incremental.compile import extend
from research.incremental.network import Network
from research.incremental.runtime import execute, numbers, scenario
from research.transfer.storage import load


def probe(path):
    here = Path(__file__).parent
    book = load(here.parent / "cases/02-chips/scenarios.json")
    data = load(path)
    extend(data["facts"], load(here / "02-static.json"))
    net = Network(data)
    result = {}
    for name in ("s3", "day1", "twoCauses", "hbm"):
        run = execute(net, scenario(book, name))
        fields = ("produced", "sent", "receipt", "initial", "output", "closing", "hbm")
        result[name] = {k: numbers(run)[k] for k in fields}
        series = [numbers(run, i)["output"] for i in range(len(run["days"]))]
        result[name]["daily"] = series
    data["facts"]["step/chips/ready"]["roles"]["in.0"] = ["value/chips/closing"]
    try:
        Network(data)
    except ValueError as exc:
        result["same_tick"] = exc.args[0]
    return result


if __name__ == "__main__":
    print(json.dumps(probe(Path(sys.argv[1])), indent=2, ensure_ascii=False, sort_keys=True))
