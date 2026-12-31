"""Materialize read-only review pages from the two published gzip files. Python 3.9+."""
import argparse
from collections import Counter, defaultdict
import gzip
import hashlib
import json
from pathlib import Path


def checked(folder, name, sha):
    raw = gzip.decompress((folder / name).read_bytes())
    if hashlib.sha256(raw).hexdigest() != sha:
        raise ValueError(name)
    return raw


def write(path, lines):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(("\n".join(lines).rstrip() + "\n").encode())


def table_counts(values):
    return ", ".join(f"{n} × {k}" for k, n in Counter(values).most_common())


def catalogue(lines, root, examples):
    groups = defaultdict(list)
    totals = Counter()
    by_id = {}
    for line in lines:
        r = json.loads(line)
        if r["key"] in by_id:
            raise ValueError(r["key"])
        by_id[r["key"]] = line
        groups[r["reason"], r["cause"]].append(r)
        totals[r["reason"]] += 1
    if totals != dict(source=2466, knowledge=962, code=773, identity=73):
        raise ValueError(totals)
    index = ["# Все 4 274 версии смыслового остатка", "",
             "У 4 261 ID есть хотя бы одна неполная версия. Учитывается одна основная причина на версию. "
             "В файлах JSONL сохранены байты каждой строки exceptions.jsonl.gz, включая ключи, правила, ответы, "
             "адреса, основания, свободные параметры и ограничения. Отсортировав все строки по key, "
             "получаем исходную распакованную ведомость.", "",
             "Частично выражены 3 853 версии. У 421 сохранены текст и происхождение без проверяемого "
             "предиката наступления. Для 385 это PRIMARY_EVENT, для 36 RARE_SCENARIO. "
             "Семейства могут встречаться в нескольких строках. У каждого примера файл содержит "
             "все версии данного ID. Оценивайте именно версию из JSONL.", "",
             "Первый пример в каждой строке взят по наиболее частому сочетанию класса, вердикта и правила. "
             "Второй выбран по числу признаков, входов и адресов. Это ориентиры для чтения, "
             "не независимая выборка. Для других типов и вердиктов см. ссылки внутри категории.", "",
             "[Методика](../PROTOCOL.md) · [Таблицы](../TABLES.md) · [Все примеры](../examples/README.md)", ""]
    for reason, title in [("source", "Неоднозначность источника"), ("knowledge", "Нужны дополнительные знания"),
                          ("code", "Нет реализации условия"), ("identity", "Нет подтверждённых участников")]:
        index.extend([f"## {title} · {totals[reason]}", "",
                      "| Категория | Версий | Семейств | Частично | Сохранено | Классы | Примеры |",
                      "|---|---:|---:|---:|---:|---|---|"])
        for cat, cause in sorted(groups):
            if cat != reason:
                continue
            rows = groups[cat, cause]
            freq = Counter((r["category"], r["complete"], r["rule"]) for r in rows)
            typical = max(rows, key=lambda x: freq[x["category"], x["complete"], x["rule"]])
            def complex_case(r):
                return len(r["flags"]), sum(map(len, r["free"].values())), len(r["addresses"])
            other = max((x for x in rows if x["id"] != typical["id"]), key=complex_case, default=typical)
            picks = [typical, other]
            covered = {(r["category"], r["complete"]) for r in picks}
            for r in rows:
                pair = r["category"], r["complete"]
                if pair not in covered:
                    picks.append(r)
                    covered.add(pair)
            for x in picks:
                examples[x["id"]].add(cause)
            partial = sum(x["complete"] == "partial" for x in rows)
            links = ", ".join("[{0}](../examples/{0}.json)".format(r["id"]) for r in picks[:2])
            index.append(f"| [{cause}]({cause}/README.md) | {len(rows)} | {len({x['family'] for x in rows})} "
                         f"| {partial} | {len(rows)-partial} | {table_counts(x['category'] for x in rows)} | {links} |")
            r = rows[0]
            contents = [f"# {cause} · {len(rows)} версий", "", "[Все категории](../README.md)", "",
                        f"**{r['lost']}.** Блокируемый вопрос в ведомости — {r['blocks']}. "
                        f"Как перепроверить — {r['retest']}.", "",
                        "## Реальные записи", ""]
            for x in picks:
                contents.append("- [{0}](../../examples/{0}.json) · {1} · {2} · {3} · {4}".format(
                    x["id"], x["category"], x["complete"], x["rule"], " ".join(x["detail"].split())))
            contents.extend(["", "## Полные записи по семействам", "",
                             "Каждый файл содержит один класс и один итог. В пределах файла порядок по семейству и ключу. "
                             "У крупных семейств строки могут продолжаться в следующем файле. ID семейств указаны с частотами.", "",
                             "| Файл | Класс | Статус | Версий | Семейства |", "|---|---|---|---:|---|"])
            batches = []
            for x in sorted(rows, key=lambda v: (v["category"], v["complete"], v["family"], v["key"])):
                key = x["category"], x["complete"]
                line = by_id[x["key"]]
                if not batches or batches[-1][0] != key or len(batches[-1][1])+len(line) > 80000:
                    batches.append((key, bytearray(), []))
                batches[-1][1].extend(line)
                batches[-1][2].append(x["family"])
            folder = root / cause
            folder.mkdir(parents=True, exist_ok=True)
            for j, ((kind, status), data, families) in enumerate(batches, 1):
                file = f"{j:03}.jsonl"
                (folder / file).write_bytes(data)
                contents.append(f"| [{file}]({file}) | {kind} | {status} | {len(families)} | {table_counts(families)} |")
            write(folder / "README.md", contents)
        index.append("")
    index.extend(["## Что требует архитектурного ревью", "",
                  "Ведомость не содержит установленного конфликта или доказанного пробела языка. "
                  "Для такого вывода нужны два допустимых случая с разными правильными ответами, которые "
                  "не различаются после всех проверенных композиций. У E6224 исходной разности мало, "
                  "а bind с типизированным порогом различает случаи. У B093 право не создаёт физического запаса. "
                  "У E0651 условия проверяются по отдельности, источник не задаёт способ их объединения. "
                  "Неизвестный вход и отсутствие написанного правила сами по себе не опровергают R/X/M. "
                  "Для проверки этой границы см. [сигнатуры и контрпримеры](../LANGUAGE.md), "
                  "[вердикты](../../../../research/transfer/grades.py) и [отложенные вопросы](../EXPECTATIONS.md)."])
    write(root / "README.md", index)
    back = [line for p in root.glob("*/*.jsonl") for line in p.read_bytes().splitlines(True)]
    if sorted(back, key=lambda line: json.loads(line)["key"]) != lines:
        raise ValueError("exception records differ")


