# Пять путей от входа к результату

Таблицы построены из проверенных следов. В столбце входов показан опыт, последние два столбца сравнивают его с контролем. Начало и конец пути выбраны в contrasts.json. У каждого перехода проверено, что изменение предыдущего операнда способно изменить выход.

¹ — явная подстановка сценария. ² — сообщение об учебном эпизоде или датированное уточнение. ? — нет значения. Остальные входы получены от других шагов G. Для lag указан день источника. Имена рядов локальны для вопроса. Дроби точные. Все сравнения условные.

## Панама · Как изменятся срок и затраты рейса при ограничении транзита?

Срез 2026-12-26T23:59:59Z. Контроль «копия G с изменением №1», опыт «cut». Обеспечить приоритет рейсу, если он доступен (вариант «priority», first нет → да bool). На день 1 показатель «Длительность выбранного рейса» после действия составляет 20 сут. На одних записях источников этот результат неизвестен.

| День | Операция и основание | Входы в опыте | Выход | Единица | Контроль | Опыт |
|---|---|---|---|---|---:|---:|
| 2023-12-05 | notice · B/B007 · doc/ACP48 | — | лимит окон транзита · limit | slots/day | 8 | 6 |
| 2023-12-05 | capacity | free = ? slots/day, held¹ = 0 slots/day, limit = 6 slots/day | Проверенный свободный остаток · available | slots/day | 8 | 6 |
| 2023-12-05 | pool | a ← eligible = 1 slots/day, b ← others¹ = 6 slots/day, budget ← available = 6 slots/day, first¹ = нет bool | Распределено рейсу · client | slots/day | 1 | 0 |
| 2023-12-05 | less | client = 0 slots/day, request¹ = 1 slots/day | Нет окна для рейса · miss | bool | нет | да |
| 2023-12-05 | allow | miss = да bool, wait¹ = 12 day | Задержка при выборе канала · delay | day | 0 | 12 |
| 2023-12-05 | product | delay = 12 day, dayCost = 1500 USD/day | Добавка за ожидание · waiting | USD | 0 | 18000 |
| 2023-12-05 | when | compatible = да bool, waiting = 18000 USD | Добавка за допустимый проход · stayCost | USD | 0 | 18000 |
| 2023-12-05 | less | altCost = 10000 USD, stayCost = 18000 USD | Обход дешевле · cheaper | bool | нет | да |
| 2023-12-05 | or | blocked = нет bool, cheaper = да bool | Выбран обход · bypass | bool | нет | да |
| 2023-12-05 | choose | bypass = да bool, altDays = 28 day | Длительность выбранного рейса · days | day | 20 | 28 |

## Полупроводники · Когда не хватит допущенных деталей?

Срез 2026-12-26T23:59:59Z. Контроль «baseline», опыт «s3». Подключить независимый резерв 20 деталей в сутки с восьмого дня (вариант «early», start 15 → 8 day). На день 11 показатель «объём выпуска конечной электроники, ограниченный чипами» после действия составляет 100 шт. На одних записях источников этот результат неизвестен.

