"""Answers and coverage derived from the read-back graph, with no access to source tables."""
import csv
import gzip
import io
import json
from collections import Counter, defaultdict
from contextlib import contextmanager
from .reader import CORE, LINKS, space, one, stable, address_key, signature_counts
from .grades import REASONS, grade, category
from .storage import encode, load, write
from .algebra import check

FULLNESS = ("full", "partial", "stored")
OUTCOMES = ("unique", "formula", "bounds", "missing", "conflict", "unimplemented", "na")
PERMISSION = ("blocked", "research", "justified")
QUESTIONS = {
    "change": "Как проверить изменение или аномалию?", "state": "Как проверить высокий уровень?",
    "event": "Как проверить наступление?", "scenario": "Как проверить состав сценария?",
    "cause": "Какова гипотеза передачи?", "feedback": "Какая возможна реакция?",
    "modify": "Что меняет это состояние?", "conflict": "Что сравнивается симметрично?",
    "signal": "О чём сигнал и когда?", "geo": "Как соотносятся места?",
    "reference": "Кто это и какова роль?", "path": "Какой путь обоснован на начало периода по этой версии?",
    "guard": "Как проверить условие?", "value": "Каков эффект физического воздействия?",
    "volume": "Сколько реально доступно потребителю?", "proof": "Каков предел свидетельства?",
    "observation": "Было ли наблюдение с этим значением или событием?",
    "match": "Есть ли основание отождествить объект или ограничение с записью каталога?",
}

# These are the specific information requirements for additional questions.
REQUIRED = {
    "observation": "Датированный эпизод или измерение и время доступности, объект и источник",
    "match": "Однозначное указание обеих сторон на один объект, версию, стадию и область",
    "proof": "Документальное подтверждение условий use, limit и контрольного вопроса check",
    "volume": "Доступ, право, уже занятые доли, запас, поток и предел в общих единицах на дату",
    "guard": "Значения именованных условий или критерий активации, временные метки и режим",
    "value": "Измеренные входы, оценка эффекта и допуск после предметной проверки",
    "event": "Участники, наступление каждого компонента, критерий и временные метки",
    "scenario": "Составные эпизоды, порядок, совместность и применимость к одной области",
    "change": "Ряд и владелец, единица, база, окно, время известности и порог",
    "state": "Измерение на заданный момент и срок его действия, владелец, единица и порог",
}


@contextmanager
def stream(path):
    with path.open("wb") as raw, gzip.GzipFile(filename="", fileobj=raw, mode="wb",
                                               mtime=0, compresslevel=6) as gz:
        yield lambda row: gz.write(encode(row) + b"\n")


def rows(path):
    with gzip.open(path, "rt", encoding="utf-8") as src:
        for line in src:
            yield json.loads(line)


def csv_file(path, records, fields=None):
    with path.open("w", encoding="utf-8", newline="") as out:
        writer = csv.writer(out, lineterminator="\n")
        if fields:
            writer.writerow(fields)
        writer.writerows(records)


def outcome(status, answer):
    check(status in OUTCOMES, status)
    return {"status": status, "answer": answer}


def alignment(g, k):
    links = g.maps[k]
    types = {g.rows[x]["p"]["status"] for x in links}
    return "supported" if types & {"applies", "context"} else "candidate" if links else "none"


def evidence(g, k, ns, item):
    p = item["p"]
    if ns == "B":
        return dict(record=g.data["source"]["location"][k], evidence=p["evidence"])
    if ns == "object":
        return dict(batches=g.data["source"]["location"][k])
    return dict(table=g.data["source"]["files"][ns], evidence=item["roles"].get("evidence", []))


