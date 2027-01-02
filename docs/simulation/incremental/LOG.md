# X-009 · журнал передачи версии

[Согласованный протокол](../../experiments/X-009.md) сохранён без изменений. Ветка `research/x009-incremental`. Здесь фиксируются результаты запусков, а не план будущего результата.

## V0 · 02.01.2027 UTC

Обе опубликованные вершины при старте — `9fc0e6acf0e1d372907314e5e3f6cfb00c3ae48b`. От опоры `e66c00a6ad5bee661a624698eaeafc97ed8112ca` отличаются только INDEX, NOW и план. Чистое дерево из `git archive 9fc0e6a`, macOS arm64, Python 3.15.3, стандартная библиотека. Каталог для каждой новой сборки создаёт build.

```sh
work=$(mktemp -d)
mkdir "$work/original"
git archive 9fc0e6a | tar -x -C "$work/original"
cd "$work/original"
python tools/check.py
python -m research.transfer build "$work/baseline"
python -m research.transfer verify "$work/baseline"
python docs/simulation/transfer/review/X008_review.py "$work/baseline" > "$work/before.json"
cmp "$work/before.json" docs/simulation/transfer/review/X008_observations.json
```

Входы — [реестр снимка и хеши](../../../research/transfer/register.json), [сценарии](../../../research/transfer/scenarios.json), знание на 26.12.2026 23:59:59 UTC, действие по датам задач. Прошли 41 + 9 + 28 общих тестов и проверки архива, индекса, ссылок и привязок. Сборка 58,76 с, verify 34,18 с. 26 файлов по манифесту, 97 910 элементов G, 302 233 ролевых вхождения, 32 214 ID, 32 227 версий. Исторические оценки full / partial / stored — 27 953 / 3 853 / 421. Канонический G `c2402b975b0fce97034772105d44ea5b302d74d64db1e7fd8edf9decb2eabef5`. Результат [всех проб](../transfer/review/X008_observations.json) совпал побайтно, SHA-256 `a9d7e0f62b1ff42a953fa7cdfefcf87b5d9fdd04d07bef4f08480e301899e903`. Расхождений с R-010 нет. В том числе совпали 203 точки S3, S4 (70/42/60/52) и 7 из 1 279 структурных путей от первичных событий.

| № R-010 | Контрпример, исходный ответ |
|---|---|
| 1 | E10197, 120/100 → нет процента, within=false |
| 2 | E5223 при пороге 10%, значения 5/10/20 → нет/нет/да при конфликте шкал |
| 3 | E9999, 10 и 15% → ошибка единицы base, ожидались п.п. |
| 4 | S3, потеря 30%, решение в день 3 при подготовке 4 → 1 340, для 1 400 поступления нужны уже с дня 4 |
| 5 | S3, внутри проверки [20%,30%] оказались 6/35 и 1/7 |
| 6 | B007, свободно 7 при лимите 6 → eligible=true |
| 7 | S5, заказ после горизонта заменил 8 и 18 на неизвестное |

Первый вход — дата 05.12.2023 и конкуренция за обычные окна. Начать с разрыва №6.

## Первая проба 1 · V0, b56d10c

`python -m research.incremental.probes.canal "$work/baseline"` из корня с [пробой](../../../research/incremental/probes/canal.py). [Ответ](../../../research/incremental/probes/01-before.json) и [вопрос до изменений](01-canal.md). Верно найдены путь, нижняя граница 1 и три исхода contrast. У slot отдельный вход free=7 даёт eligible=true при общем пределе 6, роль first не принимается. Бронь, длительность и выбор маршрута не выводятся. Следующий шаг — соединить расписание с локальной проверкой, сохранив отсутствие брони.

### 1а · после e720317

Введена проверка одной версии и одного пула в `Knowledge.apply`, без подмены исходной программы X-008. Повтор исходного slot с requested=7, остальными флагами true и free = неизвестно/0/6/7 на 05.12.2023 дал неизвестно/нет/нет/отказ. `python -m unittest research.incremental.test_contracts` — 2/2. Без free или явно заданной недоступной части даже известный предел не даёт свободные окна. Осталось передать один бюджет двум заявкам.

### 1б · V1, от 99cbde4

После проверки free добавлены выходные роли step, общий бюджет, вычисление задержки, капитала и выбора. [Разбор](01-canal.md) и [альтернативы](LANGUAGE.md). Команды приёмки из корня, `base` — проверенная сборка V0. Для каждой версии нужен новый каталог результата.

