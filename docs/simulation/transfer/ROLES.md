# Сигнатуры и роли сохранённого G

[Матрица 18 базовых сигнатур](../unification/ARCHITECTURE.md#8-матрица-допустимости-d) · [Три уточнения и 19 операций](LANGUAGE.md) · [Проверка типов и кратности](../../../research/transfer/reader.py)

Ниже все сочетания пространства, операции и роли в файле. Кратность наблюдаемая, включая ноль при отсутствии роли хотя бы в одной записи. Нормативные ограничения задают матрица и проверка типов. X здесь обозначает пространство шаблонов. Заказы, значения и эпизоды учебной подстановки в счётчик не входят.

| Пространство | Операция | Записей | Роль | Цель | Кратность | Ссылок |
|---|---|---:|---|---|---|---:|
| B | needs | 99 | evidence | doc | 2, 3, 4, 5, 7 | 320 |
| B | needs | 99 | input | object | 1 | 99 |
| B | needs | 99 | user | object | 1, 2, 4 | 115 |
| B | open | 73 | evidence | doc | 1, 2, 3, 4 | 120 |
| E | ref | 15136 | evidence | ref | 1 | 15136 |
| E | ref | 15136 | family | family | 0, 1 | 7118 |
| E | ref | 15136 | opposite | E | 0, 1 | 13392 |
| E | ref | 15136 | place | place | 0, 1, 2 | 8332 |
| E | ref | 15136 | quantity.actual | X | 0, 1 | 100 |
| E | ref | 15136 | quantity.capacity | X | 0, 1 | 5 |
| E | ref | 15136 | quantity.component1 | X | 0, 1 | 25 |
| E | ref | 15136 | quantity.component2 | X | 0, 1 | 25 |
| E | ref | 15136 | quantity.daily_use | X | 0, 1 | 20 |
| E | ref | 15136 | quantity.demand | X | 0, 1 | 15 |
| E | ref | 15136 | quantity.denominator | X | 0, 1 | 112 |
| E | ref | 15136 | quantity.eps | X | 0, 1 | 10 |
| E | ref | 15136 | quantity.expectation | X | 0, 1 | 10 |
| E | ref | 15136 | quantity.first | X | 0, 1 | 106 |
| E | ref | 15136 | quantity.forecast | X | 0, 1 | 100 |
| E | ref | 15136 | quantity.level | X | 0, 1 | 1025 |
| E | ref | 15136 | quantity.measure | X | 0, 1 | 12742 |
| E | ref | 15136 | quantity.numerator | X | 0, 1 | 112 |
| E | ref | 15136 | quantity.policy | X | 0, 1 | 10 |
| E | ref | 15136 | quantity.price | X | 0, 1 | 10 |
| E | ref | 15136 | quantity.quota | X | 0, 1 | 5 |
| E | ref | 15136 | quantity.second | X | 0, 1 | 106 |
| E | ref | 15136 | quantity.strength | X | 0, 1 | 20 |
| E | ref | 15136 | quantity.subset | X | 0, 1 | 3366 |
| E | ref | 15136 | quantity.supply | X | 0, 1 | 5 |
| E | ref | 15136 | quantity.total | X | 0, 1 | 3366 |
| E | ref | 15136 | quantity.water | X | 0, 1 | 5 |
| E | ref | 15136 | scenario | E, family | 0, 1 | 444 |
| E | ref | 15136 | scope | scope | 1 | 15136 |
| L | cause | 6324 | Conditional_upstream_Link_ID | L | 0, 1 | 18 |
| L | cause | 6324 | Mirror_Link_ID | L | 0, 1 | 5582 |
| L | cause | 6324 | design | spec | 0, 1, 2 | 1900 |
| L | cause | 6324 | evidence | ref | 1 | 6324 |
| L | cause | 6324 | family | review | 0, 1 | 1890 |
| L | cause | 6324 | pair | pair | 0, 1 | 1890 |
| L | cause | 6324 | root | E | 0, 1 | 5000 |
| L | cause | 6324 | via | L | 0, 1 | 2000 |
| L | cause | 6324 | x | E | 1 | 6324 |
| L | cause | 6324 | y | E | 1 | 6324 |
| L | conflict | 3309 | evidence | ref | 1 | 3309 |
| L | conflict | 3309 | left | E | 1 | 3309 |
| L | conflict | 3309 | right | E | 1 | 3309 |
| L | feedback | 100 | evidence | ref | 1 | 100 |
| L | feedback | 100 | root | E | 1 | 100 |
| L | feedback | 100 | x | E | 1 | 100 |
| L | feedback | 100 | y | E | 1 | 100 |
| L | modify | 4000 | evidence | ref | 1 | 4000 |
| L | modify | 4000 | root | E | 1 | 4000 |
| L | modify | 4000 | state | E | 1 | 4000 |
| L | modify | 4000 | target | L | 1 | 4000 |
| L | signal | 1704 | evidence | ref | 1 | 1704 |
| L | signal | 1704 | root | E | 0, 1 | 1000 |
| L | signal | 1704 | x | E | 1 | 1704 |
| L | signal | 1704 | y | E | 1 | 1704 |
| X | template | 11788 | definition | E | 1, 2 | 21300 |
| doc | ref | 272 | — |  | 0 | 0 |
| family | ref | 375 | — |  | 0 | 0 |
| geo | geo | 478 | evidence | georef | 1, 2 | 571 |
| geo | geo | 478 | part | place | 1 | 478 |
| geo | geo | 478 | whole | place | 1 | 478 |
| georef | ref | 9 | — |  | 0 | 0 |
| map | match | 338 | case | B, object | 1 | 338 |
| map | match | 338 | concept | E, place | 1 | 338 |
| object | ref | 156 | — |  | 0 | 0 |
| pair | ref | 945 | family | review | 1 | 945 |
| pair | ref | 945 | link | L | 2 | 1890 |
| place | ref | 454 | evidence | georef | 1, 2, 3 | 987 |
| ref | ref | 113 | — |  | 0 | 0 |
| review | ref | 195 | — |  | 0 | 0 |
| scope | ref | 1578 | place | place | 0, 1, 2 | 754 |
| spec | ref | 196 | family | review | 1 | 196 |
| test | bind | 50268 | a | X | 0, 1 | 218 |
| test | bind | 50268 | actual | X | 0, 1 | 100 |
| test | bind | 50268 | after | X | 0, 1 | 10 |
| test | bind | 50268 | b | X | 0, 1 | 218 |
| test | bind | 50268 | base | X | 0, 1 | 31932 |
| test | bind | 50268 | before | X | 0, 1 | 10 |
| test | bind | 50268 | capacity | X | 0, 1 | 5 |
| test | bind | 50268 | demand | X | 0, 1 | 15 |
| test | bind | 50268 | eps | X | 0, 1 | 10 |
| test | bind | 50268 | expected | X | 0, 1 | 100 |
| test | bind | 50268 | expected_change | X | 0, 1 | 10 |
| test | bind | 50268 | level | X | 0, 1 | 1075 |
| test | bind | 50268 | limit | X | 0, 1 | 5 |
| test | bind | 50268 | now | X | 0, 1 | 31957 |
| test | bind | 50268 | part | X | 0, 1 | 3366 |
| test | bind | 50268 | previous | X | 0, 1 | 15 |
| test | bind | 50268 | price | X | 0, 1 | 10 |
| test | bind | 50268 | prior | X | 0, 1 | 20 |
| test | bind | 50268 | stock | X | 0, 1 | 20 |
| test | bind | 50268 | subject | B, E, L | 1 | 50268 |
| test | bind | 50268 | supply | X | 0, 1 | 5 |
| test | bind | 50268 | total | X | 0, 1 | 3366 |
| test | bind | 50268 | use | X | 0, 1 | 20 |

Всего 97910 элементов и 302233 вхождений в роли.
