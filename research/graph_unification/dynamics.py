"""Конечный опыт. Детерминированные суточные количества, без статистики или оптимизатора."""
from collections import defaultdict
from dataclasses import dataclass

from .model import check


def natural(x, positive=False):
    check(type(x) is int and x >= int(positive), "Нужно целое количество в допустимой области")
    return x


def differences(view, inputs):
    """Ациклический фрагмент над величинами одной размерности."""
    check(view.on is not None, "Нужен срез на дату")
    values = dict(inputs)
    pending = {}
    for key, x in inputs.items():
        check(view.rows[key].op == "value" and type(x) is int, key)
    for f in view.by_op["difference"]:
        out, a, b = (f.ports[k] for k in ("out", "a", "b"))
        check(out not in pending and out not in inputs, "Повторный расчёт")
        check(all(view.rows[k].p["time"] == "instant" for k in (out, a, b)), "Нужны уровни")
        check(len({view.rows[k].p["unit"] for k in (out, a, b)}) == 1, "Разные единицы")
        pending[out] = (a, b)
    while pending:
        ready = [k for k, (a, b) in pending.items() if a in values and b in values]
        check(ready, "Цикл внутри такта или неизвестный вход")
        for key in ready:
            a, b = pending.pop(key)
            values[key] = values[a] - values[b]
    return values


def resolve(view, start, pools):
    """Предел расчёта задаёт первая явная квота. Вилки без правила не разрешаем."""
    seen = set()
    while start not in pools:
        links = view.up.get(start, ())
        if len(links) != 1 or start in seen:
            return None
        seen.add(start)
        start = links[0][0]
    return start


@dataclass(frozen=True)
class Day:
    opening: int
    sent: dict
    received: int
    used: int
    closing: int
    transit: int
    output: int
    unmet: int
    pending: tuple


@dataclass(frozen=True)
class Run:
    graph: object
    days: int
    opening: dict
    starts: dict
    limits: dict
    rows: dict
    changed: frozenset
    allocated: frozenset

    def total(self, stock):
        data = self.rows[stock]
        return None if data is None else sum(r.output for r in data)


