"""Human-readable projections of the verified results. No file here is interpreter input."""
import csv
import json

from research.transfer.reader import one
from research.transfer.storage import load
from .compile import HERE
from .transmission import inputs, observations


def value(n):
    if n is None:
        return "?"
    if type(n) is bool:
        return "да" if n else "нет"
    return str(n)


def label(item):
    source = item["source"]
    if source == "scenario":
        return "¹"
    if isinstance(source, dict):
        return "²"
    return ""


def paths(folder, net, traces, evidence):
    runs = {(t["request"]["case"], t["request"]["run"]): t for t in traces}
    specs = load(HERE / "contrasts.json")
    out = ["# Пять путей от входа к результату", "",
           "Таблицы построены из проверенных следов. В столбце входов показан опыт, "
           "последние два столбца сравнивают его с контролем. Начало и конец пути выбраны в contrasts.json. "
           "У каждого перехода проверено, что изменение предыдущего операнда способно изменить выход.", "",
           "¹ — явная подстановка сценария. ² — сообщение об учебном эпизоде или датированное уточнение. "
           "? — нет значения. Остальные входы получены от других шагов G. Для lag указан день источника. "
           "Имена рядов локальны для вопроса. Дроби точные. Все сравнения условные.", ""]
    for case in load(HERE / "checkpoints.json"):
        witness = evidence["contrasts"][case]
        trial = runs[case, witness["run"]]
        obs = observations(trial)
        days = {d["on"]: i for i, d in enumerate(trial["days"], 1)}
        control = witness["control"]
        if not isinstance(control, str):
            control = "копия G с изменением №" + str(control["mutation"] + 1)
        title = net.rows[net.questions[case]]["p"]["label"]
        result = net.rows[net.values[case][witness["effect"]]]["p"]["measure"]
        display = {"day": "сут", "MU": "ден. ед", "product": "шт", "t": "т"}.get(witness["unit"], witness["unit"])
        (initial, unit), (chosen, _) = witness["change"]
        out.extend([f"## {specs[case]['title']} · {title}", "",
                    f"Срез {witness['known']}. Контроль «{control}», опыт «{witness['run']}». "
                    f"{specs[case]['decision']} (вариант «{witness['action']}», "
                    f"{witness['lever']} {value(initial)} → {value(chosen)} {unit}). "
                    f"На день {witness['day']} показатель «{result}» после действия составляет "
                    f"{witness['action_value']} {display}. "
                    "На одних записях источников этот результат неизвестен.", "",
                    "| День | Операция и основание | Входы в опыте | Выход | Единица | Контроль | Опыт |",
                    "|---|---|---|---|---|---:|---:|"])
        for item in witness["path"]:
            key, tick = item["value"], item["day"]
            row = net.rows[key]
            x = obs[tick, key]
            author = net.producer.get(key)
            operands = []
            if author is None:
                op = "сценарий"
                if "pattern" in row["roles"]:
                    op += " · " + one(row, "pattern")
                    operands.extend(f"{k} = {value(v['n'])} {x['unit']}" for k, v in x["source"]["episodes"].items())
            else:
                step, = (s for s in trial["days"][tick-1]["steps"] if s["key"] == author)
                op = step["operator"]
                roles = net.rows[author]["roles"]
                for role in ("need", "document", "program"):
                    if role in roles:
                        op += " · " + roles[role][0].partition("@")[0]
                for port, loc in inputs(step, tick, days, obs).items():
                    part = obs[loc]
                    name = loc[1].rsplit("/", 1)[1]
                    if not port.isdigit() and name != port:
                        name = f"{port} ← {name}"
                    earlier = f" (день {loc[0]})" if loc[0] != tick else ""
                    operands.append(f"{name}{label(part)}{earlier} = {value(part['n'])} {part['unit']}")
            desc = row["p"]["measure"] + " · " + key.rsplit("/", 1)[1]
            out.append(f"| {item['on']} | {op} | {', '.join(operands) or '—'} | {desc} | {item['unit']} "
                       f"| {value(item['control'])} | {value(item['run'])} |")
        out.append("")
    (folder / "paths.md").write_bytes(("\n".join(out)).encode("utf-8"))


def tables(folder, results, source_index):
    with (folder / "runs.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(("Область", "Запрос", "Единственное изменение G", "Проверенные ответы"))
        for case, result in results.items():
            for name, values in result["runs"].items():
                writer.writerow((case, name, "", json.dumps(values, sort_keys=True, ensure_ascii=False)))
            for record in result["mutations"]:
                d = record["change"]
                edit = d["key"] + " " + ".".join(map(str, d["path"])) + f" {d['from']} → {d['to']}"
                writer.writerow((case, d["run"], edit, json.dumps(record["actual"], sort_keys=True, ensure_ascii=False)))
    with (folder / "sources.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(("Область", "Ключ", "Роль в X-009", "Сигнатура", "Статус", "Известно с", "Начало",
                         "Конец без включения", "Название или стадия", "Участники", "Основания"))
        for case, result in source_index.items():
            for key, row in result["selected"].items():
                roles = ("user", "input", "x", "y", "state", "target", "root")
                actors = [f"{role}={k}" for role in roles for k in row.get(role, [])]
                writer.writerow((case, key, " · ".join(row["use"]), row["operator"],
                                 row.get("status", ""), row["known"], row.get("since", ""), row.get("until", ""),
                                 row.get("label", row.get("stage", "")), " ".join(actors), " ".join(row["evidence"])))