def entry(g, k):
    item = g.rows[k]
    op, ns, p = item["op"], space(k), item["p"]
    c = category(k, item)
    status, loss = grade(k, item)
    reason = REASONS[loss] if loss else ("", "", "", "")
    tests = g.guards[k]
    free = {t: {name: u for name, u in g.rows[t]["p"]["in"].items()
                if name not in g.rows[t]["p"].get("constants", {})} for t in tests}
    for x in g.derived[k]:
        if space(x) == "X":
            free[x] = {name: v for name, v in g.rows[x]["p"].items()
                       if isinstance(v, str) and v.startswith("?")}
    permit, form, flags = "justified", "reference", list(p.get("flags", ()))
    questions = {}
    if ns == "E":
        permit = "research" if tests else "blocked"
        form = "predicate" if tests else "reference" if status == "stored" else "qualitative"
        main = "state" if p["kind"] == "condition" else p["kind"]
        if loss in ("slash", "direction", "critical_level_or_change"):
            answer = "bounds"
        elif tests:
            answer = "formula"
        else:
            answer = "unimplemented" if status == "stored" else "missing"
        questions[main] = outcome(answer, dict(
            meaning=p["meaning"], scope=p["scope"], direction=p["direction"], tests=tests,
            opposite=p["opposite"], definition=p["definition"]))
        questions["observation"] = outcome("missing", "Нет эпизода с владельцем, временем и наблюдением")
        if p["binding"].startswith(("UNRESOLVED", "MISSING", "NEEDS_")):
            flags.append("unresolved_anchor")
    elif ns == "L":
        main, permit = op, "blocked"
        form = "constraint" if op == "conflict" else "qualitative"
        questions[main] = outcome("unique", g.relation(k))
        questions["guard"] = outcome("formula" if tests else "missing" if loss == "controls"
                                     else "unimplemented", tests or p["condition"])
        questions["value"] = (outcome("na", "Не физический переход")
                              if op in ("signal", "conflict") else
                              outcome("missing", "Нет подтверждённого коэффициента и допуска"))
        if p["context"] == "UNRESOLVED_ENDPOINT":
            flags.append("unresolved_endpoint")
        if "±" in p["sign"]:
            flags.append("ambiguous_direction")
    elif ns == "B":
        form, main = "constraint", "path"
        permit = "justified" if op == "needs" else "blocked"
        roles = {x: item["roles"].get(x, []) for x in ("user", "input")}
        questions[main] = outcome("unique", dict(status=p["status"], since=p["since"], until=p["until"],
                                                 mode=p["meaning"]["mode"], **roles))
        questions["proof"] = outcome("formula" if tests else "missing",
                                     dict(terms=p["meaning"].get("evidence_terms", []),
                                          tests=tests, review=p["meaning"]["review"], limit=p["limit"]))
        questions["volume"] = outcome("missing" if op == "needs" else "na", p["check"])
    else:
        main = "geo" if ns == "geo" else "reference"
        answer = dict(role=p.get("role", op), label=p.get("label"), type=p.get("kind"),
                      status=p.get("status"), roles=item["roles"], url=p.get("url"))
        if ns == "geo":
            form = "qualitative"
        questions[main] = outcome("unique", answer)
    if ns in ("object", "B"):
        questions["match"] = outcome("missing", dict(identity="not established", association=alignment(g, k)))
    source = "M1" if ns in ("B", "doc", "object") else "4.4.1"
    for name, q in questions.items():
        if q["status"] not in ("unique", "na"):
            q["requires"] = REQUIRED[name]
    return dict(source=source, key=k, **address_key(k, item), category=c, family=p["cluster"],
                addresses=g.addresses(k), layers=g.properties.get(k, []), rule=p["rule"], provenance=evidence(g, k, ns, item),
                form=form, computation=any(u != "bool" for t in tests for u in g.rows[t]["p"]["types"].values()),
                main=main, question=QUESTIONS[main], answer=questions[main],
                questions=questions, free=free, permission=permit, origin_status=p.get("status"),
                automatic=False, complete=status, cause=loss, reason=reason[0], blocks=reason[1],
                lost=reason[2], retest=reason[3], flags=flags,
                detail=(p.get("check") or p.get("condition") or p.get("label")) if loss else "")


def produce(g, folder):
    by_id = defaultdict(list)
    with stream(folder / "coverage.jsonl.gz") as add, stream(folder / "exceptions.jsonl.gz") as residue:
        for k in g.core:
            row = entry(g, k)
            add(row)
            if row["complete"] != "full":
                residue(row)
            by_id[stable(k)].append({field: row[field] for field in
                    ("key", "known", "complete", "cause", "category", "permission")})
    with stream(folder / "ids.jsonl.gz") as add:
        for uid, records in sorted(by_id.items()):
            add(dict(id=uid, versions=records, last=records[-1],
                     ever=any(r["complete"] != "full" for r in records)))
    with stream(folder / "matches.jsonl.gz") as add:
        for k in g.core:
            if space(k) in ("object", "B"):
                add(dict(key=k, association=alignment(g, k), identity="unproved",
                         links=[dict(key=m, **g.rows[m]) for m in g.maps[k]],
                         last=k == by_id[stable(k)][-1]["key"],
                         limit="Нет доказательства тождества. Правила ищут только явные предметные совпадения."))
    write(folder / "graph-counts.json", signature_counts(g.rows))
    write(folder / "questions.json", QUESTIONS)
    return aggregate(folder)