| День | Операция и основание | Входы в опыте | Выход | Единица | Контроль | Опыт |
|---|---|---|---|---|---:|---:|
| 2023-06-01 | сценарий | — | доступная мощность · capacity | ccd | 1200 | 960 |
| 2023-06-01 | divide | capacity¹ = 960 ccd, perPart = 12 ccd/part | Предел без брака · upper | part | 100 | 80 |
| 2023-06-01 | minimum | upper = 80 part, conversion = 80 part | Новые готовые процессоры · produced | part | 100 | 80 |
| 2023-06-01 | pool | a ← order¹ = 100 part, b ← competing¹ = 0 part, budget ← produced = 80 part, first¹ = нет bool | Выделено покупателю · allocated | part | 100 | 80 |
| 2023-06-01 | minimum | dispatchCap¹ = 100 part, allocated = 80 part | Отправлено · sent | part | 100 | 80 |
| 2023-06-01 | allow | qualified¹ = да bool, sent = 80 part | Поставка после допуска · shipped | part | 100 | 80 |
| 2023-06-01 | lag | value ← shipped = 80 part | Принято · receipt | part | 100 | 80 |
| 2023-06-01 | sum | receipt = 80 part, backup = 0 part | Суммарно принято · received | part | 100 | 80 |
| 2023-06-01 | sum | opening = 200 part, received = 80 part | В наличии до расхода · ready | part | 300 | 280 |
| 2023-06-01 | difference | ready = 280 part, used = 100 part | Конечный запас · closing | part | 200 | 180 |
| 2023-06-02 | lag | value ← closing (день 1) = 180 part | запас взаимозаменяемых чипов у покупателей · opening | part | 200 | 180 |
| 2023-06-02 | sum | opening = 180 part, received = 80 part | В наличии до расхода · ready | part | 300 | 260 |
| 2023-06-02 | difference | ready = 260 part, used = 100 part | Конечный запас · closing | part | 200 | 160 |
| 2023-06-03 | lag | value ← closing (день 2) = 160 part | запас взаимозаменяемых чипов у покупателей · opening | part | 200 | 160 |
| 2023-06-03 | sum | opening = 160 part, received = 80 part | В наличии до расхода · ready | part | 300 | 240 |
| 2023-06-03 | difference | ready = 240 part, used = 100 part | Конечный запас · closing | part | 200 | 140 |
| 2023-06-04 | lag | value ← closing (день 3) = 140 part | запас взаимозаменяемых чипов у покупателей · opening | part | 200 | 140 |
| 2023-06-04 | sum | opening = 140 part, received = 80 part | В наличии до расхода · ready | part | 300 | 220 |
| 2023-06-04 | difference | ready = 220 part, used = 100 part | Конечный запас · closing | part | 200 | 120 |
| 2023-06-05 | lag | value ← closing (день 4) = 120 part | запас взаимозаменяемых чипов у покупателей · opening | part | 200 | 120 |
| 2023-06-05 | sum | opening = 120 part, received = 80 part | В наличии до расхода · ready | part | 300 | 200 |
| 2023-06-05 | difference | ready = 200 part, used = 100 part | Конечный запас · closing | part | 200 | 100 |
| 2023-06-06 | lag | value ← closing (день 5) = 100 part | запас взаимозаменяемых чипов у покупателей · opening | part | 200 | 100 |
| 2023-06-06 | sum | opening = 100 part, received = 80 part | В наличии до расхода · ready | part | 300 | 180 |
| 2023-06-06 | difference | ready = 180 part, used = 100 part | Конечный запас · closing | part | 200 | 80 |
| 2023-06-07 | lag | value ← closing (день 6) = 80 part | запас взаимозаменяемых чипов у покупателей · opening | part | 200 | 80 |
| 2023-06-07 | sum | opening = 80 part, received = 80 part | В наличии до расхода · ready | part | 300 | 160 |
| 2023-06-07 | difference | ready = 160 part, used = 100 part | Конечный запас · closing | part | 200 | 60 |
| 2023-06-08 | lag | value ← closing (день 7) = 60 part | запас взаимозаменяемых чипов у покупателей · opening | part | 200 | 60 |
| 2023-06-08 | sum | opening = 60 part, received = 80 part | В наличии до расхода · ready | part | 300 | 140 |
| 2023-06-08 | difference | ready = 140 part, used = 100 part | Конечный запас · closing | part | 200 | 40 |
| 2023-06-09 | lag | value ← closing (день 8) = 40 part | запас взаимозаменяемых чипов у покупателей · opening | part | 200 | 40 |
| 2023-06-09 | sum | opening = 40 part, received = 80 part | В наличии до расхода · ready | part | 300 | 120 |
| 2023-06-09 | difference | ready = 120 part, used = 100 part | Конечный запас · closing | part | 200 | 20 |
| 2023-06-10 | lag | value ← closing (день 9) = 20 part | запас взаимозаменяемых чипов у покупателей · opening | part | 200 | 20 |
| 2023-06-10 | sum | opening = 20 part, received = 80 part | В наличии до расхода · ready | part | 300 | 100 |
| 2023-06-10 | difference | ready = 100 part, used = 100 part | Конечный запас · closing | part | 200 | 0 |
| 2023-06-11 | lag | value ← closing (день 10) = 0 part | запас взаимозаменяемых чипов у покупателей · opening | part | 200 | 0 |
| 2023-06-11 | sum | opening = 0 part, received = 80 part | В наличии до расхода · ready | part | 300 | 80 |
| 2023-06-11 | minimum | ready = 80 part, neededParts = 100 part | Расход · used | part | 100 | 80 |
| 2023-06-11 | divide | used = 80 part, norm¹ = 1 part/product | объём выпуска конечной электроники, ограниченный чипами · output | product | 100 | 80 |

## Перу · Как исполнить отгрузку двух рудников через один терминал?

Срез 2026-12-26T23:59:59Z. Контроль «control», опыт «mine». Направить на отгрузку 30 влажных тонн портового запаса (вариант «warehouse», cvPort 0 → 30 TMH). На день 1 показатель «поставка рудного концентрата или сырья» после действия составляет 100 TMH. На одних записях источников этот результат неизвестен.