```sh
python -m research.incremental check "$work/v1" --base "$work/baseline"
python -m unittest research.incremental.test_contracts
python -m unittest discover -s research/graph_unification -t research
python -m unittest research.transfer.test_transfer
python tools/check.py
```

Успешно. Один G `043d5e4f1057433b6d1e2df63216c36fbb5ae9f3709314ed1964a17c9486935a`, 14 сценариев и 1 мутация. Чтение в изоляции с одним G и входами совпало с повтором. 4 модульных теста X-009, включая 576 комбинаций бюджета и двух запросов, 75 X-007, 9 X-008, 78 общих. Следующий вход — квалифицированная деталь и ежедневный приход.

## Первая проба 2 · V1, 1d0ce10

`python -m research.incremental.probes.chips "$work/v1/G.json.gz"` и `python -m research.incremental try "$work/v1/G.json.gz" research/incremental/cases/02-chips/scenarios.json s3 --model research/incremental/probes/02-static.json --trace`. [Разбор и ожидания](02-chips.md). Получено 80 деталей, но время не связывает остатки. Сумма 1 400 вместо 1 320. Следующий шаг — задержка между тактами, затем ограниченный резерв и перебор дат.

### 2а · после ce27919

В статической пробе заменены первая роль ready на opening, opening на lag(closing, initial, 1) и условие полного выпуска на used / norm. На тех же данных s3 дал 1 320 и день 11, day1 — 1 120 и день 1, normalized — 66/5 и день 11, twoCauses — 1 040 и день 6, line — 980. В partial по-прежнему 1 320 вместо 1 390. Следующий разрыв — резерв, его источник и срок. `python -m unittest research.incremental.test_contracts` — 6/6, в том числе запрет мгновенного цикла и неизменность префикса.

### 2б · после 1f0ccf8

Подключены документальная норма, два права на поставку, задержка отгрузки, проверка допуска и перебор резервных дат той же траекторией. `python -m research.incremental check "$work/v2a" --base "$work/baseline"` — 14 + 26 сценариев, обе мутации и изоляция прошли. partial дал 1 390. При потере 30% срок готовности 3, решение для полного плана 0, остаётся потеря 20. Следующий шаг — проверить интервалы, сроки поступлений и отсутствие обратного действия будущего заказа.

### 2в · V2, от ae0005b

Приёмка командами V1 с каталогом v2. Канонический G `bfb84fe0ba1812bba050b3a3da0664ce0ffe1f64a9d837560457f6f2944881a6`. Панама 14, чипы 26, по одной мутации, изоляция и повтор совпали. Отдельно сверены 280 известных суточных балансов в следах. Аудит R-010 №4–7, включая 203 аналитических точки и 7 интервалов, прошёл. Модульные 6, X-007 75, X-008 9, общие 78. Следующий вход — две шахты и общий терминал в Перу.

## Первая проба 3 · V2, a37fab2

`python -m research.incremental try "$work/v2/G.json.gz" research/incremental/cases/03-peru/scenarios.json unknownPriority --model research/incremental/cases/03-peru/model.json`. [Ответ](../../../research/incremental/probes/03-before.json). В первом варианте графа получены 21/22. При квоте 70 и неустановленном приоритете неизвестность частей стёрла известную сумму. Следующий шаг — проверить композицию уже имеющихся операций на тех же данных.

### V3 · после a29b741

Повтор на G версии V2 через try восстановил 70 общего вывоза, 30 остатка и две неизвестные доли. Соединены прежние sum, minimum, difference и lag. `git diff --exit-code a37fab2 -- research/incremental/{network,runtime,compile,operations,contracts,planning}.py` пуст. Сравнены 98 072 старые строки без изменений, добавлено 105. [Перу](03-peru.md). Приёмка командами V1 с каталогом v3. G `480ef1c3a6672ad7b95a6c25bb84ed0e941f4f1dd6e253ddb3367c609113f32f`, сценарии 14 + 26 + 24, три мутации, 216 вариантов независимой сверки порта. В сохранённых траекториях проверены 7 + 280 + 20 определённых суточных балансов. Прошли 6 модульных, 75 X-007, 9 X-008, 78 общих. Следующий вход — Кауб и загрузка судна.

## Первая проба 4 · V3, a281d70

`python -m research.incremental try "$work/v3/G.json.gz" research/incremental/cases/04-rhine/scenarios.json futureFleet --model research/incremental/cases/04-rhine/model.json`. [Рейн](04-rhine.md). Совпало 18/20. Возвращены 800 т нового судна в историческом составе и 800 т вне единственной точки. Следующий шаг — проверка условия измерения и времени доступности самого участника.