def extracts(facts, path, examples):
    for group, ids in [
        ("ставка и ожидания", "E0001"), ("чипы, запас, выпуск и модификатор", "E0651 E6224 E2270 E2271 E2272 E2273 L01302 L07208"),
        ("общий источник и право на долю", "B090 B093"), ("смена статуса", "B123"),
        ("разрешение", "B143"), ("Панамский канал", "E0527 B007 B008 B009"),
        ("две редакции одного периода", "E12364"), ("условие и альтернатива", "B135 B136 E15066"),
        ("отложенные регрессии", "E0976 E0361 E4023 E4771 B023 N003 B035 B117")]:
        for uid in ids.split():
            examples[uid].add(group)
    include = defaultdict(set)
    totals, roles = Counter(), defaultdict(Counter)
    targets = defaultdict(set)
    for k, r in facts.items():
        space, suffix = k.split("/", 1)
        op = r["op"]
        totals[space, op] += 1
        for role, refs in r["roles"].items():
            roles[space, op, role][len(refs)] += 1
            targets[space, op, role].update(x.split("/")[0] for x in refs)
        if space in ("E", "B", "L"):
            uid = suffix.split("@")[0]
            if uid in examples:
                include[uid].add(k)
    roots = {k: uid for uid, keys in include.items() for k in keys}
    for k, r in facts.items():
        if r["op"] in ("bind", "match", "template"):
            for name in ("subject", "case", "concept", "definition"):
                for target in r["roles"].get(name, []):
                    if target in roots:
                        include[roots[target]].add(k)
        if k in roots:
            include[roots[k]].update(r["roles"].get("evidence", []))
    text = ["# Извлечения из G", "",
            "Каждый файл — подмножество facts с исходными адресами и неизменёнными значениями. "
            "Показаны все версии выбранного ключа, прямые основания, шаблоны, собственные привязки и сопоставления. "
            "Остальные ссылки ведут в полный G. Это фрагменты, в них нет замыкания по всем ролям.", "",
            "Смотрите raw для оригинала, p для свойств и статуса, roles для ссылок. У bind поля in, out и parts "
            "показывают входы, дерево выражения и связь с шаблоном. Параметр ?owner свободен. У B123 сопоставьте "
            "known с since и until. Порядок обхода L07208 задан ролью target. У E0527 связь с B007 видна по match. "
            "Сценарные значения отдельно в [учебных расчётах](https://github.com/DmytroOrlov/prediction/blob/research/x008-artifacts/files/runs.json).",
            "", "[Все роли](../ROLES.md) · [Каталог исключений](../exceptions/README.md) · [Отчёт](../../../research/R-009.md)",
            "", "| ID | Что проверить | Элементов |", "|---|---|---:|"]
    for uid, tags in sorted(examples.items()):
        selected = {k:facts[k] for k in sorted(include[uid])}
        file = path / (uid+".json")
        write(file, [json.dumps(selected, ensure_ascii=False, indent=2)])
        if not selected or json.loads(file.read_bytes()) != selected:
            raise ValueError(uid)
        text.append(f"| [{uid}]({uid}.json) | {', '.join(sorted(tags))} | {len(selected)} |")
    write(path/"README.md", text)
    lines = ["# Сигнатуры и роли сохранённого G", "",
             "[Матрица 18 базовых сигнатур](../unification/ARCHITECTURE.md#8-матрица-допустимости-d) · "
             "[Три уточнения и 19 операций](LANGUAGE.md) · [Проверка типов и кратности](../../../research/transfer/reader.py)",
             "", "Ниже все сочетания пространства, операции и роли в файле. Кратность наблюдаемая, включая ноль "
             "при отсутствии роли хотя бы в одной записи. Нормативные ограничения задают матрица и проверка типов. "
             "X здесь обозначает пространство шаблонов. Заказы, значения и эпизоды учебной подстановки в счётчик не входят.", "",
             "| Пространство | Операция | Записей | Роль | Цель | Кратность | Ссылок |",
             "|---|---|---:|---|---|---|---:|"]
    total = 0
    for (ns, op), size in sorted(totals.items()):
        for role in sorted(k[2] for k in roles if k[:2]==(ns,op)) or ["—"]:
            key = ns, op, role
            c = roles[key]
            if sum(c.values()) < size:
                c[0] = size-sum(c.values())
            n = sum(q*t for q,t in c.items())
            total += n
            lines.append(f"| {ns} | {op} | {size} | {role} | {', '.join(sorted(targets[key]))} "
                         f"| {', '.join(map(str,sorted(c)))} | {n} |")
    if len(facts)!=97910 or total != 302233:
        raise ValueError("graph counts")
    write(path.parent/"ROLES.md", lines+["",f"Всего {len(facts)} элементов и {total} вхождений в роли."])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("result", type=Path)
    parser.add_argument("output", type=Path, help="new directory")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    examples = defaultdict(set)
    catalogue(checked(args.result,"exceptions.jsonl.gz","63198b83971c0a42e1d86ac220803580bbc751396d7b1d0400cf0a72b69d11f4").splitlines(True),
              args.output/"exceptions",examples)
    graph = json.loads(checked(args.result,"G.json.gz","c2402b975b0fce97034772105d44ea5b302d74d64db1e7fd8edf9decb2eabef5"))
    extracts(graph["facts"],args.output/"examples",examples)
    print("4274 exceptions, 97910 facts, 302233 role occurrences,",len(examples),"examples")