| День | Операция и основание | Входы в опыте | Выход | Единица | Контроль | Опыт |
|---|---|---|---|---|---:|---:|
| 2023-02-20 | сценарий | — | Добыто руды · cvOre | ore_t | 600 | 300 |
| 2023-02-20 | product | cvOre¹ = 300 ore_t, cvRate¹ = 1/10 TMH/ore_t | Подготовлено концентрата · cvMade | TMH | 60 | 30 |
| 2023-02-20 | sum | cvOpening = 0 TMH, cvMade = 30 TMH | Предложено к вывозу · cvSupply | TMH | 60 | 30 |
| 2023-02-20 | minimum | cvSupply = 30 TMH, cvTruck¹ = 100 TMH | Возможная доставка · cvArrive | TMH | 60 | 30 |
| 2023-02-20 | minimum · B/B057 | cvArrive = 30 TMH, cvGate¹ = 100 TMH | Запрос на приёмку · cvRequest | TMH | 60 | 30 |
| 2023-02-20 | sum | cvRequest = 30 TMH, lbRequest = 40 TMH | Обе заявки на приёмку · requests | TMH | 100 | 70 |
| 2023-02-20 | minimum | requests = 70 TMH, admit = 150 TMH | Приёмка обеих линий · accepted | TMH | 100 | 70 |
| 2023-02-20 | sum | atOpen = 0 TMH, accepted = 70 TMH | Всего перед погрузкой · ready | TMH | 100 | 70 |
| 2023-02-20 | minimum | ready = 70 TMH, quota = 100 TMH | поставка рудного концентрата или сырья · exports | TMH | 100 | 70 |

## Рейн · Сколько сырья получит и сможет использовать площадка?

Срез 2026-12-26T23:59:59Z. Контроль «normal», опыт «low». Зарезервировать 400 т железнодорожной перевозки вместо 200 т (вариант «justEnough», rail 200 → 400 t). На день 1 показатель «Невыполненный расход» после действия составляет 0 т. На одних записях источников этот результат неизвестен.

| День | Операция и основание | Входы в опыте | Выход | Единица | Контроль | Опыт |
|---|---|---|---|---|---:|---:|
| 2018-09-10 | сценарий | — | уровень воды · gauge | cm_Kaub | 100 | 30 |
| 2018-09-10 | product | gauge¹ = 30 cm_Kaub, conversion¹ = 1/100 m_draft/cm_Kaub | Вклад уровня по учебной шкале · increment | m_draft | 1 | 3/10 |
| 2018-09-10 | sum | datum¹ = 3/2 m_draft, increment = 3/10 m_draft | Допустимая осадка на пути · draft | m_draft | 5/2 | 9/5 |
| 2018-09-10 | gap | draft = 9/5 m_draft, light¹ = 11/10 m_draft | Остаток осадки под груз · margin | m_draft | 7/5 | 7/10 |
| 2018-09-10 | product | margin = 7/10 m_draft, slope¹ = 1000 t/trip/m_draft | Груз по осадке · linear | t/trip | 1400 | 700 |
| 2018-09-10 | minimum | linear = 700 t/trip, rated¹ = 1200 t/trip | Полезная нагрузка судна R · oldLoad | t/trip | 1200 | 700 |
| 2018-09-10 | choose | newShip¹ = нет bool, oldLoad = 700 t/trip | Груз на выполненный рейс · load | t/trip | 1200 | 700 |
| 2018-09-10 | product · B/B076 | load = 700 t/trip, trips¹ = 2 trip | допустимый тоннаж водного транспорта или выпуска · capacity | t | 2400 | 1400 |
| 2018-09-10 | minimum | orders¹ = 2000 t, capacity = 1400 t | Доставлено водой · river | t | 2000 | 1400 |
| 2018-09-10 | sum | river = 1400 t, train = 200 t | Суммарно доставлено · delivered | t | 2000 | 1600 |
| 2018-09-10 | sum | opening = 200 t, delivered = 1600 t | Доступно после доставки · ready | t | 2200 | 1800 |
| 2018-09-10 | minimum | ready = 1800 t, plan = 2000 t | Расход по плану · used | t | 2000 | 1800 |
| 2018-09-10 | gap | orders¹ = 2000 t, used = 1800 t | Невыполненный расход · gap | t | 0 | 200 |

## Региональный банк · Расширить ли доступную линию до начала оттока?

Срез 2026-12-26T23:59:59Z. Контроль «quiet», опыт «fade». До начала оттока договориться о линии 60 вместо 20 денежных единиц (вариант «increaseLine», initialLine 20 → 60 MU). На день 3 показатель «Изъятие в пределах вкладов» после действия составляет 0 ден. ед. На одних записях источников этот результат неизвестен.

