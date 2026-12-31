# X-008 · Как проверить перенос по одному G

[Итоговый отчёт R-009](../../research/R-009.md) · [Карточка X-008](../../experiments/X-008.md) · [Выпуск](https://github.com/DmytroOrlov/prediction/releases/tag/research-x008) · [G.json.gz](https://github.com/DmytroOrlov/prediction/releases/download/research-x008/G.json.gz) · [X008.zip](https://github.com/DmytroOrlov/prediction/releases/download/research-x008/X008.zip) · [Размеры и SHA-256](ARTIFACTS.md)

Ветка сохраняет [18 исследовательских коммитов](https://github.com/DmytroOrlov/prediction/compare/41677f818079ea85bde93cdf0ab1d7d26730dacb...f77f1f274e07bddbfd85222f14dd89fa988fd1f7). Тег фиксирует завершённый опыт. Последующие коммиты добавляют материалы для чтения. Решение [D-004](../../decisions/D-004.md) закрепляет один граф. Вариант D остаётся гипотезой.

## Маршрут ревью без архива

| Вопрос | Где проверить |
|---|---|
| Что считали успехом до выбора правил? | [Протокол и выбор семейств](PROTOCOL.md), [журнал](LOG.md), [ожидания до раскрытия](EXPECTATIONS.md) и [результаты по ID](https://github.com/DmytroOrlov/prediction/blob/research/x008-artifacts/files/holdout.csv) |
| Что изменилось в D? | [Математическая модель и 18 сигнатур](../unification/ARCHITECTURE.md), [template, bind, match и операции](LANGUAGE.md), [все роли и кратности в G](ROLES.md), [сравнение вариантов](COSTS.md). Шесть сравнений разобраны в [R-009](../../research/R-009.md#как-проверяли-улучшения). |
| Что получилось по классам? | [Таблицы](TABLES.md), [критерии оценивания](../../../research/transfer/grades.py), [счётчики](../../../research/transfer/ledger.py), [полный каталог исключений](exceptions/README.md) |
| Где находятся правила? | [Импорт](../../../research/transfer/importer.py), [определения](../../../research/transfer/definitions.py), [детекторы](../../../research/transfer/refine.py), [декомпозиция](../../../research/transfer/components.py), [роли](../../../research/transfer/relations.py), [условия](../../../research/transfer/conditions.py), [словарь условий](../../../research/transfer/conditions.jsonl), [сопоставления](../../../research/transfer/matching.py), [типизация](../../../research/transfer/algebra.py) |
| Что хранится на самом деле? | [59 извлечений из facts](examples/README.md), [чтение и время знания](../../../research/transfer/reader.py), [файлы всех слоёв](https://github.com/DmytroOrlov/prediction/blob/research/x008-artifacts/files/layers.csv) |
| Чем проверяли? | [Внешняя сверка](../../../research/transfer/oracle.py), [изоляция](../../../research/transfer/isolated.py), [граничные случаи](../../../research/transfer/probes.py), [сводка проверок](https://github.com/DmytroOrlov/prediction/blob/research/x008-artifacts/files/checks.json), [тесты](../../../research/transfer/test_transfer.py) |

100% исходных ID и версий сверены после записи. Полнота по вопросам опыта составляет 86,74% (27 953 из 32 227). Это доля символически представленных ответов по протоколу. Готовность к прогнозу не измерялась. Есть 11 788 шаблонов X, подтверждённых конкретных X нет. У всех 15 437 старых L сохранены запреты автоматического применения. Отложенная проверка 13 представителей дала 7 совпадений и 6 частичных ответов. Экстраполировать эти доли на весь корпус нельзя.

## Проверяемые переходы

[Входы](../../../research/transfer/scenarios.json) · [Расчёт](../../../research/transfer/dynamics.py) · [Числовые траектории runs.json](https://github.com/DmytroOrlov/prediction/blob/research/x008-artifacts/files/runs.json). Все численные подстановки учебные.

- **M1.** В [B123](examples/B123.json) на дату действия 23.02.2022 меняется знание. 26.12.2026 в 02:24:49 UTC есть подтверждение, в 11:48:00 UTC уже кандидат. Открытая версия не даёт пути. Сначала выбирается последняя известная версия, затем проверяется полуинтервал действия. Сверено 3 640 срезов и 52 873 обхода.
- **S3.** [E6224](examples/E6224.json) и [E2271](examples/E2271.json) участвуют в расчёте. [L07208](examples/L07208.json) адресует [L01302](examples/L01302.json). Повторный учёт запаса исключён. В runs.json сравните S3, trace и inverse. При поступлении 80% день первого срыва 11 ограничивает запас интервалом [2, 2,2) дня. Запасы 2 и 2,1 дают выпуски 1 320 и 1 330 за 14 дней. [Границы и неоднозначность](../../research/R-009.md#готовность-представления-g-к-будущей-оценке-неизвестных-параметров).
- **S4.** [B090](examples/B090.json) и [B093](examples/B093.json) ведут к общему источнику на 03.11.2021. На следующий день действие B093 не подтверждено. В расчёте с явно зафиксированным срезом получены 70 партий в норме, 42 при остановке, 60 с независимым источником и 52 с увеличенным запасом. Право на долю при остановке оставляет 42.
- **Панамский канал.** [E0527](examples/E0527.json) связан с [B007](examples/B007.json). В mixed сверяются также [B008](examples/B008.json) и [B009](examples/B009.json). При спросе 7 и лимите 6 нижняя граница неудовлетворённого спроса равна 1. При замене лимита на 7 она равна 0. Бронь конкретного рейса неизвестна.

## Воспроизведение

Python 3.9+ из корня ветки, без сети. Путь сборки должен быть новым.

```sh
python -m research.transfer build build/X008
python -m research.transfer verify build/X008
python -m research.transfer query build/X008 E6224 --brief
python -m research.transfer run build/X008
python docs/simulation/transfer/export_review.py build/X008 build/review
```

[Инструкция по проверке и пересчёту](READBACK.md). Последняя команда [извлекает материалы ревью](export_review.py) без повторной классификации. Достаточно также положить два скачанных файла G.json.gz и exceptions.jsonl.gz в первый каталог. Сравните examples, exceptions и ROLES.md из нового каталога с одноимёнными материалами здесь. Для проверки ведомости восстановите исходный порядок JSONL по полю key. Сам экспортёр уже проверяет равенство строк и SHA-256 распакованных входов.

## Что остаётся проверить независимо

1. Где формально корректная подстановка теряет различие в исходном контексте, особенно у составных определений и условий DOWNSTREAM?
2. Достаточны ли параметры для совместного использования шаблона без отождествления разных наблюдений? Какие дополнительные наблюдения различат запас и недопоставку в S3?
3. У каких исключений можно предъявить разные правильные ответы при неразличимом представлении? Отдельно проверяйте дефицит данных, неоднозначность источника и отсутствие кода. Принципиальный пробел языка по этому опыту не установлен.
