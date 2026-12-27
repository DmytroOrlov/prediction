"""S5 в большем масштабе. Считаем объём обновления и отдельно измеряем локальное время."""
from statistics import median
from time import perf_counter

from . import examples as ex
from .dynamics import Experiment
from .incidence import Compact
from .model import View, check


def world(size, width):
    """Фиксированные заявки. Общий предел только внутри непересекающейся группы."""
    check(size >= width > 0 and size % width == 0, "Нужны целые группы заказчиков")
    yield ex.ref("pattern")
    yield from ex.episode("event", "pattern", 2, 5)
    yield ex.effect("outage", "event", "p0", width * 2)
    for i in range(size):
        pool = f"p{i // width}"
        if i % width == 0:
            yield ex.ref(pool)
            yield ex.pool(pool, width * 2)
        yield from ex.job(str(i), 2, 2)
        yield ex.order(f"q{i}", str(i), pool, i, 2, 1)


def measure(size, width, repeats=3):
    start = perf_counter()
    stored = Compact(world(size, width))
    view = View(stored.records(), ex.ON)
    engine = Experiment(view)
    preparation = perf_counter() - start
    check(len(view.by_op["episode"]) == 1, "Повтор события")
    opening = {"stock/" + str(i): 2 for i in range(size)}
    changed = dict(opening, **{"stock/0": 0})
    outage = {"outage": 0}
    base = engine.run(7, opening)
    check(base.total("stock/0") == 14, "Контроль")

    def elapsed(*args, **kwargs):
        times = []
        for _ in range(repeats):
            before = perf_counter()
            result = engine.run(7, *args, **kwargs)
            times.append(perf_counter() - before)
            del result
        return 1000 * median(times)

    times = [elapsed(opening, limits=outage), elapsed(changed, previous=base),
             elapsed(opening, limits=outage, previous=base)]
    for stocks, params, count, allocated in ((changed, {}, 1, 0), (opening, outage, width, width)):
        update = engine.run(7, stocks, limits=params, previous=base)
        check(len(update.changed) == count and len(update.allocated) == allocated, "Ширина пересчёта")
        check(update.rows == engine.run(7, stocks, limits=params).rows, "Различие с полным расчётом")
        check(all(update.rows[k] is base.rows[k] for k in opening.keys() - update.changed),
              "Лишняя копия истории")
        check(sum(base.rows[k] != update.rows[k] for k in opening) == count, "Изменение результата")
    return (size, width, len(view.rows), 1000 * preparation, *times)


if __name__ == "__main__":
    print("Клиенты | Группа | Записи | Сборка, мс | Полный, мс | Остаток, мс | Квота, мс")
    for count in (100, 1000, 10000):
        for group in (10, count):
            print(*(round(x, 3) for x in measure(count, group)), sep=" | ", flush=True)
