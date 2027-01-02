"""V4 can receive dated values, but has no episode role on that input."""
from datetime import date, timedelta
from pathlib import Path
import json
import sys

from research.incremental.compile import CASES, extend
from research.incremental.network import Network
from research.incremental.play import play
from research.incremental.runtime import scenario, numbers
from research.transfer.storage import load


def probe(path):
    data = load(path)
    folder = CASES / "05-bank"
    model = load(folder / "model.json")
    model["values"]["external"] = model["values"]["external"][:2]
    extend(data["facts"], model)
    net = Network(data)
    book = load(folder / "scenarios.json")
    results = {}
    for name, run in book["runs"].items():
        updates = run["updates"] = []
        for message in run.pop("events", []):
            item = book["events"][message]
            end = date.fromisoformat(item["on"]) + timedelta(days=1)
            updates.append(dict(port="external", known=item["known"], since=item["on"],
                                until=end.isoformat(), value=item["value"]))
        trace = play(net, scenario(book, name))
        if "error" in trace:
            results[name] = {"error": trace["error"]}
            continue
        balance = numbers(trace)
        results[name] = dict(totalPaid=balance["totalPaid"], totalLoss=balance["totalLoss"],
                             withdrawals=[numbers(trace, i)["withdraw"] for i in range(len(trace["days"]))])
    return results


if __name__ == "__main__":
    print(json.dumps(probe(Path(sys.argv[1])), indent=2, ensure_ascii=False, sort_keys=True))
