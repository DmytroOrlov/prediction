"""Ответ по ID с указанием оснований и границ вывода."""
from collections import Counter


def coverage(registry, known=None):
    cases = registry.records(known)
    sources = {key for r in cases.values() for key in r["evidence"]}
    counts = Counter(r["status"] for r in cases.values())
    sectors = Counter(r["sector"] for r in cases.values() if r["status"] != "narrowed")
    return (f"Ограничений {sum(sectors.values())}, подтверждено {counts['confirmed']}, "
            f"отдельно сужено {counts['narrowed']}. "
            f"Направлений с ≥5 случаями {sum(n >= 5 for n in sectors.values())}. "
            f"Источников {len(sources)}.")


def explain(graph, start, reverse=False, detailed=False):
    lines = ["Сбой у источника → возможные потребители" if reverse
             else "Потребитель → необходимые входы"]
    paths = list(graph.paths(start, reverse))
    lines.append(f"{start} · {graph.objects[start]['label']}")
    if not paths:
        lines.append("Подтверждённых путей в этом срезе нет. Зависимость остаётся неизвестной.")
    used = {}
    for path in paths:
        lines.append(" → ".join(path.nodes) + "  [" + ", ".join(path.facts) + "]")
        used.update(dict.fromkeys(path.facts))
    for key in used:
        r = graph.facts[key]
        lines.append(f"{key} · {r['stage']} · [{r['since']}, {r['until']}) · "
                     + ", ".join(r["evidence"]))
        lines.append(f"  {r['use']} {r['limit']} {r['check']}")
        if detailed:
            for ref, claim in r["evidence"].items():
                s = graph.refs[ref]
                lines.append(f"  {ref} · {claim} {s['title']} ({s['origin']}, "
                             f"{s['published'] or 'дата не установлена'}, получено "
                             f"{s['retrieved']}) {s['url']}")
    if paths:
        lines.append("Путь показывает зависимость. Ущерб зависит от запаса, срока и замены.")
    return "\n".join(lines)


def compare(graph, left, right):
    ids = graph.common(left, right) if left in graph.objects and right in graph.objects else []
    if ids:
        shared = ", ".join(f"{key} ({graph.objects[key]['label']})" for key in ids)
        return (f"У {left} и {right} есть общие входы — {shared}. "
                "Смена продавца на этих путях сохраняет общий риск. "
                "Происхождение других партий, их остатки и квоты нужно проверить отдельно.")
    return (f"{left} и {right} — независимость неизвестна. "
            "Нужны происхождение партий, отдельные квоты и маршрут.")