| День | Операция и основание | Входы в опыте | Выход | Единица | Контроль | Опыт |
|---|---|---|---|---|---:|---:|
| 2026-12-10 | сценарий · E/E0181 | A = 100 MU | Внешние требования дня · external | MU | 0 | 100 |
| 2026-12-10 | sum | external² = 100 MU, response = 0 MU | Общие требования · claims | MU | 0 | 100 |
| 2026-12-10 | minimum | claims = 100 MU, deposits = 1000 MU | Изъятие в пределах вкладов · withdraw | MU | 0 | 100 |
| 2026-12-10 | difference | withdraw = 100 MU, cashUsed = 40 MU | После денежного буфера · remaining | MU | 0 | 60 |
| 2026-12-10 | difference | remaining = 60 MU, draw = 20 MU | Нужно от продажи · required | MU | 0 | 40 |
| 2026-12-10 | less | zero¹ = 0 MU, required = 40 MU | Нужна продажа · needSale | bool | нет | да |
| 2026-12-10 | allow | needSale = да bool, maxSale = 50 MU | объём вынужденных продаж банковских активов · sold | MU | 0 | 50 |
| 2026-12-10 | difference | sold = 50 MU, proceeds = 40 MU | реализованные потери от продажи ценных бумаг · realized | MU | 0 | 10 |
| 2026-12-10 | sum | fundingCost = 1 MU, realized = 10 MU | Начисленные расходы и потери · loss | MU | 0 | 11 |
| 2026-12-10 | product | loss = 11 MU, sensitivity¹ = 2 ratio | Потенциальный следующий спрос · potential | MU | 0 | 22 |
| 2026-12-10 | allow | above = да bool, potential = 22 MU | Реакция выше порога · triggered | MU | 0 | 22 |
| 2026-12-10 | allow | incurred = да bool, triggered = 22 MU | Требования до проверки остатка вкладов · newClaims | MU | 0 | 22 |
| 2026-12-10 | minimum | newClaims = 22 MU, depositsEnd = 900 MU | Доступное изъятие следующего дня · limited | MU | 0 | 22 |
| 2026-12-10 | allow | canRespond = да bool, limited = 22 MU | В пределах оставшихся вкладов · capped | MU | 0 | 22 |
| 2026-12-10 | allow | solventFlow = да bool, capped = 22 MU | Реакция к передаче · next | MU | 0 | 22 |
| 2026-12-11 | lag | value ← next (день 1) = 22 MU | Полученная реакция · response | MU | 0 | 22 |
| 2026-12-11 | sum | external¹ = 0 MU, response = 22 MU | Общие требования · claims | MU | 0 | 22 |
| 2026-12-11 | minimum | claims = 22 MU, deposits = 900 MU | Изъятие в пределах вкладов · withdraw | MU | 0 | 22 |
| 2026-12-11 | difference | withdraw = 22 MU, cashUsed = 0 MU | После денежного буфера · remaining | MU | 0 | 22 |
| 2026-12-11 | difference | remaining = 22 MU, draw = 0 MU | Нужно от продажи · required | MU | 0 | 22 |
| 2026-12-11 | less | zero¹ = 0 MU, required = 22 MU | Нужна продажа · needSale | bool | нет | да |
| 2026-12-11 | allow | needSale = да bool, maxSale = 55/2 MU | объём вынужденных продаж банковских активов · sold | MU | 0 | 55/2 |
| 2026-12-11 | difference | sold = 55/2 MU, proceeds = 22 MU | реализованные потери от продажи ценных бумаг · realized | MU | 0 | 11/2 |
| 2026-12-11 | sum | fundingCost = 0 MU, realized = 11/2 MU | Начисленные расходы и потери · loss | MU | 0 | 11/2 |
| 2026-12-11 | product | loss = 11/2 MU, sensitivity¹ = 2 ratio | Потенциальный следующий спрос · potential | MU | 0 | 11 |
| 2026-12-11 | allow | above = да bool, potential = 11 MU | Реакция выше порога · triggered | MU | 0 | 11 |
| 2026-12-11 | allow | incurred = да bool, triggered = 11 MU | Требования до проверки остатка вкладов · newClaims | MU | 0 | 11 |
| 2026-12-11 | minimum | newClaims = 11 MU, depositsEnd = 878 MU | Доступное изъятие следующего дня · limited | MU | 0 | 11 |
| 2026-12-11 | allow | canRespond = да bool, limited = 11 MU | В пределах оставшихся вкладов · capped | MU | 0 | 11 |
| 2026-12-11 | allow | solventFlow = да bool, capped = 11 MU | Реакция к передаче · next | MU | 0 | 11 |
| 2026-12-12 | lag | value ← next (день 2) = 11 MU | Полученная реакция · response | MU | 0 | 11 |
| 2026-12-12 | sum | external¹ = 0 MU, response = 11 MU | Общие требования · claims | MU | 0 | 11 |
| 2026-12-12 | minimum | claims = 11 MU, deposits = 878 MU | Изъятие в пределах вкладов · withdraw | MU | 0 | 11 |
