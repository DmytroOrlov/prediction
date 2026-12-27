"""Данные известных опытов. Имена клиентов и отраслей отсутствуют в механизмах."""
from .model import sample

ON = "2021-11-03"
MIXED = {"E0581", "E2130", "E5874", "L01161", "L06647",
         "B090", "B091", "B092", "B093"}
CHIPS = {"E0651", "E0652", "E2270", "E2271", "E2272", "E2273", "E6220", "E6221",
         "E6224", "L01302", "L07202", "L07208", "L13375", "L11109"}
RATES = {"E0001", "E0002", "E2970", "E1001", "L02002", "L00001", "L10001", "E0751", "E0951"}


def fragment(view, ids):
    """Транзитивно замыкаем выбранные записи по обязательным ссылкам."""
    todo, seen = list(ids), set()
    while todo:
        key = todo.pop()
        if key in seen:
            continue
        seen.add(key)
        todo.extend(view.rows[key].refs())
    return [view.rows[k] for k in sorted(seen)]


def ref(key, role="object"):
    return sample(key, "ref").revise(role=role, label=key)


def needs(key, user, source):
    return sample(key, "needs", user=[user], input=source).revise(status="test")


def switch(facts, uid, source):
    """Контрфактическая версия в изолированной ветви. Старые основания не доказывают подмену."""
    result = []
    for row in facts:
        if row.uid == uid:
            validity = {k: row.p[k] for k in ("since", "until") if k in row.p}
            row = sample(uid, "needs", user=row.ports["user"], input=source).revise(
                status="test", replaces=[row.uid, row.p["known"], row.p["origin"]], **validity)
        result.append(row)
    return result


def revise(facts, uid, **params):
    return [r.revise(**params) if uid == r.uid else r for r in facts]


def value(uid, owner, unit, time):
    return sample(uid, "value", owner=owner).revise(unit=unit, time=time)


def pool(place, quota, unit="шт", held=0):
    return sample("limit/" + place, "pool", at=place).revise(quota=quota, unit=unit, held=held)


def job(name, plan, capacity, norm=1, unit="шт", packs=None):
    stock, out = "stock/" + name, "out/" + name
    return [ref(name, "process"), value(stock, name, unit, "memory"), value(out, name, "выпуск", "step"),
            sample("job/" + name, "job", stock=stock, out=out).revise(
                plan=plan, norm=norm, capacity=capacity, packs=capacity if packs is None else packs)]


def order(key, name, via, rank, request, delay):
    return sample(key, "order", to="stock/" + name, via=via).revise(
        rank=rank, request=request, delay=delay)


def episode(key, pattern, start, end):
    return [sample(key, "episode", pattern=pattern).revise(start=start, end=end),
            sample("news/" + key, "report", about=key)]


def effect(key, event, place, bound):
    return sample(key, "effect", event=event, on=place).revise(ceiling=bound)


def monetary(view):
    return fragment(view, RATES) + [
        ref("policy"), ref("decision"),
        *episode("hike", "decision", 1, 2),
        sample("check-hike", "question", event="hike", at="policy", concept="E0001"),
        *(value(k, "policy", "б.п.", "instant") for k in ("before", "after", "expected", "delta", "surprise")),
        sample("change", "difference", a="after", b="before", out="delta"),
        sample("unexpected", "difference", a="delta", b="expected", out="surprise")]


def billingham(view):
    return fragment(view, MIXED) + [
        ref("outside"), pool("outside", 12, "кг"), pool("CF-CO2", 24, "кг", 4),
        *job("drink", 10, 12, norm=2, unit="кг", packs=12),
        order("direct", "drink", "NIP-UK", 1, 20, 1),
        order("reserve", "drink", "NIP-RES", 2, 12, 1)]


def strike():
    return [*episode("strike", "E0581", 2, 5),
            sample("copy", "report", about="strike"),
            effect("stop", "strike", "CF-CO2", 0)]


def electronics(view, data):
    """Именно пути и входы учебного R-003. Предполагается приёмка до сборки."""
    s = data["scenario"]
    # Каждая строка T имеет ровно одного носителя в G. Три первых плеча
    # дополнены параметрами заявок, продавец берётся только из той же строки.
    requests = {"T-LINE-A": (1, 60), "T-LINE-B": (2, 40), "T-LINE-C": (3, 20)}
    rows = fragment(view, CHIPS) + [
        *job("LINE", s["plan"], s["capacity"], s["need"]),
        *(ref(k, obj["role"]) for k, obj in data["objects"].items() if k != "LINE"),
        pool("F", s["normal"]), pool("H", s["quotas"]["H"]),
        ref("quake/TW", "pattern"), *episode("quake", "quake/TW", 1, s["days"] + 1),
        sample("inspect", "question", event="quake", at="F", concept="E0651")]
    for r in data["records"]:
        key, via = r["id"], r["source"]
        owner, = r["consumers"]
        if key in requests:
            rows.append(order(key, owner, via, *requests[key], delay=0))
        else:
            rows.append(needs(key, owner, via))
    return rows, effect("reduced", "quake", "F", s["quotas"]["F"])


def customers():
    rows = [ref("fab"), ref("other"), pool("fab", 12), pool("other", 10),
            ref("quake/TW", "pattern"), *episode("quake", "quake/TW", 1, 3),
            effect("disruption", "quake", "fab", 0)]
    for rank, (name, source) in enumerate(zip("ABCD", ("fab", "fab", None, "other"))):
        via = "seller/" + name
        rows.extend([*job(name, 6, 10), ref(via), order("buy/" + name, name, via, rank, 10, 0)])
        if source:
            rows.append(needs("route/" + name, via, source))
    return rows
