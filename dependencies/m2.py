"""X-006. Условная неделя поставок CO₂. Из M1 берём только историческую структуру."""
from collections import defaultdict
from typing import NamedTuple

from .core import kits, load, require
from .scenario import allocate

CUTOFF = "2026-12-26T23:59:59Z"
# Два сообщения (запись, эпизод, тип из каталога) и отдельное допущение о месте и сроке.
REPORTS = (("news", "strike", "E0581"), ("copy", "strike", "E0581"))
OUTAGE = {"strike": ("CF-CO2", 2, 5)}
DEMAND = 10
RECIPE = {"CO2": 2, "тара": 1}


def billingham_routes(history):
    """Только два разобранных пути. Пустой срез не разрешает независимый резерв."""
    routes = {}
    for buyer, facts in (("NIP-UK", ("B090",)), ("NIP-RES", ("B093", "B090"))):
        sources = {p.nodes[-1] for p in history.paths(buyer) if p.facts == facts}
        require(sources == {"CF-CO2"}, f"Нет ожидаемого пути {buyer} к Биллингему")
        routes[buyer] = sources.pop()
    return routes


def transfer_options(snapshot, *, ended=False):
    """Существование права B093. Внешнее свидетельство прекращения задаётся явно."""
    require(type(ended) is bool, "Укажите, установлено ли прекращение B093")
    confirmed = "B093" in snapshot.facts
    require(not (confirmed and ended), "Противоречивые сведения о B093")
    if confirmed or ended:
        return (confirmed,)
    return (False, True)


def closures(reports, assumptions):
    """Для указанного эпизода требуется явная привязка. Множество исключает повторы."""
    episodes = {episode for _, episode, node in reports if node == "E0581"}
    closed = set()
    for episode, (source, start, until) in assumptions.items():
        require(episode in episodes and source == "CF-CO2" and
                type(start) is int and type(until) is int and 1 <= start < until,
                "Проверить привязку остановки")
        closed.update((source, day) for day in range(start, until))
    return closed


class Day(NamedTuple):
    day: int
    quota: int       # кг за сутки на всех получателей Биллингема
    other: int
    direct: int
    reserve: int
    transit: int     # кг на конец суток у нашего покупателя в пути
    opening: int
    received: int
    used: int
    closing: int
    capacity: int    # партий за сутки
    output: int
    unmet: int


def simulate(routes, *, closed=(), backup=None, opening=24, pool=24, direct_limit=20,
             backup_limit=12, backup_delay=1, capacity=12, packs=12):
    """Только синтетические параметры. Резерв запрашиваем на недостающую часть заявки."""
    require(backup in (None, "NIP-RES", "external"), "Неизвестный вариант закупки")
    require(all(type(x) is int and x >= 0 for x in
                (opening, pool, direct_limit, backup_limit, capacity, packs, backup_delay))
            and backup_delay >= 1, "Нужны целые неотрицательные объёмы и задержка от суток")
    source = routes["NIP-UK"]
    if backup == "NIP-RES":
        require(routes[backup] == source, "Проверить источник дополнительной квоты")

    stock = opening
    due = defaultdict(int)
    order = DEMAND * RECIPE["CO2"]
    days = []
    for day in range(1, 8):
        received = due.pop(day, 0)
        quota = 0 if (source, day) in closed else pool
        # Сначала чужая бронь, затем прямой договор, затем доступная доля Air Liquide.
        grants = allocate(quota, [("other", 4), ("NIP-UK", min(order, direct_limit)),
                                  ("AL-UK", backup_limit)])
        direct = grants["NIP-UK"]
        reserve = 0
        if backup == "NIP-RES":
            reserve = min(order - direct, grants["AL-UK"])
        elif backup == "external":
            reserve = min(order - direct, backup_limit)
        due[day + 1] += direct
        due[day + backup_delay] += reserve
        transit = sum(due.values())

        available = {"CO2": stock + received, "тара": packs}
        output = kits(min(capacity, DEMAND), RECIPE, available)
        used = RECIPE["CO2"] * output
        closing = stock + received - used
        days.append(Day(day, quota, grants["other"], direct, reserve, transit,
                        stock, received, used, closing, capacity, output, DEMAND - output))
        stock = closing
    return days


def examples():
    registry = load()
    routes = billingham_routes(registry.snapshot("2021-11-03", CUTOFF))
    closed = closures(REPORTS, OUTAGE)
    cases = {
        "Норма": {},
        "Остановка": dict(closed=closed),
        "Общий резерв": dict(closed=closed, backup="NIP-RES"),
        "Независимый": dict(closed=closed, backup="external"),
        "Запас 44": dict(closed=closed, opening=44),
        "Резерв через двое суток": dict(closed=closed, backup="external", backup_delay=2),
        "Резерв 20": dict(closed=closed, backup="external", backup_limit=20),
        "Больше мощности": dict(closed=closed, capacity=16),
        "Линия и тара по 8": dict(capacity=8, packs=8),
        "Только линия до 10": dict(capacity=10, packs=8),
        "Только тара до 10": dict(capacity=8, packs=10),
        "Обе до 10": dict(capacity=10, packs=10),
    }
    # Отдельный вопрос без забастовки. Прямой путь пропускает лишь 12 кг/сут.
    for exists in transfer_options(registry.snapshot("2026-12-26", CUTOFF)):
        if exists:
            cases["B093 без передачи"] = dict(direct_limit=12, backup="NIP-RES", backup_limit=0)
            cases["B093 с передачей"] = dict(direct_limit=12, backup="NIP-RES")
        else:
            cases["Без B093"] = dict(direct_limit=12)
    return {name: simulate(routes, **params) for name, params in cases.items()}


if __name__ == "__main__":
    print("X-006 · условные сценарии, без вероятностей. Кг CO₂ и партии напитка.")
    results = examples()
    print("Сценарий | выпуск | дефицит | первый срыв | остаток | в пути")
    for name, rows in results.items():
        first = next((r.day for r in rows if r.unmet), "—")
        print(name, sum(r.output for r in rows), sum(r.unmet for r in rows),
              first, rows[-1].closing, rows[-1].transit, sep=" | ")
    print("Независимый резерв")
    print(*Day._fields, sep=" | ")
    for row in results["Независимый"]:
        print(*row, sep=" | ")
