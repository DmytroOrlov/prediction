"""Учебный суточный баланс R-003. Не использует эмпирический реестр."""
from collections import Counter, namedtuple
from datetime import date, timedelta
from pathlib import Path

from .core import Registry, kits, read_json, require

EXAMPLE = Path(__file__).parent / "synthetic/r003.json"
Result = namedtuple("Result", "output first_shortage remaining")


def receipts(lots):
    """Факт приёмки (ID накладной, группа, штуки). Повторное сообщение не пополняет склад."""
    total, seen = Counter(), {}
    for key, group, units in lots:
        require(key and group and type(units) is int and units >= 0, "Некорректная партия")
        if key in seen:
            require(seen[key] == (group, units), f"{key}: противоречивые приёмки")
            continue
        seen[key] = (group, units)
        total[group] += units
    return total


def receipts_by(day, shipments):
    """Накопленные поступления к сборке. Без отметки приёмки груз остаётся в пути."""
    require(type(day) is int and day > 0, "День среза")
    accepted = []
    for received, key, group, units in shipments:
        if received is None:
            continue
        require(type(received) is int and received > 0, "День приёмки")
        if received <= day:
            accepted.append((key, group, units))
    return receipts(accepted)


def r003(extra_from=None, *, normal=False, opening=None):
    data = read_json(EXAMPLE)
    registry = Registry(synthetic=True).add(data)
    s = data["scenario"]
    start = date.fromisoformat(s["start"])
    stock = s["opening"] if opening is None else opening
    total, first = 0, None
    for d in range(1, s["days"] + 1):
        graph = registry.snapshot((start + timedelta(days=d - 1)).isoformat())
        quotas = s["quotas"].copy()
        if normal:
            quotas["F"] = s["normal"]
        if extra_from is None or d < extra_from:
            quotas["H"] = 0
        amount = graph.available("LINE", "чип", quotas)
        require(amount is not None, "В учебном примере не задано поступление")
        stock += receipts([(f"приёмка-{d}", "чип", amount)])["чип"]
        output = kits(min(s["plan"], s["capacity"]), {"чип": s["need"]}, {"чип": stock})
        stock -= output * s["need"]
        total += output
        if output < s["plan"] and first is None:
            first = d
    return Result(total, first, stock)


def deadline():
    return r003().first_shortage - read_json(EXAMPLE)["scenario"]["delay"]


def allocate(quota, requests):
    """Однородный пул на один срок. Очерёдность заявок задана сценарием."""
    require(type(quota) is int and quota >= 0, "Квота пула")
    grants = {}
    for client, requested in requests:
        require(client and client not in grants and type(requested) is int and requested >= 0,
                "Повтор клиента или неверная заявка")
        grants[client] = min(quota, requested)
        quota -= grants[client]
    return grants


def remainder(total, included):
    """Остаток после выделения непересекающихся частей одного агрегата."""
    if total is None or any(n is None for n in included.values()):
        return None
    require(all(type(n) is int and n >= 0 for n in [total, *included.values()])
            and sum(included.values()) <= total, "Части несовместимы с агрегатом")
    return total - sum(included.values())
