"""X-008. Полный офлайн-перенос и чтение по одному G, Python 3.9+."""
import argparse
import json
from pathlib import Path
import sys
from .algebra import check
from .reader import Graph, stable
from .storage import load


def display(data):
    print(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True))


def graph_at(path):
    return Graph.read(path / "G.json.gz" if path.is_dir() else path)


def query(args):
    from .ledger import entry
    g = graph_at(args.folder)
    view = g.slice(args.known, args.on)
    key = args.id
    check(not (args.versions and (args.test is not None or args.values is not None)), "version or test")
    if args.versions:
        uid = stable(key) if "/" in key else "B/" + key
        check(uid.startswith("B/"), "versions of M1 constraints only")
        docs = []
        for k in g.versions.get(uid, []):
            known = g.rows[k]["p"]["known"]
            if known <= view.known:
                answers = g.slice(known, args.on).query(k)
                for a in answers:
                    a.update(as_known=known, latest_at_cutoff=view.latest.get(uid) == k)
                    if view.known >= g.snapshot:
                        a["retrospective"] = dict(assessment=entry(g, k),
                            tests={t: g.rows[t] for t in g.guards[k]}, latest_at_cutoff=k == view.latest.get(uid))
                docs.extend(answers)
        return docs
    docs = view.query(key)
    if args.test is not None or args.values is not None:
        check(len(docs) == 1, "unique visible subject required")
        r = docs[0]
        source = r["key"]
        if args.test is not None:
            matches = [k for k in r.get("tests", {}) if k.rsplit("/", 1)[1] == args.test]
            check(len(matches) == 1, "test not found or not available yet")
            source = matches[0]
        check(view.visible(source), "not available")
        inputs = json.loads(args.values or "{}")
        check(isinstance(inputs, dict), "JSON object required")
        if source.startswith("spec/"):
            from .arithmetic import arithmetic
            from .algebra import canonical_number
            p = g.rows[source]["p"]
            check("arithmetic" in p and args.comparable, "explicit --comparable and R31 required")
            result = canonical_number(arithmetic(p["arithmetic"], inputs, educational=True, comparable=True))
        else:
            result = g.test(source, inputs)
        return dict(status="учебная подстановка", key=source, inputs=inputs, answer=result, automatic=False)
    for doc in docs:
        address = doc["key"]
        if address in g.rows and "raw" in g.rows[address] and view.known >= g.snapshot:
            report = entry(g, address)
            doc["assessment"] = {k: report[k] for k in ("question", "answer", "permission", "complete",
                                                     "blocks", "lost", "free", "retest", "flags", "provenance")}
        if args.layers:
            doc["property_rows"] = {q: g.property_row(q) for q in doc.get("layers", [])}
        if args.brief:
            for field in ("addresses", "references", "links", "group_members", "tests", "layers"):
                doc.pop(field, None)
            if "fact" in doc:
                p = doc["fact"]["p"]
                doc["fact"] = dict(op=doc["fact"]["op"], roles=doc["fact"]["roles"],
                                   properties={k: p[k] for k in ["label", "known", "rule", "status",
                                                                  "since", "until", "condition"] if k in p})
            if "assessment" in doc:
                for field in ("flags", "free", "provenance"):
                    doc["assessment"].pop(field)
    return docs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    commands = {}
    for name, description in [
            ("build", "новый каталог, по умолчанию полный опыт с проверками"),
            ("verify", "проверить сохранённое по реестрам и изолированно повторить чтение"),
            ("compare", "сравнить две сборки по всем каноническим данным"),
            ("query", "вопрос по ID из G, без доступа к старым графам"),
            ("summary", "пересчитать таблицы по ведомостям"),
            ("run", "повторить учебные расчёты по G и входам сценария")]:
        command = commands[name] = sub.add_parser(name, help=description)
        command.add_argument("folder", type=Path)
    commands["build"].add_argument("--variant", type=int, default=5, choices=range(1, 6),
                                    help="1–4 только промежуточный граф")
    commands["compare"].add_argument("second", type=Path)
    commands["run"].add_argument("--inputs", type=Path)
    commands["summary"].add_argument("--costs", action="store_true")
    q = commands["query"]
    q.add_argument("id")
    q.add_argument("--known", help="время знания YYYY-MM-DDTHH:MM:SSZ")
    q.add_argument("--on", help="дата действия YYYY-MM-DD")
    q.add_argument("--versions", "--all-versions", action="store_true", help="по M1 в моменты регистрации")
    q.add_argument("--test", help="имя теста, например level")
    q.add_argument("--values", help="JSON со значениями и единицами")
    q.add_argument("--comparable", action="store_true", help="явная учебная сопоставимость для R31")
    q.add_argument("--layers", action="store_true")
    q.add_argument("--brief", action="store_true")
    args = parser.parse_args()
    if args.command == "query":
        display(query(args))
    elif args.command == "run":
        from .dynamics import replay
        path = args.folder if args.folder.is_dir() else args.folder.parent
        display(replay(graph_at(args.folder), load(args.inputs or path / "scenarios.json")))
    elif args.command == "summary":
        from .ledger import aggregate, render
        if args.costs:
            from .costs import recalculate
            print(recalculate(args.folder), end="")
        else:
            print(render(aggregate(args.folder)), end="")
    else:
        from . import workflow
        if args.command == "build":
            workflow.build(args.folder, args.variant)
        elif args.command == "compare":
            workflow.identical(args.folder, args.second)
        elif args.command == "verify":
            workflow.verify(args.folder)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, FileExistsError, KeyError) as exc:
        raise SystemExit("X008: " + str(exc))
