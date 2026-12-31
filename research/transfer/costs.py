"""Measure explicit grammar, attributed properties and rule families separately."""
from collections import Counter, defaultdict
from pathlib import Path
from .algebra import OPS, check
from .comparisons import shape
from .conditions import vocabulary
from .inventory import norm
from .ledger import csv_file, rows
from .reader import space, one
from .storage import encode, load, stamp


def measure(g, out):
    programs, sources, rules = Counter(), Counter(), Counter()
    fields, elements, ports, operators = Counter(), Counter(), Counter(), Counter()
    examples, templates, sizes = defaultdict(list), defaultdict(set), Counter()
    shapes, kinds, labels = defaultdict(set), defaultdict(set), Counter()
    source_questions, used_templates = defaultdict(set), set()

    def count_nodes(tree):
        if isinstance(tree, str):
            return 0
        operators[tree[0]] += 1
        return 1 + sum(count_nodes(c) for c in tree[1:])

    for k, r in sorted(g.rows.items()):
        ns, p = space(k), r["p"]
        elements[ns] += 1
        fields[ns] += len(p)
        sizes[ns] += len(encode(p))
        if "raw" in r:
            sizes["raw"] += len(encode(r["raw"]))
        if ns in ("E", "L", "B"):
            sources[p["rule"]] += 1
            if ns == "L":
                labels[norm(p["condition"])] += 1
        if r["op"] != "bind":
            continue
        rule = p["rule"]
        subject = one(r, "subject")
        source_questions[rule].add(subject)
        programs[rule] += 1
        if len(examples[rule]) < 3:
            examples[rule].append(k)
        for field in p["parts"]:
            x = one(r, field)
            templates[rule].add(x)
            used_templates.add(x)
        shapes[rule].add(stamp({a: shape(tree) for a, tree in p["out"].items()}))
        kinds[rule].add(stamp(p))
        ports[rule] += len(p["in"]) - len(p.get("constants", {}))
        for tree in p["out"].values():
            rules[rule] += count_nodes(tree)
    summary = [(name, programs[name], len(source_questions[name]), len(shapes[name]), len(kinds[name]),
                len(templates[name]), ports[name], rules[name], " ".join(examples[name]))
               for name in sorted(programs)]
    csv_file(out / "rules.csv", summary, ["rule", "programs", "subjects", "operator_shapes", "typed_forms",
                                         "templates", "free_ports", "operator_calls_in_trees", "examples"])
    sizes["layers"] = len(encode(g.data["layers"]))
    sizes["catalogs"] = len(encode(g.data["catalogs"]))
    manual = vocabulary()
    check(all(label in labels for label in manual), "unused phrase")
    annotated = Counter()
    for phrase, (kind, _) in manual.items():
        annotated[kind] += labels[phrase]
    unique = {p for t in kinds.values() for p in t}
    unbound_templates = {k for k, r in g.rows.items() if r["op"] == "template"} - used_templates
    at = Path(__file__).resolve().parent
    code = {p.name: dict(lines=len(p.read_bytes().splitlines()), bytes=p.stat().st_size)
            for p in sorted(at.iterdir()) if p.suffix in (".py", ".json", ".jsonl")}
    return dict(elements=elements, property_fields=fields, property_payload_bytes=sizes, code=code,
                programs=sum(programs.values()), typed_forms=len(unique),
                bind_rules=len(programs), source_rule_counts=sources, free_arguments=sum(ports.values()),
                expression_language=len(OPS), operator_calls=operators, unused_templates=sorted(unbound_templates),
                distinct_conditions=len(labels), annotated_phrases=len(manual), annotated_occurrences=annotated,
                annotation_singletons=sum(labels[k] == 1 for k in manual),
                distinct_output_shapes=len({v for group in shapes.values() for v in group}))


def render(comparisons, report):
    lines = ["# Проверка вариантов и цена представления", "",
             "У всех вариантов один набор исходных версий. Число входов включает повторения и константы. "
             "У D посчитаны исходные позиции X-007. В остальных вариантах учтены также ссылки на контекст, "
             "основания, шаблоны и проекты. Эти позиции не являются дополнительными фактами.",
             "", "| Вариант | Полностью | Частично | Сохранено | Остаток | Элементы | Роли | Шаблоны X | Программы | Входы | Правила bind | Формы выходов |",
             "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for name, d in sorted(comparisons["stages"].items()):
        grade, graph = d["grade"], d["graph"]
        values = [name, grade["full"], grade["partial"], grade["stored"], d["remaining"],
                  graph["total"], graph["roles"], graph["sorts"]["X_template"],
                  d["programs"], d["input_slots"], d["rules"], d["shapes"]]
        lines.append("| " + " | ".join(map(str, values)) + " |")
    m = report["complexity"]
    nd = report["dictionary"]
    c = report["transitions"]
    lines += ["", f"С первой полной сборки разрешено {c['resolved']} трудных версий, "
              f"обратных переходов из полной категории {c['lost']}. "
              f"Проверка по названию отвергла {nd['rejected_pairs']} пар. "
              f"При свёртке по времени потеряли бы роль {nd['timing_collapse']['wrong']} сигналов.",
              "", "## Что скрыто в свойствах и процедурах", "",
              f"Операций в грамматике {m['expression_language']}, вхождений в деревья {sum(m['operator_calls'].values())}. "
              f"Уникальных программ с учётом типов, имён и ограничений {m['typed_forms']}. "
              f"Свободных входных позиций {m['free_arguments']}. "
              f"Шаблонов без прямого упоминания из программ {len(m['unused_templates'])}.",
              "", f"Различных условий L после нормализации {m['distinct_conditions']}. "
              f"Аннотированных формулировок {m['annotated_phrases']}, в том числе "
              f"встретившихся один раз {m['annotation_singletons']}. "
              "Аннотация может обозначать только список для проверки.",
              "", "| Пространство | Элементы | Верхние поля свойств | Байт свойств |",
              "|---|---:|---:|---:|"]
    for key, n in sorted(m["elements"].items()):
        lines.append(f"| {key} | {n} | {m['property_fields'][key]} | {m['property_payload_bytes'][key]} |")
    sizes = m["property_payload_bytes"]
    lines += ["", f"Отдельно исходные записи в raw занимают {sizes['raw']} байт, слои {sizes['layers']}, "
              f"каталоги {sizes['catalogs']}. Подсчёт в UTF-8 без сжатия, без ключей контейнеров и ролей.",
              "", "| Файл в research/transfer | Физические строки | Байт |", "|---|---:|---:|"]
    for k, d in sorted(m["code"].items()):
        lines.append(f"| {k} | {d['lines']} | {d['bytes']} |")
    return "\n".join(lines) + "\n"


def recalculate(folder):
    counts = defaultdict(Counter)
    for r in rows(folder / "transitions.jsonl.gz"):
        for name, state in r["grades"].items():
            counts[name][state[0]] += 1
    comp = load(folder / "comparisons.json")
    check({k: r["grade"] for k, r in comp["stages"].items()} == counts, "transition ledger")
    return render(comp, load(folder / "checks.json"))
