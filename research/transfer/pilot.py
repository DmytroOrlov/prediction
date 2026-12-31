"""Time only the conversion of non-held families, excluding archive I/O."""
from collections import Counter
from statistics import median
from time import perf_counter
from .algebra import validate
from .definitions import definition
from .inventory import collect, families, select, require, rows, ARCHIVE, ZipFile, norm
from .relations import link, dependency


def run():
    data, _, aux = collect()
    fam = families(data, aux)
    split = select(data, fam)
    keep = set(split["pilot"])
    require(keep.isdisjoint(split["held"]), "contamination")
    with ZipFile(ARCHIVE) as z:
        detect = {r["Event_ID"]: r for r in rows(z, "detection_all_expansion.csv")}
    for space, field, handler in [("E", "Metric_or_Event", lambda r: definition(r, detect.get(r["Event_ID"]))),
                                  ("L", "Condition", link), ("B", "stage", dependency)]:
        subset = [r for k, r in data[space].items() if fam[k.split("@")[0]] in keep]
        times = []
        for _ in range(7):
            start = perf_counter()
            generated = [handler(r) for r in subset]
            for g in generated:
                for p in g["tests"].values():
                    validate(p)
            times.append(perf_counter() - start)
        labels = Counter(norm(r[field]) for r in subset)
        print(space, len(subset), "distinct", len(labels), "singleton", sum(n == 1 for n in labels.values()),
              "rules", len(set(g["rule"] for g in generated)), "tests", sum(bool(g["tests"]) for g in generated),
              "loss", Counter(g["loss"] for g in generated), "ms", round(median(times) * 1000, 2))


if __name__ == "__main__":
    run()
