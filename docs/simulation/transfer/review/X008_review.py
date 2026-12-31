#!/usr/bin/env python3
"""Read-only review of Predictions X-008, Python 3.9+. Run from work/ in the unpacked kit:
    python ../X008_review.py ../result
Alternatively use --repo PATH_TO_WORK and specify the path to result/ or files/.
The JSON is an observation log. A zero exit code means that the review ran, not that every
semantic finding is resolved. No network, repository edits or external packages.
"""
import argparse
import csv
from collections import Counter, defaultdict, deque
from copy import deepcopy
from fractions import Fraction
import gzip
import hashlib
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
REFERENCE = "c2402b975b0fce97034772105d44ea5b302d74d64db1e7fd8edf9decb2eabef5"


def sha(path, unpack=False):
    h = hashlib.sha256()
    with (gzip.open if unpack else open)(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def read_ledger(path):
    grades, families, main, statuses, ids, reasons = {}, set(), Counter(), Counter(), set(), Counter()
    groups = defaultdict(Counter)
    with gzip.open(path, "rt", encoding="utf-8") as f:
        for line in f:
            x = json.loads(line)
            key, grade = x["key"], x["complete"]
            if key in grades:
                raise ValueError("Duplicate key " + key)
            grades[key] = grade
            ids.add((x["namespace"], x["id"]))
            groups[x["category"]][grade] += 1
            if grade != "full":
                reasons[x["reason"]] += 1
            if x["category"] == "PRIMARY_EVENT" and grade == "full":
                families.add(x["family"])
            main[x["answer"]["status"]] += 1
            statuses.update(v["status"] for v in x["questions"].values())
    return grades, dict(ids=len(ids), versions=len(grades), grades=Counter(grades.values()),
                        by_class=groups, primary_full_families=sorted(families), reasons=reasons,
                        main=main, all_questions_including_na=statuses)


def topology(g, full):
    rows = g.rows
    primary = {k for k, r in rows.items() if k.startswith("E/") and r["raw"]["Node_Kind"] == "PRIMARY_EVENT"}
    reverse = defaultdict(set)
    matches = Counter()
    latest = set(g.slice().latest.values())
    applied, confirmed = set(), set()
    for r in rows.values():
        roles = r["roles"]
        if r["op"] == "cause":
            reverse[roles["y"][0]].add(roles["x"][0])
        if r["op"] != "match":
            continue
        matches[r["p"]["status"]] += 1
        if r["p"]["status"] == "applies":
            target, case = roles["concept"][0], roles["case"][0]
            applied.add(target)
            if case in latest and rows[case]["op"] == "needs":
                confirmed.add(target)

    def upstream(targets):
        # Concept -> (zero or more cause edges) -> concept referenced by an applies match.
        dist = dict.fromkeys(targets, 0)
        q = deque(targets)
        while q:
            node = q.popleft()
            for parent in reverse[node]:
                if parent not in dist:
                    dist[parent] = dist[node] + 1
                    q.append(parent)
        hits = {k: dist[k] for k in sorted(primary & dist.keys())}
        return dict(targets=sorted(targets), primary_min_hops=hits,
                    primary_full=sorted(full & hits.keys()))

    return dict(note="Structural only. No validity date, guards, material effects or predictions.",
                primary=len(primary), outgoing_cause=len(primary & set().union(*reverse.values())),
                matches=matches, all_applies=upstream(applied), latest_needs_only=upstream(confirmed))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("result", type=Path)
    parser.add_argument("--queue", type=Path, help="Optional new CSV path for manual checks. No overwrites.")
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    args = parser.parse_args()
    base = args.result
    sys.path.insert(0, str(args.repo.resolve()))
    from research.transfer.reader import Graph
    from research.transfer.dynamics import clean, customers, passage, qty, range_check, run_line, shipments
    manifest = json.loads((base / "manifest.json").read_text(encoding="utf-8"))
    for name, metadata in manifest["files"].items():
        if Path(name).name != name or sha(base / name) != metadata["sha256"]:
            raise ValueError("File mismatch " + name)
    graph_path = base / "G.json.gz"
    digest = sha(graph_path, True)
    g = Graph.read(graph_path)
    rows = g.rows
    s = json.loads((base / "scenarios.json").read_text(encoding="utf-8"))
    grades, coverage = read_ledger(base / "coverage.jsonl.gz")
    if set(grades) != set(g.core):
        raise ValueError("Ledger and graph keys disagree")
    full = {k for k, grade in grades.items() if grade == "full"}
    events = {k: v for k, v in rows.items() if k.startswith("E/")}
    out = dict(sha256=digest, original_x008=digest == REFERENCE, manifest_files=len(manifest["files"]),
               facts=len(rows), operations=Counter(r["op"] for r in rows.values()),
               roles=sum(len(a) for r in rows.values() for a in r["roles"].values()),
               coverage=coverage, bridges=topology(g, full))
    out["unresolved_among_full"] = dict(
        E=sum(k in full and r["p"]["binding"].startswith(("UNRESOLVED", "MISSING", "NEEDS_"))
              for k, r in events.items()),
        L=sum(k in full and k.startswith("L/") and r["p"]["context"] == "UNRESOLVED_ENDPOINT"
              for k, r in rows.items()))
    tests = out["probes"] = {}

    def query(addr, **kwargs):
        try:
            return g.test(addr, kwargs)
        except (ValueError, KeyError) as err:
            return {"error": str(err)}

    low = sorted(k for k, r in events.items() if k in full and r["p"]["kind"] == "condition"
                 and r["p"]["definition"].lower().startswith("низк"))
    tests["low_state"] = dict(
        review_candidates=low, grade=grades["E/E5223"], label=events["E/E5223"]["p"]["label"],
        ratio=query("test/E/E5223/ratio", a=qty(5, "t"), b=qty(100, "t")),
        threshold_pct=10, raw_ratio_pct={str(a): query("test/E/E5223/level", level=qty(a, "%"),
                                                     threshold=qty(10, "%")) for a in [5, 10, 20]},
        requirement="Resolve HIGH_STATE vs low raw ratio explicitly or mark ambiguous.")
    debt = sorted(k for k, r in events.items() if k in full and
                  "краткосрочного внешнего долга к доступным резервам" in r["p"]["definition"].lower()
                  and rows.get("test/" + k + "/share", {}).get("p", {}).get("rule") == "subset_share/1")
    tests["debt_reserves"] = dict(
        same_rule=debt, grade=grades["E/E10197"], expected_ratio="6/5",
        observed=query("test/E/E10197/share", part=qty(120, "USD"), total=qty(100, "USD")))
    points = [k for k, r in events.items() if "quantity.subset" in r["roles"] and
              "quantity.measure" in r["roles"] and
              rows[r["roles"]["quantity.measure"][0]]["p"]["unit"] == "pp"]
    if args.queue is not None:
        with gzip.open(base / "transitions.jsonl.gz", "rt", encoding="utf-8") as f:
            before = {item["key"]: item["grades"]["v4"][0] for item in map(json.loads, f)}
        with args.queue.open("x", encoding="utf-8-sig", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["Проверка", "Ключ", "Семейство", "Класс", "v4", "v5", "Определение", "Вопрос"])
            for group, keys, question in [
                ("Порог", low, "Какой уровень измеряется и в какую сторону направлен порог?"),
                ("Долг и резервы", debt, "Может ли числитель превышать знаменатель?"),
                ("Доли и пункты", points, "Как связаны уровень в % и разница в п.п.?")]:
                for k in sorted(keys):
                    r = events[k]
                    writer.writerow([group, k, r["p"]["cluster"], r["raw"]["Node_Kind"],
                                     before[k], grades[k], r["p"]["label"], question])
    levels = [query("test/E/E9999/share", part=qty(i, "orders"), total=qty(100, "orders"))
              for i in [10, 15]]
    tests["share_to_change"] = dict(
        same_interface=len(points), full=len(full.intersection(points)), levels=levels,
        grade=grades["E/E9999"], expected_delta_pp=5, relative_change_pct=50,
        observed=query("test/E/E9999/change", base=qty(levels[0]["percentage"], "%"),
                       now=qty(levels[1]["percentage"], "%"), threshold=qty(2, "pp")))
    for rate in ("1/5", "3/10"):
        base_run = run_line(g, s, 2, rate)
        totals = {i: run_line(g, s, 2, rate, reserve_start=i)["total"]
                  for i in range(1, s["line"]["days"]+1)}
        safe = [i for i, t in totals.items() if t == base_run["days"] * base_run["plan"]]
        tests["S3_loss_" + rate] = dict(
            first=base_run["first"], total=base_run["total"], deadline_at_start=base_run["deadline_at_start"],
            output_by_reserve_start=totals, last_receipt_start_for_full_plan=max(safe, default=None),
            viable_decisions_for_4day_prep_from_day_1=[i-4 for i in safe if i > 4])
    interval = range_check(g, dict(s, forward=dict(s["forward"], loss_range=["1/5", "3/10"])))
    tests["S3_interval"] = dict(requested=["1/5", "3/10"], result=interval,
                                out_of_range=[v["loss"] for v in interval["samples"]
                                              if not Fraction(1, 5) <= v["loss"] <= Fraction(3, 10)])
    mixed = passage(g, s)
    slot = "test/" + mixed["application"] + "/slot"
    tests["B007"] = dict(key=slot, limit=mixed["ordinary_limit"], unserved=mixed["unserved_lower_bound"],
                         supplied_free=7, requested=7, individual=query(slot, ordinary=True, booking=True,
                         compatible=True, free=qty(7, "slots/day"), requested=qty(7, "slots/day")))
    c = deepcopy(s["clients"])
    c["orders"].append(dict(to="A", rank=100, max=10, start=c["days"]+1, pool=None, delay=0))
    tests["S5"] = dict(before=customers(g, s, s["clients"])["totals"], new_order=c["orders"][-1],
                       after=customers(g, s, c)["totals"])
    tests["S4"] = dict(normal=shipments(g, s, stopped=False)["total"],
                       stopped=shipments(g, s, stopped=True)["total"],
                       independent=shipments(g, s, stopped=True, switch=True)["total"],
                       stock=shipments(g, s, stopped=True, larger=True)["total"])
    checks = 0
    for stock in (0, 1, 2, Fraction(21, 10), Fraction(11, 5), 3, 14):
        for loss in [Fraction(j, 28) for j in range(29)]:
            run = run_line(g, s, stock, loss)
            first = (stock // loss) + 1 if loss else None
            expected = first if first is not None and first <= 14 else None
            if run["first"] != expected or run["total"] != min(1400, 100*(stock+14*(1-loss))):
                raise ValueError(("S3 mass balance or timing", stock, loss))
            checks += 1
    out["S3_reference_checks"] = checks
    print(json.dumps(clean(out), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
