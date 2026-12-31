"""Recalculate the bounded comparison on exactly the same version keys."""
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path
import re
from .algebra import check, OPS
from .reader import CORE, space, one, signature_counts
from .storage import encode, stamp, write, load
from .grades import grade, category
from .ledger import stream
from .inventory import norm


def shape(expr):
    if isinstance(expr, str):
        return "_"
    return [expr[0], *map(shape, expr[1:])]


def footprint(facts, base=False):
    """Canonical observable programs, with template addresses expanded before comparing."""
    scores, questions, classes = {}, {}, defaultdict(Counter)
    inputs = 0
    ops, templates = set(), set()
    for k, r in facts.items():
        if space(k) in CORE:
            result, cause = grade(k, r, base)
            classes[category(k, r)][result] += 1
            scores[k] = (result, cause)
            if base:
                continue
            if space(k) == "L":
                questions[k] = stamp([r["op"], {n: v for n, v in r["roles"].items() if n != "via"},
                                      r["p"]["sign_role"], r["p"]["lag"], r["p"]["policy"]])
            elif space(k) in ("E", "B"):
                questions[k] = stamp([r["op"], {n: v for n, v in r["roles"].items()
                                               if not n.startswith("quantity.")}, r["raw"]])
        elif r["op"] == "bind" and not base:
            p = r["p"]
            inputs += len(p["in"])
            ops.add(p["rule"])
            templates.add(stamp({k: shape(tree) for k, tree in p["out"].items()}))
            questions[k] = stamp([p, {name: facts[v[0]]["p"] if space(v[0]) == "X" else v
                                      for name, v in r["roles"].items()}])
    counts = signature_counts(facts) if not base else {}
    status = Counter(grade for grade, _ in scores.values())
    return dict(scores=scores, answers=questions,
                report=dict(grade=status, classes=classes, remaining=len(scores)-status["full"],
                            programs=counts.get("operators", {}).get("bind", 0), input_slots=inputs,
                            rules=len(ops), shapes=len(templates), graph=counts))


def compare(folder, source, tables, final, previous):
    from .importer import convert
    first, last = None, None
    stages, transitions = {}, {}
    for v in range(1, 6):
        facts = final if v == 5 else convert(source, v, tables)[0]
        if v == 1:
            base = footprint(facts, True)
            references = sum(r.op == "ref" for r in source[0].records())
            total = previous["counts"]["items"]
            base["report"]["graph"] = dict(total=total, roles=previous["counts"]["ports"],
                sorts={"R": references, "X": 0, "M": total - references, "X_template": 0})
            stages["D"] = base["report"]
            transitions = {k: {"D": result} for k, result in base["scores"].items()}
        stage = footprint(facts)
        scores, answers, report = stage["scores"], stage["answers"], stage["report"]
        check(set(scores) == set(transitions), ("different denominators", v))
        for k, status in scores.items():
            transitions[k]["v" + str(v)] = status
        if last:
            check(all(answers.get(k) == val for k, val in last.items()), ("lost program or role", v))
            report["kept_checks"] = len(last)
            report["added_checks"] = len(answers) - len(last)
        if first is None:
            first = scores
        stages["v" + str(v)] = report
        last = answers
        del facts
    with stream(folder / "transitions.jsonl.gz") as add:
        for k in sorted(transitions):
            add(dict(key=k, grades=transitions[k]))
    completed = sum(old[0] != "full" and scores[k][0] == "full" for k, old in first.items())
    loss = sum(old[0] == "full" and scores[k][0] != "full" for k, old in first.items())
    check(loss == 0, "regression in completeness")
    with Path(__file__).with_name("conditions.jsonl").open(encoding="utf-8") as file:
        annotations = Counter()
        import json
        for line in file:
            annotations[json.loads(line)[1]] += 1
    write(folder / "comparisons.json", dict(stages=stages, accepted=[1, 2, 3, 4], rejected=[5, 6],
          resolved_since_first=completed, lost=loss, annotations=annotations, expression_operators=OPS))


# Synonym hypotheses operate on names only, never normalize a series ID.
SYNONYMS = {
    "lead_time": r"lead time|срок (?:исполнения|поставки|доставки)|время доставки",
    "inventory": r"складск\w* остат|запас(?:ы|ов|а)?\b",
    "capex": r"\bcapex\b|капитальн\w+ затрат|капвложен",
    "cashflow": r"денежн\w+ поток|cash flow",
    "processing": r"маржа переработки|crack spread",
    "yield": r"доходность|дохо́дность|yield",
}


def dictionary(g, folder):
    labels, ids, names = defaultdict(list), defaultdict(set), defaultdict(set)
    raw, normal, opposite = set(), set(), Counter()
    mapped = 0
    with stream(folder / "dictionary.jsonl.gz") as add:
        for key, r in sorted(g.rows.items()):
            if r["op"] == "template":
                p = r["p"]
                labels[p["measure"]].append(key)
                origins = g.origins(key)
                add(dict(decision="share_form" if len(origins) > 1 else "single", key=key,
                         origins=origins, signature=p, instance_merge=False,
                         basis="same framed template, bindings remain independent"))
            if space(key) == "E":
                p = r["p"]
                if p["kind"] in ("condition", "change"):
                    raw.add(p["definition"])
                    normal.add(norm(p["definition"]))
                    for label, term in SYNONYMS.items():
                        if re.search(term, norm(p["definition"])):
                            names[label].add(p["definition"])
                            ids[label].add(key)
                if p["opposite"] and key < "E/" + p["opposite"]:
                    other = "E/" + p["opposite"]
                    same = set(g.derived[key]) & set(g.derived[other])
                    reason = ("same_template" if same else "different_measure" if
                              p["definition"] != g.rows[other]["p"]["definition"] else "no_common_template")
                    opposite[reason] += 1
                    add(dict(decision="keep_definitions", a=key, b=other, common=sorted(same), basis=reason))
            if space(key) == "place":
                mapped += len(r["p"]["aliases"])
                add(dict(decision="lookup_only", key=key, aliases=r["p"]["aliases"], basis="geography_aliases"))
        for label in sorted(names):
            add(dict(decision="reject_instance_merge", token=label, labels=sorted(names[label]),
                     origins=sorted(ids[label]), basis="possible lexical overlap only, need same owner, measure, "
                     "scope, series, unit, version, instant, base and window"))
        rejected = Counter()
        for word, bucket in sorted(labels.items()):
            for a, b in combinations(bucket, 2):
                left, right = g.rows[a]["p"], g.rows[b]["p"]
                different = sorted(k for k in left.keys() | right.keys() if left.get(k) != right.get(k))
                check(different, ("duplicate template", a, b))
                add(dict(decision="reject_name_only", a=a, b=b, differing=different))
                rejected[",".join(different)] += 1
    mistakes = [k for k, r in g.rows.items() if r["op"] == "signal" and r["p"]["timing"] == "FORWARD"]
    check(mistakes and sum(rejected.values()), "missing counterexample")
    return dict(raw=len(raw), normalized=len(normal), alias_keys=mapped,
                synonym_candidates={k: len(v) for k, v in names.items()}, signatures=len(labels),
                ambiguous_names=sum(len(bucket) > 1 for bucket in labels.values()),
                rejected=dict(rejected), rejected_pairs=sum(rejected.values()), opposites=opposite,
                timing_collapse=dict(wrong=len(mistakes), examples=sorted(mistakes)[:8]))