def percentages(counts, total):
    return {k: {"n": n, "pct": round(100 * n / total, 4) if total else 0} for k, n in counts.items()}


def aggregate(folder):
    """Only the exported ledgers are used to count and format tables."""
    groups = defaultdict(Counter)
    examples, families, ids = defaultdict(list), defaultdict(set), defaultdict(set)
    problems, reason_counts, flags = Counter(), Counter(), Counter()
    forms, qs, primary = Counter(), defaultdict(Counter), defaultdict(Counter)
    count_per_id, blocked, numeric, blocked_ids = {}, Counter(), Counter(), defaultdict(set)
    eligibility = defaultdict(Counter)
    for r in rows(folder / "coverage.jsonl.gz"):
        k, c, complete = r["key"], r["category"], r["complete"]
        check(k not in count_per_id, k)
        count_per_id[k] = complete
        for label in ("ALL", r["source"], c):
            groups[label][complete] += 1
            eligibility[label][r["permission"]] += 1
            families[label].add(r["family"])
            ids[label].add(stable(k))
        if r["computation"]:
            for label in ("ALL", r["source"], c):
                numeric[label] += 1
        for name, q in r["questions"].items():
            qs[name][q["status"]] += 1
            if q["status"] not in ("unique", "na"):
                blocked[name] += 1
                blocked_ids[name].add(stable(k))
        primary[r["main"]][r["answer"]["status"]] += 1
        flags.update(r["flags"])
        forms[r["form"]] += 1
        if r["cause"]:
            problems[r["cause"]] += 1
            reason_counts[r["reason"]] += 1
            if len(examples[r["cause"]]) < 4:
                examples[r["cause"]].append(k)
    remaining = {k for k, v in count_per_id.items() if v != "full"}
    exceptions = [r["key"] for r in rows(folder / "exceptions.jsonl.gz")]
    check(len(exceptions) == len(set(exceptions)) and set(exceptions) == remaining, "residue")
    aggregate_ids = Counter()
    latest, ever, by_class, multi = Counter(), Counter(), defaultdict(Counter), Counter()
    for r in rows(folder / "ids.jsonl.gz"):
        aggregate_ids["total"] += 1
        aggregate_ids["ever"] += r["ever"]
        aggregate_ids["last"] += r["last"]["complete"] != "full"
        if len(r["versions"]) > 1:
            multi["ids"] += 1
            multi["versions"] += len(r["versions"])
            multi["ever"] += r["ever"]
            multi["last"] += r["last"]["complete"] != "full"
            multi["status_changed"] += len({q["category"] for q in r["versions"]}) > 1
        if space(r["id"]) == "B":
            c = r["last"]["category"]
            latest[c] += 1
            ever[c] += r["ever"]
            by_class[c][r["last"]["complete"]] += 1
    check(len(ids["ALL"]) == aggregate_ids["total"], "ID count")
    match = defaultdict(Counter)
    kinds = defaultdict(Counter)
    for r in rows(folder / "matches.jsonl.gz"):
        if r["last"]:
            match[space(r["key"])][r["association"]] += 1
            kinds[space(r["key"])].update(set(x["p"]["status"] for x in r["links"]))
    stats = {}
    for name, bucket in groups.items():
        total = sum(bucket.values())
        check(total == sum(bucket[x] for x in FULLNESS) == sum(eligibility[name].values()), name)
        stats[name] = dict(versions=total, ids=len(ids[name]), groups=len(families[name]),
                           completeness=percentages({x: bucket[x] for x in FULLNESS}, total),
                           permission=percentages({x: eligibility[name][x] for x in PERMISSION}, total))

    def matrix(data):
        all_questions = sum(data.values(), Counter())
        return {kind: {k: counts[k] for k in OUTCOMES} for kind, counts in
                sorted(dict(data, ALL=all_questions).items())}
    out = dict(classes=stats, forms=forms, computations=numeric, ids=aggregate_ids, multi=multi,
               latest=latest, ever=ever, map_kinds=kinds,
               blocked_ids={k:len(v) for k,v in blocked_ids.items()},
               latest_coverage=by_class, questions=matrix(qs), primary=matrix(primary),
               no_unique=blocked, no_unique_total=sum(blocked.values()), flags=flags, causes=problems,
               reasons={k: reason_counts[k] for k in ("source", "knowledge", "conflict", "identity",
                                                       "language", "code")},
               examples=examples, remainder=len(remaining), graph=load(folder / "graph-counts.json"),
               association={k: percentages({cat: v[cat] for cat in ("supported", "candidate", "none")},
                                            sum(v.values())) for k, v in match.items()})
    return out