class Experiment:
    """Производный план чтения G. Поставщика нельзя указать при запуске времени."""
    def __init__(self, view):
        check(view.on is not None, "Нужен срез на дату")
        self.pools, self.jobs, self.effects = {}, {}, {}
        self.orders, self.supplier = {}, {}
        self.clients, self.inputs = defaultdict(set), defaultdict(set)
        self.unknown = set()
        outputs = set()
        for f in view.by_op["pool"]:
            place = f.ports["at"]
            check(place not in self.pools, "Две квоты на один адрес")
            check(view.rows[place].p.get("status") is None, "Квота не определена на гипотезе")
            natural(f.p["quota"])
            natural(f.p["held"])
            self.pools[place] = f.p
        for f in view.by_op["effect"]:
            place = f.ports["on"]
            e = view.rows[f.ports["event"]]
            start, end = e.p["start"], e.p["end"]
            check(place in self.pools and natural(start, True) < natural(end, True), f.uid)
            self.effects[f.uid] = (place, start, end, natural(f.p["ceiling"]))
        for job in view.by_op["job"]:
            stock, out = job.ports["stock"], job.ports["out"]
            check(stock not in self.jobs and out not in outputs, "Нужен один расчёт на адрес")
            check(view.rows[stock].p["time"] == "memory" and view.rows[out].p["time"] == "step",
                  "Неверная временная роль")
            outputs.add(out)
            for k in ("plan", "capacity", "packs", "norm"):
                natural(job.p[k], k == "norm")
            self.jobs[stock] = job
        ranks = set()
        for f in view.by_op["order"]:
            stock = f.ports["to"]
            check(stock in self.jobs, "Нет правила расхода")
            rank = natural(f.p["rank"])
            check(rank not in ranks, "Не определён приоритет")
            ranks.add(rank)
            natural(f.p["request"])
            natural(f.p["delay"])
            place = resolve(view, f.ports["via"], self.pools)
            self.orders[f.uid] = f
            self.supplier[f.uid] = place
            if place is None:
                self.unknown.add(stock)
            else:
                check(self.pools[place]["unit"] == view.rows[stock].p["unit"], "Разные единицы")
                self.clients[place].add(stock)
                self.inputs[stock].add(place)
        # Неизвестная выдача способна менять распределение других общих квот.
        self.unknown = self.connected(self.unknown)

    def connected(self, seeds):
        dirty, todo = set(seeds), list(seeds)
        seen = set()
        while todo:
            for pool in self.inputs[todo.pop()] - seen:
                seen.add(pool)
                todo.extend(self.clients[pool] - dirty)
                dirty.update(self.clients[pool])
        return dirty

    def _schedule(self, subset, days, starts, limits):
        """Сначала распределение на всех конкурентов, затем баланс каждого получателя."""
        deliveries = {s: [dict() for _ in range(days)] for s in subset}
        pools = {p for s in subset for p in self.inputs[s]}
        orders = sorted((o for o in self.orders.values() if o.ports["to"] in subset),
                        key=lambda r: r.p["rank"])
        for t in range(1, days + 1):
            free = {p: self.pools[p]["quota"] for p in pools}
            for k, (p, start, end, ceiling) in self.effects.items():
                if p in free and start <= t < end:
                    free[p] = min(free[p], limits.get(k, ceiling))
            for p in free:
                free[p] -= min(free[p], self.pools[p]["held"])
            need = {s: self.jobs[s].p["plan"] * self.jobs[s].p["norm"] for s in subset}
            for order in orders:
                k, stock = order.uid, order.ports["to"]
                place = self.supplier[k]
                request = order.p["request"] if t >= starts.get(k, 1) else 0
                sent = min(request, free[place], need[stock])
                free[place] -= sent
                need[stock] -= sent
                deliveries[stock][t-1][k] = sent
        return deliveries

    def _balance(self, stock, opening, deliveries):
        p = self.jobs[stock].p
        due, in_flight = defaultdict(int), 0
        for t, sent in enumerate(deliveries, 1):
            for key, amount in sent.items():
                if amount:
                    due[t + self.orders[key].p["delay"]] += amount
                    in_flight += amount
            received = due.pop(t, 0)
            in_flight -= received
            actual = min(p["plan"], p["capacity"], p["packs"], (opening + received) // p["norm"])
            used = actual * p["norm"]
            closing = opening + received - used
            yield Day(opening, sent, received, used, closing, in_flight, actual, p["plan"] - actual,
                      tuple(sorted(due.items())))
            opening = closing

    def run(self, days, opening, *, starts=None, limits=None, previous=None):
        natural(days, True)
        starts, limits = dict(starts or {}), dict(limits or {})
        check(opening.keys() == self.jobs.keys(), "Нужен начальный запас каждого склада")
        check(starts.keys() <= self.orders.keys() and limits.keys() <= self.effects.keys(),
              "Неизвестное действие или предел")
        for x in [*opening.values(), *limits.values()]:
            natural(x)
        for t in starts.values():
            natural(t, True)
        if previous is None:
            rows, dirty, allocate = {}, set(self.jobs), set(self.jobs)
        else:
            check(previous.graph is self and previous.days == days, "Изменена структура или горизонт")
            rows = previous.rows.copy()
            dirty = {s for s in opening if opening[s] != previous.opening[s]}
            seeds = {f.ports["to"] for k, f in self.orders.items()
                     if starts.get(k, 1) != previous.starts.get(k, 1)}
            for k, (place, _, _, bound) in self.effects.items():
                if limits.get(k, bound) != previous.limits.get(k, bound):
                    seeds.update(self.clients[place])
            allocate = self.connected(seeds)
            dirty.update(allocate)
        schedule = self._schedule(allocate - self.unknown, days, starts, limits) if allocate else {}
        for stock in dirty:
            if stock in self.unknown:
                rows[stock] = None
                continue
            sent = schedule[stock] if stock in schedule else [r.sent for r in rows[stock]]
            rows[stock] = tuple(self._balance(stock, opening[stock], sent))
        return Run(self, days, dict(opening), starts, limits, rows,
                   frozenset(dirty), frozenset(schedule))
