# Проверка публикации X-007 и дополнительные опыты с D

27 декабря 2026 года · [Выводы ревью R-008](../../research/R-008.md) · [Протокол X-007](PROTOCOL.md) · [Исходная приёмка](CHECKS.md)

## Что есть в GitHub

Проверена вершина [research/unified-graph](https://github.com/DmytroOrlov/prediction/tree/research/unified-graph) на момент ревью. Все выводы привязаны к [fa13afbe7f3f5e2506e8e12e692744e1e71841db](https://github.com/DmytroOrlov/prediction/commit/fa13afbe7f3f5e2506e8e12e692744e1e71841db).

| Проверка | Результат |
|---|---|
| [Изменения от 8f627f7](https://github.com/DmytroOrlov/prediction/compare/8f627f7418f65635d4503e48ce6a684b3688dcd8...fa13afbe7f3f5e2506e8e12e692744e1e71841db) | 18 коммитов, 39 файлов. Из них 18 Markdown, 21 модуль Python в [исследовательском каталоге](../../../research/graph_unification/). В сравнении нет правок данных, M1, M2, прогнозов и принятых решений |
| Идентичность копии | Все 229 файлов. SHA дерева Git `afcbb0f18f4222b57272e677e49ed154d099deb3` совпал после локальной сборки. Обе ветки `main` и `docs/unified-graph` указывали на `8f627f7418f65635d4503e48ce6a684b3688dcd8` |
| [Протокол и генератор](https://github.com/DmytroOrlov/prediction/commit/08913235c1c4b563368047e9e51f0ce446bb502f) | Файлы `PROTOCOL.md` и `reserve.py` имеют те же Git-объекты в начале и конце исследования. Хэши архива 4.4.1 и дерева `dependencies/data` совпали с протоколом |
| [Фиксация A и D](FREEZE.md) | У `358f108` и `24ab737` одно дерево `research/graph_unification`. Все его файлы сохранились в финале. Добавлены шесть модулей с тестами и замером. В истории S6 следует после фиксации. Git не устанавливает, запускал ли кто-то генератор локально раньше |
| [Журнал](PROGRESS.md) и [последняя правка](https://github.com/DmytroOrlov/prediction/compare/91142218f45fab9bf3fe46ce9340de89e2ac0517...fa13afbe7f3f5e2506e8e12e692744e1e71841db) | В журнале указана контрольная копия `9114221`. Следующий коммит `fa13afb` меняет только журнал. При ревью проверки выполнены на конечной версии |
| Содержимое | На месте [формулы, схема Mermaid и матрица](ARCHITECTURE.md), [источники](METHODS.md), [сопоставление вариантов](TRIALS.md), [инвентаризация](INVENTORY.md), [границы](CHECKS.md), [S6](TRANSFER.md), код и тесты |
| Архив результатов | Отдельный архив на 5,4 МБ в дереве, GitHub Releases и доступных артефактах Actions не найден. В дереве есть исходный ZIP каталога 4.4.1. Отдельное вложение вне GitHub по этим данным проверить нельзя. Выгрузки опыта создаются локально |

## Как повторить

Команды выполняются из корня проверенной версии с Python без флага `-O`. Для `--out` выбрать ещё не существующий каталог. Для другой версии Python нужен отдельный каталог. После получения файлов сеть для расчёта не требуется.

```sh
python tools/check.py
python -m research.graph_unification --out build/x007-review
python -m research.graph_unification.replay D build/x007-review/mixed-D.json
python -m research.graph_unification.test_transfer -v
python -m research.graph_unification.scale
```

| Проверка | Python 3.12.16 | Python 3.13.5 |
|---|---:|---:|
| Штатная `tools/check.py` | 41 + 9 + 28 | 41 + 9 + 28 |
| Исследование с `--out` | 75 | 75 |
| Различия в трёх выгрузках между версиями | 0 | 0 |

Python 3.9.6 и 3.15.3 указаны в [исходном журнале](PROGRESS.md). Повторный запуск на этих двух версиях при ревью не проводился. Получены следующие SHA-256 для независимой сверки.

| Файл | Байт | SHA-256 |
|---|---:|---|
| `mixed-D.json` | 19 984 | `287699af100f05307eaba4c4bac1d77b34b2721233e3c2f6f515e3035c61a14b` |
| `mixed-A.json` | 20 369 | `4974a05d37ccf6c76ab89d1104edbe63798e7cfb4bac3769dc6f4ccef55ba3e6` |
| `coverage.csv` | 5 759 653 | `597436d97bdf6ce3159a58004a806bfcc4300bb9f5e9f1886213596e8f574f88` |

## Пределы подтверждения по каждому сценарию

| Опыт | Повторено | Откуда берутся условия |
|---|---|---|
| S1 · ФРС | Изменение +25 б.п. при ожидании +25 или 0 даёт сюрприз 0 или 25 | Величины учебные. Отдельно проверены сигнал, противоположность и возможное следствие |
| S2 · Биллингем | Найдены общий путь, обратные связи и отсутствие подтверждения B093 на 04.11.2021 | Восстановление по сведениям, собранным позже. При знании к концу 03.11.2021 исторический срез M1 пуст |
| S3 · чипы | За 14 суток 1 320 изделий вместо 1 400, первый срыв на 11-е сутки | Снижение доступного объёма задано явно. Срок подготовки берётся отдельно от G, см. опыт ниже |
| S4 · CO₂ | В порядке исходного отчёта 70, 42, 42, 60, 54, 70. Возврат к исходному пути с начальным запасом 44 кг даёт 52 | Два разных способа получить 54 оставляют на складе 0 или 12 кг. Нужна проверка остатков, помимо суммы выпуска |
| S5 · четыре клиента | 8, 18, неизвестно, 18. При новом плане у четвёртого 27 | Дополнительный спрос задаётся явно. Для третьего неизвестно происхождение. Нет оценки денежных выгод |
| S6 · перенос | B143, PK-SBP и два потребителя. Отдельно у A и D совпали все 24 строки по пяти показателям | 6 суток × 2 потребителя × 2 приоритета. Это один синтетический опыт с двумя порядками выдачи. Исторический пример устанавливает общее разрешение, объёмы из него не следуют |

Изолированный [повтор](../../../research/graph_unification/replay.py) читает фрагмент из 43 записей. Кроме G у него есть исполняемый код. После загрузки перекрыто внешнее чтение. Внутри программы `ex.strike()` указывает место, дни и нулевой предел выдачи. `ex.switch` подменяет источник в копии. Внешней карты поставщиков нет. Это подтверждает повторное использование одного факта. Автоматический выбор места и тяжести сбоя по новости не проверялся.

При [замере](../../../research/graph_unification/scale.py) для 10 000 клиентов смена запаса одного потребителя изменила одну историю. Смена одной квоты изменила 10 или 10 000 историй в зависимости от группы. На машине ревью при общей квоте для всех медианы трёх вызовов составили около 613 мс для полного расчёта и 522 мс для обновления. При группах по десять — 627 и 5,8 мс. В исходном замере для общей квоты обновление оказалось медленнее полного расчёта. Вывод ограничен числом затронутых клиентов и совпадением результатов. Даже при локальном изменении код просматривает входы и копирует словарь результатов.

## Что удалось проверить по научным ссылкам

Выборочно сверены шесть работ из [METHODS](METHODS.md). [PG-Schema](https://arxiv.org/abs/2211.10962) рассматривает типы и ограничения графов со свойствами. [Образец 1 W3C](https://www.w3.org/TR/swbp-n-aryRelations/) описывает способ сделать отношение с несколькими участниками самостоятельным объектом. [PROV-DM](https://www.w3.org/TR/prov-dm/#term-revision) даёт понятие пересмотра записи. Это подходящие основания для обсуждения устройства G.

[Работа о временных графах](https://arxiv.org/abs/1503.00278) помогает различать путь в срезе и путь во времени. [Pearl](https://ftp.cs.ucla.edu/pub/stat_ser/r350.pdf#page=13) формализует вмешательство в причинную модель. [DBSP](https://arxiv.org/abs/2203.16684) рассматривает обновление производных представлений. Ни одна из этих ссылок не доказывает минимальность D, правильность конкретной причинной гипотезы или ускорение данного кода. Все первичные договоры и остальные публикации заново не проверялись.

## Дополнительные проверки ревью

Ниже приведены самостоятельные блоки для запуска из корня в Bash после `--out`. Проверки написаны после раскрытия S6 и не меняют исходный протокол. Результаты примеров с ограничениями фиксируют поведение `fa13afb`. После исправления соответствующий контрольный результат должен измениться.

### Прямое сравнение с таблицами

После сохранения и чтения D сверяем ID и выбранные поля узлов, роли и концы связей, адреса целей модификаторов, запрет исполнения, все поля объектов M1 и набор версий фактов по ID, статусу, периоду, участникам и свидетельствам. Дата регистрации дополнительно проверяется в [штатной проверке границ опыта](../../../research/graph_unification/test_boundaries.py). Ниже нет требования сохранять каждую исходную колонку. Ожидаемые числа — 15 136, 15 437, 156, 172, 32 227, 32 214, затем 99 и 115.

```sh
python - <<'PY'
import csv
from collections import Counter
import json
from pathlib import Path
from research.graph_unification.incidence import Compact
from research.graph_unification.model import View
from research.graph_unification.test_trials import source

_, rows = source()
records = tuple(Compact.load(Compact(rows).dump()).records())
v = View(records, None)
def table(name):
    with Path("graph/data", name+".csv").open(encoding="utf-8-sig", newline="") as src:
        return list(csv.DictReader(src))

nodes, links = table("nodes"), table("edges")
assert {p["Event_ID"] for p in nodes} == {f.uid for f in records if f.p.get("role")=="concept"}
for row in nodes:
    r = v.rows[row["Event_ID"]]
    assert (r.p["label"], r.p["direction"], r.p["opposite"]) == (
        row["Событие / триггер"], row["Direction"], row["Opposite_ID"])
roles = {"CAUSAL_CANDIDATE": "cause", "PREDICTOR": "signal",
         "EDGE_MODIFIER": "modify", "FEEDBACK_CANDIDATE": "feedback",
         "CONSISTENCY_CONSTRAINT": "conflict"}
assert {a["Link_ID"] for a in links} == {f.uid for f in records if f.op in roles.values()}
for a in links:
    link = v.rows[a["Link_ID"]]
    assert link.op == roles[a["Relation_Class"]]
    assert link.p["policy"] == "BLOCK_PENDING_TEST" and link.p["status"]=="HYPOTHESIS_ONLY"
    ports = link.ports
    if link.op == "modify":
        target = ports["target"]
        assert target == a["Target_Link_ID"] and "y" not in ports
        pair = (ports["state"], v.rows[target].ports["y"])
    elif link.op == "conflict":
        pair = (ports["left"], ports["right"])
    else:
        pair = (ports["x"], ports["y"])
    assert pair == (a["From_Event_ID"],a["To_Event_ID"])
batches = [json.loads(p.read_text(encoding="utf-8"))
           for p in sorted(Path("dependencies/data/batches").glob("*.json"))]
objects = {k: obj for b in batches for k, obj in b["objects"].items()}
for k, obj in objects.items():
    assert all(v.rows[k].p[n] == val for n, val in obj.items())
source_facts = [f for b in batches for f in b["records"]]
def key(uid, props, users, point):
    return (uid, props["status"], props["since"], props["until"], tuple(sorted(users)), point,
            tuple(sorted(props["evidence"].items())))
original = Counter(key(f["id"],f,f.get("consumers",[]),f.get("source")) for f in source_facts)
imported = Counter(key(f.uid, {**f.p,"evidence":{k[4:]:v for k, v in f.p["evidence"].items()}},
                       f.ports.get("user",[]), f.ports.get("input"))
                   for f in records if f.op in ("needs","open"))
assert imported == original
print(len(nodes),len(links),len(objects),len(source_facts),len(records),len(v.rows))
print("Подтверждённые версии и указания",sum(f["status"]=="confirmed" for f in source_facts),
      sum(len(f["consumers"]) for f in source_facts if f["status"]=="confirmed"))
PY
```

### Срок решения по чипам

[Исходный тест](https://github.com/DmytroOrlov/prediction/blob/fa13afbe7f3f5e2506e8e12e692744e1e71841db/research/graph_unification/test_trials.py#L182) вычитает срок переключения из номера дня первого срыва. [Построение заказа](https://github.com/DmytroOrlov/prediction/blob/fa13afbe7f3f5e2506e8e12e692744e1e71841db/research/graph_unification/examples.py#L117) задаёт нулевой лаг перевозки. Повторяем одну и ту же ситуацию без резервной поставки на горизонте. Меняем только длительность подготовки. Ожидаются строки `S3 4 1320 11 7` и `S3 6 1320 11 5`. Оба G совпадают, по 16 368 байт. Правила динамики допускают внешние параметры. Для воспроизведения клиентского решения этот параметр нужно сохранить с указанием версии.

```sh
python - <<'PY'
from collections import Counter
import json
from pathlib import Path
from research.graph_unification import examples as ex
from research.graph_unification.incidence import Compact
from research.graph_unification.model import View, SIGNATURES
from research.graph_unification.dynamics import Experiment
from research.graph_unification.test_trials import source

_, rows = source()
model = Compact(rows)
v = View(model.records(), ex.ON)
print(len({r.uid for r in rows}), len(rows), len(SIGNATURES), Counter(r.op for r in rows))
print("imports", len(v.by_op["value"]), len(Experiment(v).jobs))
print("pairs", sum(len(r.ports["user"]) for r in View(model.records(), None).by_op["needs"]))
data = json.loads(Path("dependencies/synthetic/r003.json").read_text(encoding="utf-8"))
graphs = []
for lag in [4, 6]:
    data["scenario"]["delay"] = lag
    facts, effect = ex.electronics(v, data)
    graphs.append(Compact(facts+[effect]).dump())
    run = Experiment(View(Compact.load(graphs[-1]).records(), ex.ON)).run(
        14, {"stock/LINE": 200}, starts={"T-LINE-C": 15})
    first = next(t for t, d in enumerate(run.rows["stock/LINE"], 1) if d.unmet)
    print("S3", lag, run.total("stock/LINE"), first, first-lag)
assert graphs[0] == graphs[1]
print("same G", len(graphs[0].encode("utf-8")))
PY
```

### Реакция S4 на ошибку, новую квоту и правку после подготовки

Каждая строка выводит название случая, присутствие `stop`, число общих адресов, найденный источник резерва и итог выпуска. Основные участки — [замыкание среза](https://github.com/DmytroOrlov/prediction/blob/fa13afbe7f3f5e2506e8e12e692744e1e71841db/research/graph_unification/model.py#L132-L183), [остановка поиска на квоте](https://github.com/DmytroOrlov/prediction/blob/fa13afbe7f3f5e2506e8e12e692744e1e71841db/research/graph_unification/dynamics.py#L35-L44), [повторное использование результата](https://github.com/DmytroOrlov/prediction/blob/fa13afbe7f3f5e2506e8e12e692744e1e71841db/research/graph_unification/dynamics.py#L179-L213).

| Вход | Фактический результат |
|---|---|
| Обычная работа или два сообщения без воздействия | 70 в обоих случаях |
| Указано воздействие на CF-CO2 | 42, при независимом B093 — 60 |
| Неверный ID площадки либо эпизода | В срезе нет `stop`, выпуск 70. Сообщения об ошибке нет |
| Добавлена местная квота у AL-UK | Общих адресов по-прежнему 3. Для резерва выбрана AL-UK, выпуск 60 |
| Подмена владельца либо единицы результата | Обе записи приняты, получено 42. Корректность предметного соответствия не установлена |
| B093 не покрывает дату среза либо покрывает всю неделю | В первом случае `None`. Во втором 42, как при подтверждении одного первого дня |
| Прямая правка словаря параметров после подготовки | До изменения 70, с повторным использованием результата 70, заново 12. Это намеренный выход за обычный порядок редактирования |

```sh
python - <<'PY'
from dataclasses import replace
from pathlib import Path
from research.graph_unification import examples as ex
from research.graph_unification.incidence import Compact
from research.graph_unification.model import View
from research.graph_unification.dynamics import Experiment

base = list(Compact.load(Path("build/x007-review/mixed-D.json").read_text(encoding="utf-8")).records())
s = "stock/drink"
strike = base + ex.strike()

def view(rows):
    return View(Compact(rows).records(), ex.ON)

def run(engine, stock=24, **kw):
    return engine.run(7, {s: stock}, starts={"reserve": 2}, **kw)

def port(rows, uid, **changes):
    return [replace(x, ports={**x.ports, **changes}) if x.uid == uid else x for x in rows]

for name, data in (
    ("base", base), ("two-reports", [r for r in strike if r.uid != "stop"]),
    ("stop", strike), ("B093", ex.switch(strike, "B093", "outside")),
    ("stop-typo", port(strike, "stop", on="CF-COX")),
    ("stop-missing-episode", port(strike, "stop", event="oops")),
    ("AL-quota", strike + [ex.pool("AL-UK", 12, "кг")]),
    ("out-owner", port(strike, "out/drink", owner="NIP-RES")),
    ("out-unit", ex.revise(strike, "out/drink", unit="кг")),
    ("out-of-period", ex.revise(strike, "B093", until="2021-11-03", since="2021-11-01")),
    ("same-period", ex.revise(strike, "B093", until="2022-01-03")),
):
    g = view(data)
    sim = Experiment(g)
    print(name, "stop" in g.rows, len(g.common("NIP-UK", "NIP-RES")),
          sim.supplier["reserve"], run(sim).total(s))

g = view(base)
sim = Experiment(g)
before = run(sim)
g.rows["limit/CF-CO2"].p["quota"] = 4
print("quota change", before.total(s), run(sim, previous=before).total(s), run(sim).total(s))
PY
```

### Сетка из 18 432 вариантов отгрузки

Проверяем D с двумя вариантами происхождения резерва, тремя сроками доставки, двумя пределами прямой заявки, всеми 128 календарями остановки на семь суток, тремя стартовыми запасами и четырьмя днями подключения резерва. При открытом источнике свободно 20 кг после брони. Внешний резерв может добавить не более 12 кг в пределах суточной потребности 20 кг. У прямой заявки первый приоритет, доставка за сутки.

Эталон для выпуска не вызывает суточную функцию баланса. Пусть $R_i$ — суммарное поступление по датам доставки к концу дня $i$, $S$ — начальный запас. К концу любого дня $i$ нельзя произвести больше $\lfloor(S+R_i)/2\rfloor$ партий. В оставшиеся до $t$ дни можно добавить не более $10(t-i)$. Берём самую тесную из этих границ и общего плана.

$$
Y_0=0,\qquad
Y_t=\min\left(10t,\min_{1\le i\le t}\left[\left\lfloor\frac{S+R_i}{2}\right\rfloor+10(t-i)\right]\right).
$$

При немедленном выполнении доступного спроса граница достижима. Если дефицитов не было, достигается план. Иначе после последнего неполного дня остался запас меньше нормы одной партии, а далее каждый день выпущено по 10. Это даёт равенство с соответствующей границей. Суточный выпуск равен $Y_t-Y_{t-1}$. Склад равен $S+R_t-2Y_t$, груз в пути равен разности накопленных отправок и поступлений.

Итог — `18432 129024`. Во всех сравнениях совпали отправки по каждому заказу, поступление, выпуск, склад и суммарный груз в пути. Результат ограничен одним складом и указанной политикой. Семь отдельных воздействий позволяют перебрать все сочетания закрытых и открытых дней. Корректность происхождения ресурса этой формулой не проверяется.

```sh
python - <<'PY'
from itertools import product
from pathlib import Path
from research.graph_unification import examples as ex
from research.graph_unification.incidence import Compact
from research.graph_unification.model import View
from research.graph_unification.dynamics import Experiment

base = list(Compact.load(Path("build/x007-review/mixed-D.json").read_text(encoding="utf-8")).records())
s = "stock/drink"

def view(rows):
    return View(Compact(rows).records(), ex.ON)

N = 0
for independent, lag, cap in product([False, True], [1, 2, 3], [12, 20]):
    rows = ex.switch(base, "B093", "outside") if independent else base
    rows = ex.revise(ex.revise(rows, "direct", request=cap), "reserve", delay=lag)
    for i in range(7):
        a = "halt" + str(i)
        rows.extend(ex.episode(a, "E0581", i+1, i+2))
        rows.append(ex.effect("e"+str(i), a, "CF-CO2", 0))
    engine = Experiment(view(rows))
    for mask, initial, start in product(range(128), [0, 24, 44], [1, 2, 3, 5]):
        q = [0 if mask & (1 << i) else 20 for i in range(7)]
        limits = {"e"+str(i): 24 if q[i] else 0 for i in range(7)}
        result = engine.run(7, {s: initial}, starts={"reserve": start}, limits=limits)
        d = [min(cap, x) for x in q]
        b = [0 if t < start else min(12, (20 if independent else q[t-1])-d[t-1])
             for t in range(1,8)]
        r = [sum(d[:max(0,t-1)])+sum(b[:max(0,t-lag)]) for t in range(8)]
        y = [min([10*t]+[(initial+r[i])//2+10*(t-i) for i in range(1,t+1)]) for t in range(8)]
        for t, row in enumerate(result.rows[s], 1):
            sent = sum(d[:t])+sum(b[:t])
            actual = (row.sent, row.received, row.output, row.closing, row.transit)
            expect = ({"direct": d[t-1], "reserve": b[t-1]}, r[t]-r[t-1],
                      y[t]-y[t-1], initial+r[t]-2*y[t], sent-r[t])
            assert actual == expect, (independent, lag, cap, mask, initial, start, t, actual, expect)
        N += 1
print(N, N*7)
PY
```
