"""V0 probe. Run with python -m research.incremental.probes.canal PATH_TO_X008."""
import json
from pathlib import Path
import sys

from research.transfer.dynamics import passage, qty
from research.transfer.reader import Graph
from research.transfer.storage import load


def probe(folder):
    g = Graph.read(folder / "G.json.gz")
    s = load(folder / "scenarios.json")
    cases = load(Path(__file__).parents[1] / "cases/01-canal/scenarios.json")
    ask = cases["assume"]
    s["mixed"].update(on=cases["on"], ordinary_demand=ask["others"][0] + ask["request"][0])
    answer = passage(g, s)
    limits = {}
    for prev in (ask["previous"][0], cases["runs"]["flat"]["set"]["previous"][0], None):
        limits[str(prev)] = g.test("test/" + s["mixed"]["definition"] + "/contrast", {
            "previous": qty(prev, "slots/day") if prev is not None else None,
            "limit": qty(answer["ordinary_limit"], "slots/day")})
    slot = "test/" + answer["application"] + "/slot"
    free = cases["runs"]["inconsistent"]["set"]["free"]
    inputs = dict(booking=True, compatible=True, ordinary=True,
                  free=qty(*free), requested=qty(s["mixed"]["ordinary_demand"], "slots/day"))
    result = dict(passage=answer, previous=limits, free7=g.test(slot, inputs),
                  ports=sorted(g.rows[slot]["p"]["in"]))
    try:
        result["queue"] = g.test(slot, dict(inputs, first=ask["first"][0]))
    except ValueError as exc:
        result["queue"] = str(exc)
    return result


if __name__ == "__main__":
    print(json.dumps(probe(Path(sys.argv[1])), indent=2, ensure_ascii=False, sort_keys=True))