def render(summary):
    lines = ["# Пересчёт по ведомостям", "",
        "По ключу и версии. Доли внутри строки. ID с несколькими редакциями могут входить в разные классы. "
        "Для справочников единица группировки — исходный ID. Численный выход теста может соседствовать с предикатом.",
        "", "| Класс | ID | Версии | Семейства | Полностью | Частично | Сохранение | Запрет | Учебно | Справочно | Есть численный выход |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for name, r in sorted(summary["classes"].items()):
        def display(x):
            return str(x["n"]) + " (" + str(round(x["pct"], 2)) + "%)"
        vals = [display(r["completeness"][k]) for k in FULLNESS]
        vals += [display(r["permission"][k]) for k in PERMISSION]
        lines.append("| " + " | ".join(map(str, [name, r["ids"], r["versions"], r["groups"], *vals, summary["computations"].get(name, 0)])) + " |")
    lines.extend(["", "## Идентификаторы и версии", "",
                  "| Ограничения M1 | Последние ID | Есть проблема в последней | Хотя бы в одной |",
                  "|---|---:|---:|---:|"])
    for k, v in sorted(summary["latest"].items()):
        latest = v-summary["latest_coverage"][k].get("full", 0)
        lines.append(f"| {k} | {v} | {latest} | {summary['ever'][k]} |")
    multi, ids = summary["multi"], summary["ids"]
    lines.extend(["", f"Во всём корпусе {ids['total']} ID. Остаток по последним версиям {ids['last']}, "
                  f"по любой версии {ids['ever']}. Многоверсионных ID {multi['ids']}, у них {multi['versions']} "
                  f"редакций. Сменили статус {multi['status_changed']}.",
                  "", "## Связь с 4.4.1 по последней версии", "",
                  "| M1 | Применимость или контекст | Только кандидаты | Нет основания |",
                  "|---|---:|---:|---:|"])
    for name, stats in sorted(summary["association"].items()):
        lines.append("| " + " | ".join([name] + [display(stats[k]) for k in ("supported", "candidate", "none")]) + " |")
    lines.extend(["", "## Форма представления", "",
                  "| Главная форма | Версии |", "|---|---:|"])
    for name, count in sorted(summary["forms"].items()):
        lines.append(f"| {name} | {count} |")
    lines.extend(["", "## Состав G", "", "| Сорт | Элементы |", "|---|---:|"])
    for key, value in sorted(summary["graph"]["sorts"].items()):
        lines.append(f"| {key} | {value} |")
    lines.extend(["", f"Всего {summary['graph']['total']} элементов и {summary['graph']['roles']} вхождений в роли.",
                  "", "В матрицах вопросов последняя колонка исключает неприменимые запросы. "
                  "Формула со свободными параметрами не задаёт единственного фактического значения."])
    for layer, title in (("primary", "Основной вопрос"), ("questions", "Все вопросы")):
        lines.extend(["", "## " + title, "", "| Тип | Один | Формула | Варианты | Нет данных | Конфликт | Нет кода | Неприменимо | Без одного ответа |",
                      "|---|---:|---:|---:|---:|---:|---:|---:|---:|"])
        for name, row in sorted(summary[layer].items()):
            n = sum(row.values()) - row["na"]
            value = display(percentages({"n": n - row["unique"]}, n)["n"])
            lines.append("| " + " | ".join([QUESTIONS.get(name, name), *[str(row[k]) for k in OUTCOMES], value]) + " |")
    lines.extend(["", "## Остаток по основной причине", "",
                  "| Причина | Версий | Примеры | Блокирует | Потеря | Проверка |", "|---|---:|---|---|---|---|"])
    for name, count in sorted(summary["causes"].items(), key=lambda p: (-p[1], p[0])):
        lines.append("| " + " | ".join([name, str(count), ", ".join(summary["examples"][name]),
                                        *REASONS[name][1:]]) + " |")
    lines.extend(["", "## Группы причин", "", "| Группа | Версий |", "|---|---:|"])
    for name, n in sorted(summary["reasons"].items()):
        lines.append(f"| {name} | {n} |")
    lines.extend(["", "## Дополнительные признаки", "",
                  "Признаки могут пересекаться, их частоты не складываются.", "",
                  "| Признак | Версий |", "|---|---:|"])
    for name, n in sorted(summary["flags"].items()):
        lines.append(f"| {name} | {n} |")
    return "\n".join(lines) + "\n"
